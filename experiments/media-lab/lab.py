#!/usr/bin/env python3
"""
Punto de entrada único del laboratorio.

    .venv/bin/python experiments/media-lab/lab.py <subcomando> [...]

Todo lo que toca encargos, teléfono, Codex o GitHub pasa por aquí: basta con
autorizar este comando para que una ejecución desatendida no se quede colgada
esperando un permiso que nadie va a contestar. A propósito no hay ningún
subcomando que borre o cancele publicaciones: eso es manual (media-lab-cancel).

Códigos de salida: 0 bien; 1 fallo de generación o interrupción; 2 argumentos o
datos no válidos (siempre con JSON {"ok": false, "tipo", "error"}); 3 cerrojo no
tomado o no soltado (en los pasos del móvil de `narrado`, 3 es «terminó pero una persona
debe mirar», y un cerrojo ajeno sale con 2); 4 pantalla inesperada o error del teléfono (tipo
`SinVolcado`, subclase de `PantallaInesperada`, cuando ningún volcado fue
legible); 5 envío de Instagram no confirmado; 6 Codex tocó archivos no permitidos.
"""
from __future__ import annotations

import argparse
import copy
import fcntl
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import unicodedata
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from zoneinfo import ZoneInfo

LAB = Path(__file__).resolve().parent
ROOT = LAB.parents[1]
sys.path.insert(0, str(LAB))
sys.path.insert(0, str(ROOT / "src" / "render"))

from labkit import cerrojo, codex_rescate, colision, encargos, guardia, manifiesto, metricas, recetas, seleccion, textos, turnos  # noqa: E402

ENCARGOS = Path(os.environ.get("LAB_ENCARGOS_DIR", LAB / "encargos"))
COBERTURA = Path(os.environ.get("LAB_COVERAGE", LAB / "coverage.json"))
RUNS_DIR = Path(os.environ.get("LAB_RUNS_DIR", LAB / "runs"))
# Solo para render/tarjeta: dónde escriben los másteres. Por defecto ROOT (el repo real);
# las pruebas lo redirigen a una carpeta temporal para no ensuciar experiments/media-lab/assets/.
ASSETS_DIR = Path(os.environ.get("LAB_ASSETS_DIR", ROOT))
EVIDENCIA = LAB / "evidence" / "android"
LOCK = LAB / ".ventana.lock"
AGENTE_DESPIERTO = "com.sabiduria.medialab.phone-awake"
TURNOS = Path(os.environ.get("LAB_TURNOS", LAB / "turnos.json"))
TURNO_HECHO = Path(os.environ.get("LAB_TURNO_HECHO", LAB / ".turno-hecho"))

DUENOS_VENTANA = ("programada", "manual", "sitio", "narrado")  # sitio: bucle de citas del sitio a Instagram; narrado: reels narrados desde el móvil
ESTADOS_ACTIVOS = ("pedido", "generando", "generado", "aprobado")
TIMEOUT_CODEX_S = 420
COLA_BYTES = 1500
SENALES = (signal.SIGTERM, signal.SIGHUP, signal.SIGINT)
ASSETS = "experiments/media-lab/assets/"
EXTENSIONES_SUBIDA = (".png", ".jpg", ".jpeg")
_NOMBRE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
_FAMILIA = re.compile(r"[A-Za-z0-9_-]+")
# render_overlay.render() siempre guarda JPEG (Image.save(..., "JPEG", ...)), sea cual sea la
# extensión pedida: solo se admiten las extensiones que describen bien ese contenido.
EXTENSIONES_MASTER = (".jpg", ".jpeg")


class ArgumentoNoValido(ValueError):
    pass


def ahora() -> datetime:
    return datetime.now(timezone.utc)


def emitir(obj) -> None:
    print(json.dumps(obj, ensure_ascii=False, indent=2, default=str))


def sha256(ruta: Path) -> str:
    return hashlib.sha256(ruta.read_bytes()).hexdigest()


def ruta_encargo(encargo_id: str) -> Path:
    return ENCARGOS / f"{encargo_id}.json"


def _exigir(condicion: bool, mensaje: str) -> None:
    if not condicion:
        raise ArgumentoNoValido(mensaje)


def _rechazo(tipo: str, errores: list[str]) -> int:
    emitir({"ok": False, "tipo": tipo, "error": "; ".join(errores), "errores": errores})
    return 2


def _relativa_sin_salidas(rel: str, base: str, que: str) -> Path:
    """ROOT/rel si rel es relativa, empieza por base, no tiene «..», no es un enlace, existe
    y, resuelta, sigue dentro de ROOT/base."""
    partes = PurePosixPath(rel)
    _exigir(not partes.is_absolute() and rel.startswith(base) and ".." not in partes.parts,
            f"{que} debe ser una ruta relativa bajo {base} sin «..»: {rel}")
    p = ROOT / rel
    _exigir(not p.is_symlink(), f"{que} es un enlace simbólico: {rel}")
    _exigir(p.is_file(), f"{que} no existe: {rel}")
    _exigir(p.resolve().is_relative_to((ROOT / base).resolve()), f"{que} sale de {base}: {rel}")
    return p


def _rgb(valor: str) -> tuple[int, int, int]:
    """Type de argparse para --panel-rgb/--accent-rgb: no depende de Pillow, así que construir()
    no obliga a tenerlo instalado solo para montar los subcomandos."""
    partes = valor.split(",")
    if len(partes) != 3:
        raise argparse.ArgumentTypeError("el color debe ser R,G,B")
    try:
        rgb = tuple(int(p) for p in partes)
    except ValueError:
        raise argparse.ArgumentTypeError("el color debe ser R,G,B con enteros") from None
    if any(v < 0 or v > 255 for v in rgb):
        raise argparse.ArgumentTypeError("el color debe ser R,G,B con valores de 0 a 255")
    return rgb


def _formato_de_encargo(formato: dict) -> str | None:
    """«feed» si alto/ancho ≈ 1.25 (1080x1350), «story» si ≈ 1.78 (1080x1920), si no None."""
    ancho, alto = (formato or {}).get("ancho"), (formato or {}).get("alto")
    if not ancho or not alto:
        return None
    ratio = alto / ancho
    if abs(ratio - 1.25) < 0.03:
        return "feed"
    if abs(ratio - 16 / 9) < 0.03:
        return "story"
    return None


def _nombre_archivo_simple(nombre: str, extensiones: tuple[str, ...], que: str) -> None:
    """El mismo criterio de nombre que --local en telefono-subir: sin rutas, espacios ni tildes."""
    _exigir(bool(_NOMBRE.fullmatch(nombre)), f"{que} debe ser un nombre de archivo simple: {nombre!r}")
    _exigir(Path(nombre).suffix.lower() in extensiones,
            f"{que} debe terminar en {' o '.join(extensiones)}: {nombre!r}")


# ── comprobación previa ─────────────────────────────────────────────────────

def _agente_despierto() -> bool | None:
    """¿Sigue cargado el LaunchAgent que mantenía despierto el teléfono? La fase 2 lo retira: la
    automatización nunca despierta el teléfono. Solo lee `launchctl list`; nunca carga ni descarga
    nada (lo descarga el usuario). None si launchctl no se puede ejecutar o no responde. La salida
    no se lee (solo cuenta el código), así que se descarta y no hay nada que decodificar."""
    try:
        r = subprocess.run(["launchctl", "list", AGENTE_DESPIERTO], stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=10, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.returncode == 0


def cmd_esperar(a) -> int:
    """Una pausa con permiso fijo. Si el revisor visual acaba en segundo plano, el ciclo la repite hasta que
    llegue su notificación: el 18 nov a las 03:13 un ciclo improvisó un vigilante (Monitor) que pedía permiso,
    nadie contestó y se quedó parado con el cerrojo y un feed con PASS sin publicar."""
    import time
    time.sleep(max(1, min(a.segundos, 120)))
    emitir({"ok": True, "esperado_s": max(1, min(a.segundos, 120))})
    return 0


def cmd_preflight(a) -> int:
    from labkit import telefono
    t = ahora()
    try:
        tel = telefono.estado()
    except Exception as e:  # noqa: BLE001 — preflight informa, nunca rompe
        tel = {"listo": False, "error": f"{type(e).__name__}: {e}"}
    versiones: dict = {}
    if tel.get("adb"):
        try:
            versiones = telefono.versiones(textos.PAQUETES)
        except Exception as e:  # noqa: BLE001 — preflight informa, nunca rompe
            versiones = {"error": f"{type(e).__name__}: {e}"}
    try:
        en_curso = colision.workflows_en_curso()
        espera = colision.motivo_espera(
            t, programadas=colision.programadas_de_cola(ROOT / "content" / "queue"),
            publicadas=colision.publicadas_recientes(ROOT / "content" / "published", t),
            en_curso=en_curso)
        github = True
    except Exception as e:  # noqa: BLE001
        github, espera = False, f"GitHub no responde ({type(e).__name__}): sin datos de producción cercana"
    try:
        agente = _agente_despierto()
    except Exception:  # noqa: BLE001 — preflight informa, nunca rompe
        agente = None
    emitir({"ahora": t.isoformat(timespec="seconds"), "telefono": tel, "versiones": versiones,
            "agente_phone_awake": agente, "github": github, "espera": espera})
    return 0


def cmd_lock_tomar(a) -> int:
    ok = cerrojo.tomar(LOCK, ahora(), a.dueno, nuevo=a.nuevo)
    emitir({"cerrojo": ok})
    return 0 if ok else 3


def cmd_lock_soltar(a) -> int:
    soltado = cerrojo.soltar(LOCK, a.dueno)
    emitir({"cerrojo": "soltado" if soltado else "no era tuyo o no existía"})
    return 0 if soltado else 3


# ── turno ────────────────────────────────────────────────────────────────────

def _turno_config(ruta: Path) -> tuple[datetime, int, int]:
    try:
        datos = json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise ArgumentoNoValido(f"{ruta.name} ilegible: {type(e).__name__}: {e}") from e
    _exigir(isinstance(datos, dict), f"{ruta.name} debe ser un objeto JSON")
    faltan = {"ancla", "cada_horas", "tolerancia_min"} - set(datos)
    _exigir(not faltan, f"{ruta.name} incompleto: faltan {', '.join(sorted(faltan))}")
    try:
        ancla = datetime.fromisoformat(datos["ancla"])
    except (TypeError, ValueError) as e:
        raise ArgumentoNoValido(f"ancla no es una fecha ISO 8601 válida: {datos.get('ancla')!r}") from e
    _exigir(ancla.tzinfo is not None, "ancla necesita zona horaria")
    cada_horas, tolerancia_min = datos["cada_horas"], datos["tolerancia_min"]
    _exigir(_entero_positivo(cada_horas), "cada_horas debe ser un entero positivo")
    _exigir(_entero_positivo(tolerancia_min), "tolerancia_min debe ser un entero positivo")
    return ancla, cada_horas, tolerancia_min


def _entero_positivo(valor: object) -> bool:
    return isinstance(valor, int) and not isinstance(valor, bool) and valor > 0


def _turno_salida(r: dict) -> dict:
    madrid = ZoneInfo("Europe/Madrid")

    def _fechas(clave: str, valor: datetime) -> None:
        salida[clave] = valor.isoformat(timespec="seconds")
        salida[f"{clave}_madrid"] = valor.astimezone(madrid).isoformat(timespec="seconds")

    salida: dict = {"toca": r["toca"], "motivo": r["motivo"],
                    "minutos_desde_inicio": round(r["minutos_desde_inicio"], 3)}
    _fechas("turno_inicio", r["turno_inicio"])
    _fechas("siguiente", r["siguiente"])
    _fechas("ahora", r["ahora"])
    return salida


def cmd_turno(a) -> int:
    # --ahora solo sirve para pruebas; junto con --marcar podría usarse para forzar un marcado
    # fuera de su turno real, así que además de hacerlo un LAB_TURNOS lo delata como prueba.
    _exigir(not (a.marcar and a.ahora and not os.environ.get("LAB_TURNOS")),
            "--ahora junto con --marcar solo vale en pruebas (con LAB_TURNOS definido)")
    ancla, cada_horas, tolerancia_min = _turno_config(TURNOS)
    if a.ahora:
        try:
            t = datetime.fromisoformat(a.ahora)
        except ValueError as e:
            raise ArgumentoNoValido(f"--ahora no es una fecha ISO 8601: {a.ahora!r}") from e
        _exigir(t.tzinfo is not None, "--ahora necesita zona horaria")
    else:
        t = ahora()

    if not a.marcar:
        ultimo = TURNO_HECHO.read_text(encoding="utf-8").strip() if TURNO_HECHO.is_file() else None
        emitir(_turno_salida(turnos.turno_actual(t, ancla, cada_horas, tolerancia_min, ultimo)))
        return 0

    # --marcar: dos disparos casi simultáneos (dos ventanas arrancadas a la vez) no deben marcar
    # los dos. Todo el ciclo léer-decidir-escribir va bajo un flock exclusivo sobre un archivo
    # aparte del propio .turno-hecho, con el nombre único de escritura dentro del lock.
    bloqueo = TURNO_HECHO.with_name(".turno.lock")
    bloqueo.parent.mkdir(parents=True, exist_ok=True)
    with open(bloqueo, "a+") as fh:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
        ultimo = TURNO_HECHO.read_text(encoding="utf-8").strip() if TURNO_HECHO.is_file() else None
        r = turnos.turno_actual(t, ancla, cada_horas, tolerancia_min, ultimo)
        salida = _turno_salida(r)
        if not r["toca"]:
            return _rechazo("TurnoNoValido", [f"no se marca: {r['motivo']}"])
        fd, tmp_nombre = tempfile.mkstemp(dir=str(TURNO_HECHO.parent), prefix=f".{TURNO_HECHO.name}.",
                                          suffix=".tmp")
        tmp = Path(tmp_nombre)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(salida["turno_inicio"])
            os.replace(tmp, TURNO_HECHO)
        finally:
            tmp.unlink(missing_ok=True)
        salida["marcado"] = True
    emitir(salida)
    return 0


# ── encargos (Claude) ───────────────────────────────────────────────────────

def _comprobar_celdas(ids: list[str], todos: list[dict], borradores: bool = False) -> None:
    """Las celdas existen, se pueden publicar, comparten formato y no tienen ya un encargo en curso;
    con `borradores`, también celdas de recetas no promovidas."""
    celdas = {c["cell_id"]: c for c in json.loads(COBERTURA.read_text(encoding="utf-8"))["cells"]}
    problemas = []
    if len(set(ids)) != len(ids):
        problemas.append("hay celdas repetidas en --cell")
    for cid in dict.fromkeys(ids):
        c = celdas.get(cid)
        if c is None:
            problemas.append(f"{cid} no está en coverage.json")
            continue
        if c["status"] not in seleccion.ESTADOS_ELEGIBLES:
            problemas.append(f"{cid} está en {c['status']}")
        if not seleccion._ruta_implementada(c, borradores):
            problemas.append(f"{cid}: {c['platform']}/{c['native_format']} por {c['publishing_route']} no está implementado")
    formatos = sorted({celdas[cid]["native_format"] for cid in ids if cid in celdas})
    if len(formatos) > 1:
        problemas.append(f"un encargo no mezcla formatos: {', '.join(formatos)}")
    ocupadas = {cid: e["encargo_id"] for e in todos if e["estado"] in ESTADOS_ACTIVOS
                for cid in e.get("coverage_cell_ids", [])}
    for cid in dict.fromkeys(ids):
        if cid in ocupadas:
            problemas.append(f"{cid} ya tiene el encargo {ocupadas[cid]} en curso")
    _exigir(not problemas, "; ".join(problemas))


def cmd_encargo_nuevo(a) -> int:
    t = ahora()
    todos = [e for _, e in encargos.listar(ENCARGOS)]
    _exigir(encargos.en_cola(todos) < encargos.MAX_EN_COLA, f"ya hay {encargos.MAX_EN_COLA} encargos en cola")
    _comprobar_celdas(a.cell, todos, a.borrador)
    enc = encargos.nuevo(
        encargos.siguiente_id(ENCARGOS, t), coverage_cell_ids=a.cell, family_id=a.family,
        brief_path=a.brief, do_not_use=a.do_not_use or [], formato=json.loads(a.formato),
        prompt=Path(a.prompt_file).read_text(encoding="utf-8").strip(),
        restricciones=a.restriccion or [],
        destino_assets=f"{ASSETS}{a.family}", ahora=t, variantes=a.variantes)
    encargos.guardar(ruta_encargo(enc["encargo_id"]), enc)
    emitir(enc)
    return 0


def cmd_encargos(a) -> int:
    buenos, malos = encargos.listar_tolerante(ENCARGOS)
    emitir([{k: e.get(k) for k in ("encargo_id", "estado", "coverage_cell_ids", "lock_owner", "imagenes")}
            for _, e in buenos] + malos)
    return 0


def cmd_encargo_revisar(a) -> int:
    ruta = ruta_encargo(a.encargo)
    enc = encargos.cargar(ruta)
    if a.aprobado:
        errores = codex_rescate.validar(enc, ROOT)
        if errores:
            return _rechazo("ImagenNoValida", errores)
    enc = encargos.revisar(enc, aprobado=a.aprobado, motivo=a.motivo, ahora=ahora(), correccion=a.correccion)
    encargos.guardar(ruta, enc)
    emitir({"encargo_id": enc["encargo_id"], "estado": enc["estado"]})
    return 0


def cmd_encargo_usado(a) -> int:
    ruta = ruta_encargo(a.encargo)
    enc = encargos.marcar_usado(encargos.cargar(ruta), a.run)
    encargos.guardar(ruta, enc)
    emitir({"encargo_id": enc["encargo_id"], "estado": enc["estado"], "runs": enc["runs"]})
    return 0


def cmd_seleccionar(a) -> int:
    cov = json.loads(COBERTURA.read_text(encoding="utf-8"))
    emitir(seleccion.elegir(cov["cells"], [e for _, e in encargos.listar(ENCARGOS)],
                            max_celdas=a.max, telefono_listo=not a.sin_telefono))
    return 0


def cmd_receta(a) -> int:
    celdas = {c["cell_id"]: c for c in json.loads(COBERTURA.read_text(encoding="utf-8"))["cells"]}
    c = celdas.get(a.celda)
    _exigir(c is not None, f"{a.celda} no está en coverage.json")
    _exigir(c["publishing_route"] == "android_native",
            f"{a.celda} va por {c['publishing_route']}: las recetas son solo de teléfono")
    try:
        receta = recetas.para(c["platform"], c["native_format"], borrador=a.borrador)
    except recetas.RecetaNoDisponible as e:
        raise ArgumentoNoValido(f"{a.celda}: {e}") from e
    emitir({"celda": a.celda, "red": c["platform"], "formato": c["native_format"],
            "borrador": (c["platform"], c["native_format"]) not in recetas.RECETAS,
            **recetas.renderizar(receta)})
    return 0


# ── render (Claude) ─────────────────────────────────────────────────────────

def cmd_render(a) -> int:
    """Máster con texto determinista sobre una imagen ya aprobada. Nunca reutiliza el máster
    de otro encargo: la imagen de origen sale de las imágenes registradas de ESTE encargo.

    El JSON del encargo pasa por Codex (codex-generado, codex-fallo…): family_id, destino_assets
    y la ruta de la imagen se validan como datos externos, no como algo que ya se dio por bueno."""
    import render_overlay
    from PIL import Image
    enc = encargos.cargar(ruta_encargo(a.encargo))
    if enc["estado"] not in ("aprobado", "usado"):
        return _rechazo("ImagenNoValida", [f"{a.encargo} no está aprobado ni usado (estado {enc['estado']})"])
    if not _FAMILIA.fullmatch(enc.get("family_id") or ""):
        return _rechazo("ImagenNoValida", [f"encargo con family_id no válido: {enc.get('family_id')!r}"])
    if enc.get("destino_assets") != f"{ASSETS}{enc['family_id']}":
        return _rechazo("ImagenNoValida", [f"encargo con destino_assets inconsistente: {enc.get('destino_assets')!r}"])
    if not (1 <= a.variante <= len(enc["imagenes"])):
        return _rechazo("ImagenNoValida", [f"la variante {a.variante} no existe en {a.encargo}"])
    imagen = enc["imagenes"][a.variante - 1]
    try:
        origen = _relativa_sin_salidas(imagen["ruta"], enc["destino_assets"] + "/", "la imagen de origen")
    except ArgumentoNoValido as e:
        return _rechazo("ImagenNoValida", [str(e)])
    if sha256(origen) != imagen["sha256"]:
        return _rechazo("ImagenNoValida",
                        [f"la imagen de origen no coincide con el hash registrado: {imagen['ruta']}"])
    lineas = a.titular.split("|")
    _exigir(len(lineas) == 3, "--titular debe tener exactamente 3 líneas separadas por «|»")
    esperado = _formato_de_encargo(enc["formato"])
    _exigir(esperado == a.formato,
            f"--formato {a.formato!r} no coincide con el formato del encargo {enc['formato']} (esperado {esperado!r})")
    _nombre_archivo_simple(a.salida, EXTENSIONES_MASTER, "--salida")
    destino = ASSETS_DIR / enc["destino_assets"] / a.salida
    _exigir(destino.parent.resolve().is_relative_to((ASSETS_DIR / ASSETS).resolve()),
            f"la ruta de destino sale de {ASSETS}: {a.salida}")
    ancho, alto, hash_temporal = _renderizar_y_publicar(
        destino, lambda temporal: render_overlay.render(
            origen, temporal, lineas, a.subtitulo, a.panel_rgb, a.accent_rgb, a.formato, a.aviso or ""))
    if ancho is None:
        return _rechazo("ArgumentoNoValido", [f"--salida ya existe: {a.salida}"])
    emitir({"ok": True, "master": f"{enc['destino_assets']}/{a.salida}", "sha256": hash_temporal,
            "ancho": ancho, "alto": alto, "formato": a.formato})
    return 0


def cmd_tarjeta(a) -> int:
    """Tarjeta de cita (src/render/quote_card.py), para encargos que no llevan foto de fondo."""
    import quote_card
    _exigir(bool(_FAMILIA.fullmatch(a.familia)),
            f"--familia no válida: solo letras, dígitos, guion y guion bajo: {a.familia!r}")
    _nombre_archivo_simple(a.salida, (".png",), "--salida")
    destino = ASSETS_DIR / ASSETS / a.familia / a.salida
    ancho, alto, hash_temporal = _renderizar_y_publicar(
        destino, lambda temporal: quote_card.make_card(a.cita, a.autor, str(temporal), variant=a.variante))
    if ancho is None:
        return _rechazo("ArgumentoNoValido", [f"--salida ya existe: {a.salida}"])
    emitir({"ok": True, "tarjeta": f"{ASSETS}{a.familia}/{a.salida}", "sha256": hash_temporal,
            "ancho": ancho, "alto": alto})
    return 0


def _renderizar_y_publicar(destino: Path, dibujar) -> tuple[int | None, int | None, str | None]:
    """Llama a `dibujar(temporal)` (que escribe la imagen en `temporal`, al lado de `destino`),
    mide esa imagen ANTES de publicarla y solo entonces la publica con un enlace duro exclusivo
    (falla si `destino` ya existe, así dos publicaciones a la vez con el mismo nombre no pueden
    pisarse ni dejar un archivo a medias): así un fallo en la medición no puede dejar publicado
    un máster que el llamador cree fallido. `dibujar` no ve nunca el nombre final: un fallo a
    mitad (disco lleno, excepción de Pillow…) no deja un archivo a medias con el nombre bueno.

    Devuelve (ancho, alto, sha256) o (None, None, None) si `destino` ya existía."""
    from PIL import Image
    temporal = destino.with_name(f".{destino.name}.tmp")
    try:
        dibujar(temporal)
        with Image.open(temporal) as im:
            ancho, alto = im.size
        hash_temporal = sha256(temporal)
        try:
            os.link(temporal, destino)
        except FileExistsError:
            return None, None, None
    finally:
        temporal.unlink(missing_ok=True)
    return ancho, alto, hash_temporal


# ── generación (Codex) ──────────────────────────────────────────────────────

def cmd_codex_tomar(a) -> int:
    t = ahora()
    tomados = []
    for ruta, enc in encargos.listar(ENCARGOS):
        if len(tomados) >= a.max:
            break
        if encargos.tomable(enc, t):
            encargos.tomar(enc, a.owner, t)
            encargos.guardar(ruta, enc)
            tomados.append({"encargo_id": enc["encargo_id"], "prompt": enc["prompt"],
                            "restricciones": enc["restricciones"] + enc["do_not_use"],
                            "formato": enc["formato"], "rutas": codex_rescate.rutas_imagen(enc)})
    emitir(tomados)
    return 0


def cmd_codex_generado(a) -> int:
    """Registra las imágenes solo si son exactamente las pedidas y la copia resultante valida;
    si algo falla no se guarda nada."""
    from PIL import Image, UnidentifiedImageError
    ruta = ruta_encargo(a.encargo)
    enc = encargos.cargar(ruta)
    pedidas = codex_rescate.rutas_imagen(enc)
    carpeta = (ROOT / enc["destino_assets"]).resolve()
    errores: list[str] = []
    imagenes: list[dict] = []
    for rel in a.imagen:
        p = ROOT / rel
        if rel not in pedidas:
            errores.append(f"{rel} no es una de las rutas pedidas ({', '.join(pedidas)})")
        elif p.is_symlink():
            errores.append(f"{rel} es un enlace simbólico")
        elif not p.is_file():
            errores.append(f"no existe {rel}")
        elif not p.resolve().is_relative_to(carpeta):
            errores.append(f"{rel} sale de {enc['destino_assets']}")
        else:
            try:
                with Image.open(p) as im:
                    ancho, alto = im.size
            except (OSError, UnidentifiedImageError, Image.DecompressionBombError) as e:
                errores.append(f"{rel} no es una imagen legible ({type(e).__name__})")
            else:
                imagenes.append({"ruta": rel, "sha256": sha256(p), "ancho": ancho, "alto": alto})
    copia = copy.deepcopy(enc)
    if not errores:
        try:
            encargos.marcar_generado(copia, a.owner, imagenes, ahora())
        except encargos.EncargoError as e:
            errores.append(str(e))
        else:
            errores += codex_rescate.validar(copia, ROOT)
    if errores:
        return _rechazo("ImagenNoValida", errores)
    encargos.guardar(ruta, copia)
    emitir(copia["imagenes"])
    return 0


def cmd_codex_fallo(a) -> int:
    ruta = ruta_encargo(a.encargo)
    enc = encargos.marcar_fallo(encargos.cargar(ruta), a.owner, a.nota, ahora())
    encargos.guardar(ruta, enc)
    emitir({"encargo_id": enc["encargo_id"], "estado": enc["estado"]})
    return 0


def _matar_grupo(proc: subprocess.Popen | None) -> None:
    """SIGKILL a todo el grupo de Codex mientras su líder sigue sin recoger. Si ya se recogió
    no se toca aquí: eso lo hace `_matar_restos` justo después de la espera."""
    if proc is None or proc.returncode is not None:
        return
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass


def _matar_restos(pgid: int) -> None:
    """SIGKILL a lo que quede del grupo de Codex tras recoger al líder: un hijo en segundo
    plano no puede escribir después de la segunda foto de la guardia."""
    try:
        os.killpg(pgid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass


def _cola(archivo) -> str:
    archivo.seek(0, os.SEEK_END)
    archivo.seek(max(0, archivo.tell() - COLA_BYTES))
    return archivo.read().decode("utf-8", errors="replace")


def _leer_respuesta(salida: Path):
    try:
        return json.loads(salida.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _ejecutar_codex(enc: dict, salida: Path, timeout: int, vivo: dict) -> tuple[int | None, str]:
    """Lanza codex exec en su propio grupo, espera como mucho `timeout` s y devuelve
    (código o None, cola de su salida). `vivo["proc"]` es el proceso mientras corre, para
    que el manejador de señales pueda matarlo. Al volver no queda nada vivo en su grupo."""
    if vivo["senal"] is not None:
        return None, "codex exec no se lanzó: llegó una señal antes"
    with tempfile.TemporaryFile() as registro:
        try:
            proc = subprocess.Popen(codex_rescate.comando(codex_rescate.prompt_para(enc), salida), cwd=ROOT,
                                    stdin=subprocess.DEVNULL, stdout=registro, stderr=subprocess.STDOUT,
                                    start_new_session=True)
        except OSError as e:
            return None, f"codex exec no arrancó: {e}"
        vivo["lanzado"] = True  # desde aquí Codex pudo escribir: una interrupción ya cuenta como intento
        aviso = ""
        vivo["proc"] = proc
        try:
            if vivo["senal"] is not None:  # la señal llegó mientras arrancaba
                _matar_grupo(proc)
            try:
                codigo = proc.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                _matar_grupo(proc)  # también sus hijos: nada escribe tarde
                codigo, aviso = None, f"codex exec superó {timeout} s\n"
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    aviso += "codex exec no terminó 10 s después de SIGKILL\n"
        finally:
            vivo["proc"] = None
            _matar_restos(proc.pid)
        return codigo, aviso + _cola(registro)


def _permitidas(enc: dict, ruta: Path) -> set[str]:
    """Lo que Codex puede cambiar: sus imágenes, el JSON del encargo y el temporal de su
    escritura atómica (un corte a mitad de `encargos.guardar` lo deja atrás)."""
    permitidas = set(codex_rescate.rutas_imagen(enc))
    for p in (ruta, ruta.parent / f".{ruta.name}.tmp"):
        try:
            permitidas.add(p.resolve().relative_to(ROOT).as_posix())
        except ValueError:
            pass  # LAB_ENCARGOS_DIR fuera del repo (pruebas)
    return permitidas


def _ajenos(antes: dict[str, str], permitidas: set[str]) -> list[str]:
    try:
        return guardia.cambios_ajenos(antes, guardia.estado_git(ROOT), permitidas)
    except (RuntimeError, OSError, subprocess.TimeoutExpired) as e:
        return [f"<no se pudo comprobar git: {e}>"]


def _deshacer(ruta: Path, nota: str, bloquear: bool) -> list[str]:
    """Deja el encargo como tras un fallo si codex-exec lo dejó generando o generado; con
    `bloquear` (Codex tocó archivos ajenos) queda bloqueado en los dos casos, para que otra
    ventana no lo reintente. En cualquier otro estado (p. ej. aún en pedido) no hace nada.
    Solo para después de lanzar Codex: si no llegó a lanzarse se usa `_liberar`."""
    try:
        enc = encargos.cargar(ruta)
        if enc["estado"] == "generando" and enc["lock_owner"] == "codex-exec":
            encargos.marcar_fallo(enc, "codex-exec", nota, ahora(), bloquear=bloquear)
        elif enc["estado"] == "generado" and (enc.get("intentos") or [{}])[-1].get("origen") == "codex-exec":
            encargos.invalidar(enc, nota, ahora(), bloquear=bloquear)
        else:
            return []
        encargos.guardar(ruta, enc)
    except (OSError, ValueError, KeyError, TypeError) as e:
        return [f"no se pudo deshacer el encargo: {type(e).__name__}: {e}"]
    return []


def _liberar(ruta: Path) -> list[str]:
    """Devuelve a pedido, sin sumar intento, un encargo que `generar` tomó pero en el que Codex
    no llegó a lanzarse (señal o error antes del lanzamiento): no hubo intento que contar.
    Solo toca un encargo que siga en generando por codex-exec."""
    try:
        enc = encargos.cargar(ruta)
        if enc["estado"] != "generando" or enc["lock_owner"] != "codex-exec":
            return []
        encargos.guardar(ruta, encargos.liberar(enc, "codex-exec"))
    except (OSError, ValueError, KeyError, TypeError) as e:
        return [f"no se pudo liberar el encargo: {type(e).__name__}: {e}"]
    return []


def cmd_generar(a) -> int:
    ruta = ruta_encargo(a.encargo)
    enc = encargos.cargar(ruta)
    if not encargos.tomable(enc, ahora()):
        raise encargos.EncargoError(f"{a.encargo} no se puede tomar en estado {enc['estado']}")
    _exigir(a.timeout > 0, "--timeout debe ser positivo")
    try:
        v = subprocess.run([codex_rescate.CODEX, "--version"], capture_output=True, text=True,
                           timeout=30, stdin=subprocess.DEVNULL)
        if v.returncode != 0:
            raise OSError(v.stderr.strip()[:200] or f"exit {v.returncode}")
    except (OSError, subprocess.TimeoutExpired) as e:
        emitir({"ok": False, "errores": [f"codex no disponible: {e}"]})
        return 1
    try:
        antes = guardia.estado_git(ROOT)
    except (RuntimeError, OSError, subprocess.TimeoutExpired) as e:
        emitir({"ok": False, "errores": [f"no se pudo tomar la foto de git: {e}"]})
        return 1
    vivo: dict = {"proc": None, "senal": None, "lanzado": False}

    def al_recibir(numero, _marco) -> None:
        # Quien nos llama se va: Codex no puede seguir escribiendo sin nadie que lo compruebe.
        vivo["senal"] = numero
        _matar_grupo(vivo["proc"])

    # Los manejadores van antes de tomar el encargo: una señal a partir de aquí siempre acaba
    # en la limpieza de abajo (y `_deshacer` no toca un encargo que siga en pedido).
    previos = {s: signal.signal(s, al_recibir) for s in SENALES}
    carpeta_salida: Path | None = None
    try:
        enc = encargos.tomar(enc, "codex-exec", ahora())
        encargos.guardar(ruta, enc)
        try:
            permitidas = _permitidas(enc, ruta)
            carpeta_salida = Path(tempfile.mkdtemp(prefix="codex-exec-"))
            salida = carpeta_salida / "respuesta.json"
            codigo, cola = _ejecutar_codex(enc, salida, a.timeout, vivo)
        except Exception as e:
            # Una excepción no puede dejar el encargo en generando 30 minutos.
            if not vivo["lanzado"]:
                # Antes del lanzamiento (`_permitidas`, `mkdtemp`…): se libera en vez de `_deshacer`,
                # porque Codex no corrió y no hay intento que contar.
                problemas = _liberar(ruta)
            else:
                # Codex pudo escribir: guardia y deshacer (contando el intento) antes de relanzar.
                ajenos = _ajenos(antes, permitidas)
                nota = f"error tras lanzar Codex: {type(e).__name__}: {e}"
                if ajenos:
                    nota += f"; cambió: {', '.join(ajenos)}"
                problemas = [nota, *_deshacer(ruta, nota, bloquear=bool(ajenos))]
            for problema in problemas:
                print(problema, file=sys.stderr)
                e.add_note(problema)
            raise
        respuesta = _leer_respuesta(salida)
        ajenos = _ajenos(antes, permitidas)
        if not vivo["lanzado"]:
            # Señal antes del lanzamiento o fallo de Popen: Codex no corrió, así que se libera sin
            # sumar intento ni bloquear aunque haya cambios ajenos (no son suyos); se informan con 6.
            if vivo["senal"] is not None:
                nota = f"interrumpido por señal {vivo['senal']} antes de lanzar Codex"
            else:
                nota = cola.strip() or "codex exec no se lanzó"
            if ajenos:
                nota += f"; cambió: {', '.join(ajenos)}"
            emitir({"ok": False, "errores": [nota, *_liberar(ruta)], "ajenos": ajenos})
            return 6 if ajenos else 1
        if vivo["senal"] is not None:
            nota = f"interrumpido por señal {vivo['senal']}"
            if ajenos:
                nota += f"; cambió: {', '.join(ajenos)}"
            _deshacer(ruta, nota, bloquear=bool(ajenos))
            emitir({"ok": False, "errores": [nota], "ajenos": ajenos})
            return 6 if ajenos else 1
        try:
            enc = encargos.cargar(ruta)
            errores = codex_rescate.validar(enc, ROOT)
        except (OSError, ValueError, KeyError, TypeError) as e:
            errores = [f"encargo ilegible tras codex exec: {type(e).__name__}: {e}"]
        if ajenos:
            errores.append("Codex cambió archivos no permitidos: " + ", ".join(ajenos))
        if errores:
            errores += _deshacer(ruta, f"{'; '.join(errores)} | exit={codigo}", bloquear=bool(ajenos))
            emitir({"ok": False, "errores": errores, "ajenos": ajenos, "exit": codigo, "salida": cola,
                    "respuesta": respuesta})
            return 6 if ajenos else 1
        emitir({"ok": True, "imagenes": enc["imagenes"], "respuesta": respuesta})
        return 0
    finally:
        for s, manejador in previos.items():
            signal.signal(s, manejador)
        if carpeta_salida is not None:
            shutil.rmtree(carpeta_salida, ignore_errors=True)


# ── API ─────────────────────────────────────────────────────────────────────

def _pares(textos: list[str], que: str) -> dict[str, str]:
    fuera: dict[str, str] = {}
    for texto in textos:
        clave, igual, valor = texto.partition("=")
        if not igual or not clave or not valor:
            raise manifiesto.ManifiestoError(f"{que} debe tener la forma plataforma=valor: {texto!r}")
        if clave in fuera:
            raise manifiesto.ManifiestoError(f"{que} repite {clave}")
        fuera[clave] = valor
    return fuera


def _escribir_manifiesto(rel: str, datos: dict) -> None:
    """Crea el manifiesto; si ya existe no lo pisa."""
    destino = ROOT / rel
    texto = json.dumps(datos, ensure_ascii=False, indent=2) + "\n"
    destino.parent.mkdir(parents=True, exist_ok=True)
    try:
        with destino.open("x", encoding="utf-8") as f:
            f.write(texto)
    except FileExistsError as e:
        raise manifiesto.ManifiestoError(f"{rel} ya existe: no se pisa un manifiesto") from e


def cmd_manifiesto_api(a) -> int:
    rutas_pies = _pares(a.caption, "--caption")
    try:
        asset = _relativa_sin_salidas(a.asset, ASSETS, "el asset")
    except ArgumentoNoValido as e:
        raise manifiesto.ManifiestoError(str(e)) from e
    captions = {plataforma: Path(archivo).read_text(encoding="utf-8").rstrip("\n")
                for plataforma, archivo in rutas_pies.items()}
    m = manifiesto.manifiesto_api(a.run_group, a.asset, sha256(asset), captions, family_id=a.family)
    _escribir_manifiesto(manifiesto.ruta_manifiesto(a.run_group), m)
    emitir({"manifiesto": manifiesto.ruta_manifiesto(a.run_group), "platforms": m["platforms"]})
    return 0


def cmd_manifiesto_verificacion(a) -> int:
    post_ids = _pares(a.post, "--post") if a.post else {}
    superficies = _pares(a.superficie, "--superficie") if a.superficie else {}
    shortcodes = {"instagram": a.instagram_shortcode} if a.instagram_shortcode else {}
    m = manifiesto.manifiesto_verificacion(a.run_group, post_ids,
                                           instagram_shortcodes=shortcodes, surfaces=superficies)
    _escribir_manifiesto(manifiesto.ruta_verificacion(a.run_group), m)
    emitir({"manifiesto": manifiesto.ruta_verificacion(a.run_group)})
    return 0


# ── métricas ────────────────────────────────────────────────────────────────

def _ruta_resultado(rel: str) -> Path:
    """ROOT/rel si rel es relativa, no tiene «..», no es un enlace, existe y, resuelta,
    sigue dentro de ROOT. A diferencia de un máster o un asset, un resultado de
    verificación puede vivir en cualquier punto del repo (incluida una descarga de
    `gh run download` bajo experiments/media-lab/results/<run_id>/)."""
    partes = PurePosixPath(rel)
    _exigir(not partes.is_absolute() and ".." not in partes.parts,
            f"--resultado debe ser una ruta relativa sin «..»: {rel}")
    p = ROOT / rel
    _exigir(not p.is_symlink(), f"--resultado es un enlace simbólico: {rel}")
    _exigir(p.is_file(), f"--resultado no existe: {rel}")
    _exigir(p.resolve().is_relative_to(ROOT.resolve()), f"--resultado sale del repo: {rel}")
    return p


def cmd_metricas_registrar(a) -> int:
    ruta_run = RUNS_DIR / f"{a.run}.json"
    _exigir(ruta_run.is_file(), f"no existe el run: {a.run}")
    run = json.loads(ruta_run.read_text(encoding="utf-8"))
    resultado = metricas.leer_resultado(_ruta_resultado(a.resultado))
    # Todo se calcula (y puede fallar) antes de escribir nada: si falta coverage.json o
    # la celda, este comando no deja el run a medio actualizar sin su coverage.
    actualizado = metricas.registrar(run, resultado, run_group=a.run_group,
                                     instantanea=a.instantanea, ahora=ahora())
    cell_id = run.get("coverage_cell_id")
    coverage = None
    if cell_id:
        _exigir(COBERTURA.is_file(), f"no existe coverage.json para marcar {cell_id}")
        fecha = actualizado["publication"]["snapshots"][-1]["observed_at"]
        coverage = metricas.marcar_cobertura(json.loads(COBERTURA.read_text(encoding="utf-8")), cell_id, fecha)

    metricas.guardar_json(ruta_run, actualizado)
    reporte = {"ok": True, "run": a.run, "instantanea": a.instantanea}
    if coverage is not None:
        metricas.guardar_json(COBERTURA, coverage)
        reporte["coverage_cell_id"] = cell_id
    emitir(reporte)
    return 0


# ── teléfono ────────────────────────────────────────────────────────────────

def _evidencia(run_id: str) -> Path:
    """Carpeta de evidencia de un run. Las sondas de la fase 2 (`SONDA-F2-…`) van a `sondas-f2/`, que está en
    .gitignore: sus capturas y volcados pueden tener contenido ajeno."""
    if run_id.startswith("SONDA-F2-"):
        return EVIDENCIA / "sondas-f2" / run_id
    return EVIDENCIA / run_id


def _paso_telefono(ev: Path, nombre: str, fn, codigo_de=lambda res: 0, extra=dict) -> int:
    """Ejecuta un paso de teléfono. Ante una pantalla inesperada, un error de adb, de Chrome (CdpError), de disco o
    un subproceso que no contesta, intenta una captura `nombre`.png, emite JSON y sale con 4; nunca reintenta
    nada. `extra()` añade campos al JSON, salga bien o mal."""
    from labkit import cdp, pantalla, telefono
    try:
        res = fn()
    except (pantalla.PantallaInesperada, telefono.TelefonoError, cdp.CdpError, OSError, subprocess.TimeoutExpired) as e:
        try:
            captura = telefono.captura(ev / f"{nombre}.png")
        except (telefono.TelefonoError, OSError):
            captura = None
        emitir({"ok": False, "tipo": type(e).__name__, "error": str(e), "captura": captura, **extra()})
        return 4
    codigo = codigo_de(res)
    emitir({"ok": codigo == 0, **res, **extra()})
    return codigo


def cmd_telefono_subir(a) -> int:
    from labkit import telefono
    local = _relativa_sin_salidas(a.local, "experiments/media-lab/", "--local")
    _exigir(local.suffix.lower() in EXTENSIONES_SUBIDA, f"--local debe ser {', '.join(EXTENSIONES_SUBIDA)}: {a.local}")
    _exigir(bool(_NOMBRE.fullmatch(local.name)), f"nombre de archivo no apto para MediaStore: {local.name}")
    remoto = f"/sdcard/Pictures/SabiduriaLab/{local.name}"
    return _paso_telefono(_evidencia("subidas"), f"subir-inesperada-{local.stem}",
                          lambda: {"remoto": remoto, **telefono.subir(local, remoto)})


def cmd_telefono_captura(a) -> int:
    from labkit import telefono
    ev = _evidencia(a.run)
    return _paso_telefono(ev, f"{a.nombre}-inesperada",
                          lambda: {"captura": str(telefono.captura(ev / f"{a.nombre}.png"))})


def cmd_telefono_atras(a) -> int:
    from labkit import pasos
    ev = _evidencia(a.run)
    return _paso_telefono(ev, f"{a.nombre}-inesperada",
                          lambda: {"captura": str(pasos.atras(textos.PAQUETES[a.app], ev, a.nombre))})


def cmd_telefono_descartar(a) -> int:
    from labkit import pasos
    ev = _evidencia(a.run)
    return _paso_telefono(ev, f"{a.nombre}-inesperada",
                          lambda: {"captura": str(pasos.descartar(a.app, ev, a.nombre))})


# Esperas de la sonda: lo que tarda en abrirse la app tras lanzarla y en reaccionar la pantalla tras un toque.
ESPERA_TRAS_LANZAR_S = 4
ESPERA_TRAS_TOCAR_S = 2
ACCIONES_SONDA = ("volcar", "lanzar", "tocar", "atras")


def _clave(n: dict) -> tuple:
    """Lo que tiene que repetirse, volcado a volcado, para dar por estable el nodo de la sonda."""
    return n["bounds"], n["texto"], n["desc"], n["resource_id"]


def _volcar_sonda(ev: Path, nombre: str) -> dict:
    """Un volcado fresco y una captura de la sonda con ese nombre en su carpeta de evidencia."""
    from labkit import pasos, telefono
    xml = pasos.volcado_fresco()
    ev.mkdir(parents=True, exist_ok=True)
    (ev / f"{nombre}.xml").write_text(xml, encoding="utf-8")
    return {"volcado": str(ev / f"{nombre}.xml"), "captura": str(telefono.captura(ev / f"{nombre}.png"))}


def _tocar_sonda(paquete: str, criterios: dict, ev: Path, nombre: str) -> dict:
    """El toque de `sonda tocar`. Falla cerrado (PantallaInesperada, sin tocar) si no se cumple, en este orden:
    1. `pantalla.nodo_sonda` da el mismo nodo (`_clave`) en VOLCADOS_LIMPIOS volcados frescos seguidos: los volcados
       de uiautomator van con retraso y «Siguiente» y «Publicar» salen en el mismo sitio;
    2. ninguna ventana emergente se solapa con él;
    3. un último volcado, pedido tras mirar las ventanas, trae el mismo nodo, y todo lo que sigue va sobre ESE
       volcado: nada lo tapa y `pasos.tocar` (regla del centro de `pantalla.es_envio`) lo pulsa.
    Después espera ESPERA_TRAS_TOCAR_S y vuelca `nombre`."""
    from labkit import pantalla, pasos, reloj, telefono
    _, estable = pasos.esperar_estable(lambda x: _clave(pantalla.nodo_sonda(x, paquete, **criterios)),
                                       descripcion="el mismo nodo de la sonda")
    emergente = pantalla.emergente_solapada(telefono.ventanas_emergentes(paquete), [estable[0]])
    if emergente is not None:
        raise pantalla.PantallaInesperada(
            f"una ventana emergente se solapa con el nodo de la sonda ({pantalla.describe_emergente(emergente)}): no se toca")
    xml = pasos.volcado_fresco()
    n = pantalla.nodo_sonda(xml, paquete, **criterios)
    if _clave(n) != estable:
        raise pantalla.PantallaInesperada("el nodo de la sonda cambió en el último volcado antes de tocar: no se toca")
    if telefono.tapado(xml, n):
        raise pantalla.PantallaInesperada(f"algo tapa el nodo de la sonda en {n['bounds']}: no se toca")
    pasos.tocar(n, xml)
    reloj.dormir(ESPERA_TRAS_TOCAR_S)
    return {"tocado": {k: n[k] for k in ("texto", "desc", "resource_id", "bounds")}, **_volcar_sonda(ev, nombre)}


def cmd_sonda(a) -> int:
    """Solo sesiones de exploración dirigidas: vuelca, lanza la app, toca un nodo único o pulsa «atrás». Nunca
    un control de envío, de borrado ni prohibido. Todas las validaciones de argumentos van antes de hablar con el
    teléfono; el toque lo hace `_tocar_sonda`."""
    from labkit import pasos, reloj, telefono
    _exigir(a.supervisada, "sonda solo con --supervisada: sesión de exploración dirigida, nunca desde la ventana desatendida")
    _exigir(a.run.startswith("SONDA-F2-"), "el --run de una sonda empieza por SONDA-F2-")
    _exigir(a.accion in ACCIONES_SONDA, f"acción de sonda desconocida: {a.accion!r}")
    criterios = {k: v for k, v in (("texto", a.texto), ("desc", a.desc), ("resource_id", a.resource_id)) if v}
    if a.accion == "tocar":
        _exigir(len(criterios) == 1, "tocar exige uno de --texto, --desc o --resource-id")
        valor = next(iter(criterios.values()))
        formas = (valor, valor.rsplit("/", 1)[-1])  # el valor y, si es un resource-id, su sufijo
        _exigir(not any(textos.es_texto_envio(v) or textos.es_no_tocar(v) for v in formas),
                f"la sonda no pulsa controles de envío ni prohibidos: {valor!r}")
        _exigir(not any(textos.es_texto_borrado(v) for v in formas),
                f"la sonda no pulsa controles de borrado: {valor!r}")
    else:
        _exigir(not criterios, f"{a.accion} no admite --texto, --desc ni --resource-id")
    paquete = textos.PAQUETES[a.app]
    ev = _evidencia(a.run)

    def paso() -> dict:
        pasos.exigir_listo()
        if a.accion == "volcar":
            return _volcar_sonda(ev, a.nombre)
        if a.accion == "lanzar":
            telefono.lanzar(paquete)
            reloj.dormir(ESPERA_TRAS_LANZAR_S)
            return _volcar_sonda(ev, a.nombre)
        if a.accion == "atras":
            return {"captura": str(pasos.atras(paquete, ev, a.nombre))}
        return _tocar_sonda(paquete, criterios, ev, a.nombre)  # la única acción que queda: validada arriba

    return _paso_telefono(ev, f"{a.nombre}-inesperada", paso)


def cmd_fixture_podar(a) -> int:
    import xml.etree.ElementTree as ET
    from labkit import fixtures
    origen = _relativa_sin_salidas(a.desde, "experiments/media-lab/evidence/android/", "--desde")
    _exigir(bool(_NOMBRE.fullmatch(a.pantalla)) and ".." not in a.pantalla,
            f"--pantalla solo admite letras, dígitos, punto, guion y guion bajo: {a.pantalla!r}")
    _exigir(not a.pantalla.casefold().endswith(".xml"),
            f"--pantalla es el nombre del fixture sin la extensión .xml (se añade sola): {a.pantalla!r}")
    base = ROOT / "tests" / "fixtures" / "telefono"
    destino = base / a.app / f"{a.pantalla}.xml"

    def exigir_destino() -> None:
        _exigir(not destino.is_symlink(), f"el destino es un enlace simbólico: {destino.relative_to(ROOT)}")
        _exigir(base.resolve().is_relative_to(ROOT.resolve())
                and destino.parent.resolve().is_relative_to(base.resolve()),
                f"el destino sale de tests/fixtures/telefono/: {destino.relative_to(ROOT)}")

    exigir_destino()
    try:
        podado = fixtures.podar(origen.read_text(encoding="utf-8"), a.app)
    except ET.ParseError as e:
        return _rechazo("VolcadoIlegible", [f"--desde no es un volcado XML legible: {e}"])
    problemas = fixtures.revisar(podado, a.app)
    if problemas:
        return _rechazo("FixtureNoPodado", problemas)
    motivo = fixtures.vacio(podado, a.app)
    if motivo:
        return _rechazo("FixtureVacio", [motivo])
    destino.parent.mkdir(parents=True, exist_ok=True)
    exigir_destino()
    destino.write_text(podado, encoding="utf-8")
    emitir({"fixture": destino.relative_to(ROOT).as_posix()})
    return 0


SIN_PUBLICACIONES_ANTES = object()  # centinela: --publicaciones-antes no se dio (None es un valor válido, «none»)


def _publicaciones_antes(valor: str) -> int | None:
    """`none` o `null` (sin distinguir mayúsculas) son None: `ig abrir` no pudo dar el recuento. Lo demás tiene que
    ser un entero ASCII no negativo (`int` aceptaría «３７１９», «3_719» o «+5»); si no, ValueError, que argparse
    convierte en código 2."""
    v = valor.strip()
    if v.lower() in ("none", "null"):
        return None
    if not (v.isascii() and v.isdecimal()):
        raise ValueError(f"--publicaciones-antes: entero ASCII no negativo o none: {valor!r}")
    return int(v)


MARCA_TEMA = ".tema-confirmado.json"


def _confirmar_tema(ig, ev: Path, tema: str | None) -> dict:
    """`ig detalles`: mira la fila de música y, si estaba, lo deja escrito para `compartir`.

    La marca vive en la carpeta de evidencia del run porque los pasos son procesos distintos y
    el volcado del compositor ya no sirve para comprobarlo: el pie desplaza la fila."""
    res = ig.detalles(ev, tema)
    if tema:
        ev.mkdir(parents=True, exist_ok=True)
        (ev / MARCA_TEMA).write_text(json.dumps(
            {"tema": tema, "confirmado_en": "detalles", "cuando": datetime.now(timezone.utc).isoformat()},
            ensure_ascii=False), encoding="utf-8")
    return res


def _tema_confirmado(ev: Path, tema: str | None) -> bool:
    if not tema:
        return False
    try:
        marca = json.loads((ev / MARCA_TEMA).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return marca.get("tema") == tema


# --- sabiduriadebolsillo.net → Stories y Reels (historias-y-reels-desde-el-sitio.md) ---------

REGISTRO_SITIO = LAB / "sitio-instagram" / "registro.jsonl"
REDES_RITMO = ("instagram", "threads", "linkedin", "tiktok")  # las de labkit/ritmo.py
RITMO = LAB / "ritmo"  # estado.json y bitacora.jsonl, fuera de git
HILOS_SITIO = ROOT / "content" / "hilos_sitio.json"
PRUEBAS_ELEGIR = 5  # frases que se comprueban en el sitio antes de rendirse
CORPUS_SITIO = Path.home() / "dev" / "sitio-sdb" / "corpus" / "citas"


def _citas_del_corpus() -> list[dict]:
    import yaml
    cargador = getattr(yaml, "CSafeLoader", yaml.SafeLoader)  # son más de 11.000 archivos
    citas = []
    for f in sorted(CORPUS_SITIO.glob("*.md")):
        # Solo cierra el frontmatter una línea que sea «---»: hay URL que lo llevan dentro.
        partes = re.split(r"^---\s*$", f.read_text(encoding="utf-8"), maxsplit=2, flags=re.M)
        if len(partes) == 3:
            try:
                citas.append(yaml.load(partes[1], Loader=cargador) or {})
            except yaml.YAMLError as e:  # una cita ilegible no puede parar todas las horas
                print(f"cita ilegible, se salta: {f.name}: {e}", file=sys.stderr)
    return citas


def _palabras(texto: str) -> str:
    """Solo las palabras, en minúsculas y sin tildes: ni saltos, ni comillas, ni puntuación distinguen dos citas."""
    plano = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()
    return " ".join(re.findall(r"[a-z0-9]+", plano))


def _textos(nodo) -> list[str]:
    if isinstance(nodo, str):
        return [nodo]
    hijos = nodo.values() if isinstance(nodo, dict) else nodo if isinstance(nodo, list) else ()
    return [t for h in hijos for t in _textos(h)]


def _ya_en_produccion(citas: list[dict]) -> set[str]:
    """Slugs cuyas citas ya salieron por el publicador (content/published/), en cualquier texto de una pieza."""
    publicado = " | ".join(f" {_palabras(t)} " for f in PUBLICADAS.glob("*.json")
                           for t in _textos(json.loads(f.read_text(encoding="utf-8"))))
    return {c["slug"] for c in citas if c.get("texto") and f" {_palabras(c['texto'])} " in publicado}


PASOS_NARRADO_MOVIL = ("subir", "abrir", "musica", "pie", "publicar", "verificar", "descartar", "limpiar")
SALIDA_REVISAR = 3  # el paso terminó pero una persona debe mirar


def _exigir_cerrojo_narrado() -> None:
    """Todo paso de teléfono de un narrado exige el cerrojo de la ventana en manos de `narrado` y no abandonado.
    Nunca lo toma: eso lo hace la guía (`lock-tomar --dueno narrado --nuevo`). Se llama ANTES de tocar el teléfono
    o `narrado_movil`. ArgumentoNoValido (salida 2) con el dueño actual, o «nadie»."""
    dueno, desde = cerrojo._leer(LOCK) if LOCK.exists() else (None, None)
    ahora_ = ahora()
    futuro = desde is not None and desde > ahora_ + cerrojo.MARGEN_FUTURO
    if futuro:
        desde = None  # fecha futura: el cerrojo cuenta como abandonado, igual que en `cerrojo.tomar`
    abandonado = desde is None or ahora_ - desde >= cerrojo.ABANDONO
    if dueno != "narrado" or abandonado:
        if dueno is None:
            actual = "nadie"
        elif futuro:
            actual = f"{dueno} (con hora futura: reloj desajustado)"
        elif abandonado:
            actual = f"{dueno} (abandonado: más de 90 minutos)"
        else:
            actual = dueno
        raise ArgumentoNoValido(
            f"el cerrojo de la ventana no es de «narrado»: lo tiene {actual}. "
            "Toma el cerrojo con `lock-tomar --dueno narrado --nuevo` antes de cualquier paso del móvil")


def _narrado_movil(a) -> int:
    """`narrado subir|abrir|musica|pie|publicar|verificar|descartar|limpiar --pieza ID`: un paso del móvil por llamada.
    Salidas: 0 el paso hizo lo suyo; 2 negativa o mal uso; 3 terminó pero una persona debe mirar (`verificar`
    «incierto», `descartar` con problemas, `limpiar` sin borrar); 4 pantalla inesperada (con captura)."""
    from labkit import narrado as nr, narrado_movil as nm
    _exigir(bool(a.pieza) and bool(_NOMBRE.fullmatch(a.pieza)) and ".." not in a.pieza,
            f"{a.paso} exige --pieza con un id válido (letras, dígitos, punto, guion y guion bajo; sin «..»)")
    _exigir_cerrojo_narrado()
    if a.paso == "publicar":
        # Duplica a propósito la comprobación de `publicar`: no se llega al teléfono sin el estado «listo».
        paso = nr.estado_movil(a.pieza).get("paso")
        _exigir(paso == "listo", f"publicar exige el estado «listo» y el móvil de {a.pieza} está en {paso!r}")
    ev = _evidencia(f"NARRADO-{a.pieza}")
    ev.mkdir(parents=True, exist_ok=True)
    pasos = {"subir": nm.subir, "abrir": nm.abrir, "musica": nm.poner_musica, "pie": nm.poner_pie, "publicar": nm.publicar,
             "verificar": nm.verificar, "descartar": nm.descartar,
             "limpiar": lambda pieza, evid: nm.limpiar(pieza, evid)}
    codigos = {"verificar": lambda r: 0 if r.get("estado") == "verificado" else SALIDA_REVISAR,
               "descartar": lambda r: SALIDA_REVISAR if r.get("problemas") else 0,
               "limpiar": lambda r: 0 if r.get("borrado") is True else SALIDA_REVISAR}
    try:
        return _paso_telefono(ev, f"narrado-{a.paso}-inesperada", lambda: pasos[a.paso](a.pieza, ev),
                              codigos.get(a.paso, lambda r: 0))
    except nm.NoPublicar as e:
        emitir({"ok": False, "tipo": "NoPublicar", "error": str(e), "motivos": e.motivos})
        return 2
    except (ValueError, KeyError):
        raise  # `main` los trata como negativa (salida 2)
    except Exception as e:  # noqa: BLE001 — un error imprevisto de un paso: JSON y salida 1, no un traceback
        emitir({"ok": False, "tipo": type(e).__name__,
                "error": f"{type(e).__name__}: {e}. Revisa el estado antes de hacer nada más "
                         "(movil.json y registro.jsonl); nunca repitas `publicar`"})
        return 1


def cmd_narrado(a) -> int:
    """Reel narrado, un paso por llamada: elegir la pieza, construir el mp4 o anotar el veredicto visual."""
    from labkit import narrado as nr
    if a.paso in PASOS_NARRADO_MOVIL:
        return _narrado_movil(a)
    if a.paso == "figura":
        from labkit import narrado_figuras as nf
        datos = {"muestra": a.muestra, "tipo": a.tipo, "encuadre": a.encuadre, "persona": a.persona,
                 "murio": a.murio, "prompt": a.prompt,
                 "origen": f"Canva, generación de imagen, {datetime.now():%Y-%m-%d}"}
        entrada = nf.anadir(LAB / "narrados" / "figuras", a.id, Path(a.imagen), datos)
        emitir({"ok": True, "id": a.id, "figura": entrada})
        return 0
    if a.paso == "elegir":
        try:
            emitir({"ok": True, **nr.elegir()})
        except nr.SinCandidatas as e:
            emitir({"ok": False, "tipo": "SinCandidatas", "error": str(e)})
            return 2
        return 0
    _exigir(bool(a.pieza) and bool(_NOMBRE.fullmatch(a.pieza)), f"{a.paso} exige --pieza con un id válido")
    if a.paso == "revisar":
        _exigir(a.veredicto in ("PASS", "FAIL"), "revisar exige --veredicto PASS o FAIL")
        emitir({"ok": True, **nr.revisar(a.pieza, a.veredicto)})
        return 0
    informe = nr.construir(a.pieza, motor=a.motor)
    emitir(informe)
    if not informe["ok"]:
        print(f"narrado construir: falló en «{informe['fase']}»: " + " | ".join(informe["problemas"]),
              file=sys.stderr)
        return 2
    return 0


class _Toque:
    """Anota en el registro que se va a tocar «publicar», justo antes de hacerlo, y recuerda si se llegó a tocar.
    La línea del intento no lleva `publicado_en`: gasta la frase, pero no la da por publicada."""

    def __init__(self, a):
        self.a, self.tocado = a, False

    def __call__(self) -> None:
        from labkit import sitio_instagram as si
        si.anotar(REGISTRO_SITIO, {"run": self.a.run, "slug": self.a.slug or self.a.pieza, "superficie": self.a.superficie,
                                   "intento_en": ahora().isoformat(timespec="seconds")})
        self.tocado = True

    def campos(self) -> dict:
        return {"tocado": self.tocado} if self.a.paso == "publicar" else {}


def cmd_sitio(a) -> int:
    import random
    from labkit import sitio_instagram as si
    rng = random.Random()
    registro = si.leer_registro(REGISTRO_SITIO)
    recientes = [e["pista"] for e in reversed(registro) if e.get("pista")]  # LinkedIn no lleva música
    if a.paso == "elegir":
        return _sitio_elegir(registro, rng)
    if a.paso == "cola":
        return _sitio_cola()
    if a.dueno and not (cerrojo._leer(LOCK)[0] == a.dueno and cerrojo.tomar(LOCK, ahora(), a.dueno)):
        # Un ciclo que se atascó más de 90 min pudo ser relevado: el teléfono ya es de otro.
        emitir({"ok": False, "cerrojo": False, "error": f"el cerrojo no es de «{a.dueno}»: no se toca el teléfono"})
        return 3
    ev = _evidencia(a.run)
    ev.mkdir(parents=True, exist_ok=True)
    if a.superficie in ("linkedin", "threads", "tiktok"):
        return _sitio_directo(a, ev)
    _exigir(a.superficie in si.SUPERFICIES, "--superficie debe ser feed, reel, story, linkedin o threads")
    if a.paso == "compartir":
        _exigir(bool(a.url) != bool(a.archivo), "compartir exige --url (cita del sitio) o --archivo (pieza de la cola)")
    if a.paso == "enlace":
        _exigir(bool(a.url), "--url es obligatorio en este paso")
    if a.paso == "pie":
        _exigir(a.superficie in ("feed", "reel") and bool(a.pie), "pie es para feed o reel y exige --pie")
    if a.paso == "publicar":
        # El PASS del revisor visual (visual-qa-gate.md) es la única puerta: publicar-sin-confirmacion-humana.
        _exigir(a.veredicto == "PASS", "publicar exige --veredicto PASS del revisor visual")
        _exigir(bool((a.slug or a.pieza) and a.pista), "publicar exige --slug (o --pieza) y --pista para el registro")
    if a.paso == "verificar":
        _exigir(bool(a.pista), "verificar exige --pista")
    pie = Path(a.pie).read_text(encoding="utf-8").rstrip("\n") if a.pie else None
    toque = _Toque(a)

    def publicar() -> dict:
        res = si.publicar(a.superficie, ev, al_tocar=toque)
        si.anotar(REGISTRO_SITIO, {"run": a.run, "slug": a.slug or a.pieza, "superficie": a.superficie,
                                   "pista": a.pista, "publicado_en": res["publicado_en"],
                                   **({"pieza": a.pieza} if a.pieza else {})})
        if a.pieza:
            res["pieza_actualizada"] = _anotar_en_la_pieza(a.pieza, a.superficie, a.pista, res["publicado_en"], a.run)
        return res

    def compartir() -> dict:
        if a.archivo:
            return si.compartir_archivo(Path(a.archivo), a.superficie, ev)
        return si.compartir_desde_el_sitio(a.url, a.plantilla, a.superficie, ev)

    pasos = {
        "compartir": compartir,
        "musica": lambda: si.poner_musica(a.superficie, ev, recientes, rng),
        "enlace": lambda: si.poner_enlace(a.url, ev),
        "pie": lambda: si.escribir_pie(a.superficie, pie, ev, redes=si.redes_de_cruce(a.pieza)),
        "publicar": publicar,
        "verificar": lambda: si.verificar(a.superficie, ev, a.pista, pie),
    }
    return _paso_telefono(ev, f"sitio-{a.paso}-inesperada", pasos[a.paso], extra=toque.campos)


def _sitio_elegir(registro: list[dict], rng) -> int:
    """Una frase al azar que no ha salido nunca y cuya página responde, o salida 4."""
    from labkit import sitio_instagram as si
    try:
        hilos = json.loads(HILOS_SITIO.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        emitir({"ok": False, "error": f"no se sabe qué frases salieron ya en Threads: {e}"})
        return 4
    citas = _citas_del_corpus()
    usadas = si.usadas_siempre(registro, hilos)
    usadas |= _ya_en_produccion(si.aptas(citas, usadas))  # solo las que podrían salir: buscarlas todas tarda 11 s
    for _ in range(PRUEBAS_ELEGIR):
        cita = si.elegir_cita(citas, usadas, rng)
        if cita is None:
            emitir({"ok": False, "error": "no queda ninguna frase apta sin usar"})
            return 4
        url = f"{si.SITIO}{cita['slug']}/"
        publicada = si.esta_publicada(url)
        if publicada is None:
            emitir({"ok": False, "error": "sabiduriadebolsillo.net no responde: no se elige a ciegas"})
            return 4
        if publicada:
            break
        usadas.add(cita["slug"])  # retirada desde la última copia local del corpus
    else:
        emitir({"ok": False, "error": f"{PRUEBAS_ELEGIR} frases seguidas ya no están en el sitio: actualiza sitio-sdb"})
        return 4
    from labkit import ritmo
    quedan = len(si.aptas(citas, usadas))
    ritmo.guardar(RITMO / "estado.json", ritmo.anotar_reserva(ritmo.leer(RITMO / "estado.json"), quedan, ahora()))
    emitir({"ok": True, "run": f"SITIO-{datetime.now(timezone.utc):%Y%m%d-%H%M}",
            "slug": cita["slug"], "url": url, "texto": cita["texto"], "quedan": quedan,
            "autor": cita.get("autor"), "obra": (cita.get("procedencia") or {}).get("obra"),
            # Un diseño al azar por formato, independiente: el mismo ciclo puede salir en tres colores.
            "plantillas": {sup: rng.choice(si.PLANTILLAS) for sup in si.SUPERFICIES}})
    return 0


def cmd_ritmo(a) -> int:
    """El estado del ritmo automático: ver labkit/ritmo.py. Solo `estado` mira el teléfono, sin tocarlo."""
    from labkit import ritmo, telefono
    ruta = RITMO / "estado.json"
    estado = ritmo.leer(ruta)
    if a.paso == "estado":
        tel = telefono.estado()
        estado, seguir = ritmo.evaluar(estado, tel, ahora())
        ritmo.guardar(ruta, estado)
        pausadas = sorted(estado["pausas"])
        emitir({"ok": seguir, "seguir": seguir, "motivo": ritmo.motivo_telefono(tel)
                or (None if seguir else "todas las redes en pausa"),
                "pausadas": pausadas, "avisos": ritmo.pendientes(estado),
                "dueno": f"frase-{ahora():%Y%m%d-%H%M%S}"})  # el del cerrojo de este ciclo, distinto en cada uno
        return 0 if seguir else 4
    if a.paso == "avisado":
        aviso = estado.get("avisos", {}).get(a.clave)
        if aviso is None:
            return _rechazo("ArgumentoNoValido", [f"no hay ningún aviso «{a.clave}»"])
        if a.via == "mac":
            guion = "on run argv\ndisplay notification (item 2 of argv) with title (item 1 of argv)\nend run"
            try:
                r = subprocess.run(["osascript", "-e", guion, "Ritmo automático", aviso["texto"]],
                                   capture_output=True, text=True, timeout=20)
                error = r.stderr if r.returncode else None
            except (OSError, subprocess.TimeoutExpired) as e:
                error = str(e)
            if error is not None:
                emitir({"ok": False, "error": f"el aviso del Mac no salió: {error}"})
                return 4
        estado = ritmo.marcar_avisado(estado, a.clave)
    elif a.paso == "pausar":
        estado = ritmo.pausar(estado, a.red, a.motivo, ahora())
    elif a.paso == "reanudar":
        estado = ritmo.reanudar(estado, a.red)
    else:
        RITMO.mkdir(parents=True, exist_ok=True)
        linea = {"hora": datetime.now().astimezone().isoformat(timespec="seconds"),
                 "resultado": a.resultado, "detalle": a.detalle}
        with (RITMO / "bitacora.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(linea, ensure_ascii=False) + "\n")
        emitir({"ok": True, **linea})
        return 0
    ritmo.guardar(ruta, estado)
    emitir({"ok": True, "pausadas": sorted(estado.get("pausas", {})), "avisos": ritmo.pendientes(estado)})
    return 0


def _sitio_directo(a, ev: Path) -> int:
    """La foto cuadrada de la cita con el enlace en el pie, compartida en directo desde el sitio: la Página de
    LinkedIn (labkit/sitio_linkedin.py, decisión del 14 nov) o Threads (labkit/sitio_threads.py, 15 nov: el enlace
    con `?de=threads` es lo que traía visitas). Solo citas del sitio: ni música ni piezas de la cola."""
    from labkit import sitio_instagram as si
    if a.superficie == "threads":
        from labkit import sitio_threads as li
    elif a.superficie == "tiktok":
        from labkit import sitio_tiktok as li
    else:
        from labkit import sitio_linkedin as li
    red = a.superficie
    toque = _Toque(a)
    _exigir(a.paso in ("compartir", "pie", "publicar", "verificar", "descartar"),
            f"en {red} solo hay compartir, pie, publicar, verificar y descartar")
    _exigir(not a.pieza and not a.archivo, f"{red} solo publica citas del sitio, no piezas de la cola")
    if a.paso == "compartir":
        _exigir(bool(a.url), f"compartir en {red} exige --url")
    if a.paso == "pie":
        _exigir(bool(a.pie), f"pie exige --pie (el pie-{red}.txt que deja compartir)")
    if a.paso == "publicar":
        _exigir(a.veredicto == "PASS", "publicar exige --veredicto PASS del revisor visual")
        _exigir(bool(a.slug), f"publicar en {red} exige --slug para el registro")
    pie = Path(a.pie).read_text(encoding="utf-8").rstrip("\n") if a.pie else None

    def publicar() -> dict:
        res = li.publicar(ev, al_tocar=toque)
        si.anotar(REGISTRO_SITIO, {"run": a.run, "slug": a.slug, "superficie": red,
                                   "pista": a.pista if red == "tiktok" else None,
                                   "publicado_en": res["publicado_en"]})
        return res

    pasos = {
        "compartir": lambda: li.compartir(a.url, a.plantilla, ev),
        "pie": lambda: li.escribir_pie(pie, ev),
        "publicar": publicar,
        "verificar": lambda: li.verificar(ev),
        "descartar": lambda: li.descartar(ev),
    }
    return _paso_telefono(ev, f"{red}-{a.paso}-inesperada", pasos[a.paso], extra=toque.campos)


PUBLICADAS = ROOT / "content" / "published"


def _publicador():
    """src.publish y src.variants del publicador de la nube (render y pie de Instagram)."""
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from src import publish, variants
    return publish, variants


def _sitio_cola() -> int:
    """La pieza de la cola que lleva más tiempo esperando al móvil, con sus imágenes y su pie, o `pieza: null`."""
    from labkit import cola_instagram as cola
    from labkit import telefono
    publish, variants = _publicador()
    # Un ciclo sin teléfono no es un intento: el 13 nov tres ciclos sin adb gastaron los tres de re52-story
    # y el cuarto la habría abandonado sin haberla probado nunca.
    try:
        listo = telefono.adb("get-state", timeout=15).stdout.decode().strip() == "device"
    except telefono.TelefonoError:
        listo = False
    if not listo:
        emitir({"ok": False, "telefono": False, "serial": telefono.serial(),
                "error": "el teléfono no responde por adb (desconectado o «unauthorized»): no se cuenta intento"})
        return 4
    piezas =[(f, json.loads(f.read_text(encoding="utf-8"))) for f in sorted(PUBLICADAS.glob("*.json"))]
    ahora = datetime.now(timezone.utc).isoformat(timespec="seconds")
    abandonadas = []
    while (elegida := cola.elegir_pieza(piezas)) is not None:
        ruta, unit, _ = elegida
        pendientes = cola.contar_intento(unit, ahora)
        publish.save(unit, ruta)
        if pendientes:
            break
        abandonadas.append(unit["id"])
        piezas = [(f, u) for f, u in piezas if f != ruta]
    else:
        emitir({"ok": True, "pieza": None, "abandonadas": abandonadas})
        return 0
    run = f"COLA-{datetime.now(timezone.utc):%Y%m%d-%H%M}"
    ev = _evidencia(run)
    ev.mkdir(parents=True, exist_ok=True)
    archivos = {}
    # Se renderiza en la evidencia del run, no en assets/: allí hay tarjetas versionadas y pisarlas deja el árbol
    # sucio, y entonces el `git rebase` del ciclo se niega a correr (13 nov).
    publish.ASSETS = ev
    if "feed" in pendientes:
        archivos["feed"] = str(publish.render_card(unit))
    if {"reel", "story"} & set(pendientes):
        tarjeta = publish.render_card(unit)
        for s in ("reel", "story"):
            if s in pendientes:
                archivos[s] = str(cola.vertical_seguro(tarjeta, s, ev / f"{unit['id']}-{s}.png"))
    pie = ev / "pie.txt"
    pie.write_text(variants.build(unit, "instagram")["text"], encoding="utf-8")
    emitir({"ok": True, "pieza": unit["id"], "ruta": str(ruta.relative_to(ROOT)), "run": run,
            "superficies": pendientes, "archivos": archivos, "pie": str(pie),
            "intento": unit["intentos_telefono"], "abandonadas": abandonadas})
    return 0


def _anotar_en_la_pieza(pieza: str, superficie: str, pista: str, publicado_en: str, run: str) -> str:
    from labkit import cola_instagram as cola
    publish, _ = _publicador()
    ruta = PUBLICADAS / f"{pieza}.json"
    unit = json.loads(ruta.read_text(encoding="utf-8"))
    cola.anotar_publicada(unit, superficie, pista, publicado_en, run)
    publish.save(unit, ruta)
    return str(ruta.relative_to(ROOT))


def cmd_ig(a) -> int:
    from labkit import instagram_feed as ig
    ev = _evidencia(a.run)
    pie = subido = None
    if a.paso in ("pie", "compartir"):
        _exigir(bool(a.pie), "--pie es obligatorio en este paso")
        pie = Path(a.pie).read_text(encoding="utf-8").rstrip("\n")
    if a.paso == "abrir":
        _exigir(bool(a.subido_en), "--subido-en es obligatorio en abrir (lo devuelve telefono-subir)")
        try:
            subido = datetime.fromisoformat(a.subido_en)
        except ValueError as e:
            raise ArgumentoNoValido(f"--subido-en no es una fecha ISO 8601: {a.subido_en!r}") from e
        _exigir(subido.tzinfo is not None, "--subido-en necesita zona horaria")
    _exigir(not a.produccion_cercana or a.paso == "compartir", "--produccion-cercana solo vale en compartir")
    if a.paso == "compartir":
        _exigir(bool(a.tema) and a.publicaciones_antes is not SIN_PUBLICACIONES_ANTES,
                "compartir exige --tema y --publicaciones-antes (none si ig abrir lo dio null)")
    pasos = {
        "abrir": lambda: ig.abrir_nueva_publicacion(ev, subido),
        "recorte": lambda: {"captura": ig.alternar_recorte(ev)},
        "editor": lambda: {"captura": ig.siguiente(ev, "ig-02b-editor")},
        "audio": lambda: ig.anadir_audio_sugerido(ev),
        "detalles": lambda: _confirmar_tema(ig, ev, a.tema),
        "pie": lambda: {"captura": ig.escribir_pie(pie, ev)},
        # compartir sale con 5 si el envío no queda confirmado, para conciliar antes de nada
        "compartir": lambda: ig.compartir(pie, a.tema, ev, a.publicaciones_antes,
                                          produccion_cercana=a.produccion_cercana,
                                          tema_confirmado=_tema_confirmado(ev, a.tema)),
    }
    codigo_de = (lambda res: 0 if res["estado"] == "confirmado" else 5) if a.paso == "compartir" else (lambda res: 0)
    return _paso_telefono(ev, f"ig-inesperada-{a.paso}", pasos[a.paso], codigo_de)


class Analizador(argparse.ArgumentParser):
    """argparse que, ante un error de argumentos, emite el mismo JSON que el resto de errores
    (sale con 2). Los subanalizadores heredan la clase."""

    def error(self, message: str):
        emitir({"ok": False, "tipo": "ArgumentoNoValido", "error": message})
        raise SystemExit(2)


def _dueno(valor: str) -> str:
    """Type de argparse: los dueños fijos o el de un ciclo del ritmo, que da `ritmo estado`."""
    if valor in DUENOS_VENTANA or re.fullmatch(r"frase-\d{8}-\d{6}", valor):
        return valor
    raise argparse.ArgumentTypeError(f"debe ser uno de {', '.join(DUENOS_VENTANA)} o frase-AAAAMMDD-HHMMSS")


def construir() -> argparse.ArgumentParser:
    ap = Analizador(prog="lab.py")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("preflight").set_defaults(func=cmd_preflight)
    p = sub.add_parser("esperar", help="pausa de hasta 120 s mientras llega la notificación de un revisor")
    p.add_argument("--segundos", type=int, default=30)
    p.set_defaults(func=cmd_esperar)
    p = sub.add_parser("lock-tomar")
    p.add_argument("--dueno", type=_dueno, required=True)
    p.add_argument("--nuevo", action="store_true", help="falla si hay un cerrojo vigente, aunque sea del mismo dueño")
    p.set_defaults(func=cmd_lock_tomar)
    p = sub.add_parser("lock-soltar")
    p.add_argument("--dueno", type=_dueno, required=True)
    p.set_defaults(func=cmd_lock_soltar)

    p = sub.add_parser("turno")
    p.add_argument("--ahora", help=argparse.SUPPRESS)
    p.add_argument("--marcar", action="store_true", help="anota este turno como atendido si toca")
    p.set_defaults(func=cmd_turno)

    p = sub.add_parser("encargo-nuevo")
    p.add_argument("--cell", action="append", required=True)
    p.add_argument("--family", required=True)
    p.add_argument("--brief", required=True)
    p.add_argument("--do-not-use", action="append")
    p.add_argument("--formato", required=True, help="JSON, p. ej. '{\"nativo\":\"feed_single_image\",\"ancho\":1080,\"alto\":1350}'")
    p.add_argument("--prompt-file", required=True)
    p.add_argument("--restriccion", action="append")
    p.add_argument("--variantes", type=int, default=1)
    p.add_argument("--borrador", action="store_true",
                   help="admite celdas de recetas aún no promovidas (solo ventana manual)")
    p.set_defaults(func=cmd_encargo_nuevo)
    sub.add_parser("encargos").set_defaults(func=cmd_encargos)
    p = sub.add_parser("encargo-revisar")
    p.add_argument("--encargo", required=True)
    grupo = p.add_mutually_exclusive_group(required=True)
    grupo.add_argument("--aprobado", action="store_true")
    grupo.add_argument("--rechazado", dest="aprobado", action="store_false")
    p.add_argument("--motivo", required=True)
    p.add_argument("--correccion")
    p.set_defaults(func=cmd_encargo_revisar)
    p = sub.add_parser("encargo-usado")
    p.add_argument("--encargo", required=True)
    p.add_argument("--run", required=True)
    p.set_defaults(func=cmd_encargo_usado)
    p = sub.add_parser("seleccionar")
    p.add_argument("--max", type=int, default=2)
    p.add_argument("--sin-telefono", action="store_true", help="descarta celdas android_native")
    p.set_defaults(func=cmd_seleccionar)
    p = sub.add_parser("receta")
    p.add_argument("--celda", required=True)
    p.add_argument("--borrador", action="store_true", help="también recetas aún no promovidas (solo ventana manual)")
    p.set_defaults(func=cmd_receta)

    p = sub.add_parser("render")
    p.add_argument("--encargo", required=True)
    p.add_argument("--variante", type=int, default=1)
    p.add_argument("--formato", choices=("feed", "story"), required=True)
    p.add_argument("--titular", required=True, help="tres líneas separadas por |")
    p.add_argument("--subtitulo", required=True)
    p.add_argument("--aviso", default="", help='p. ej. "PRESENTADORA FICTICIA"')
    p.add_argument("--panel-rgb", type=_rgb, default=(5, 39, 73))
    p.add_argument("--accent-rgb", type=_rgb, default=(176, 220, 236))
    p.add_argument("--salida", required=True, help="nombre de archivo .jpg o .jpeg, sin ruta")
    p.set_defaults(func=cmd_render)
    p = sub.add_parser("tarjeta")
    p.add_argument("--familia", required=True)
    p.add_argument("--cita", required=True)
    p.add_argument("--autor", required=True)
    p.add_argument("--salida", required=True, help="nombre de archivo .png, sin ruta")
    p.add_argument("--variante", choices=("cream", "gold"), default="cream")
    p.set_defaults(func=cmd_tarjeta)

    p = sub.add_parser("codex-tomar")
    p.add_argument("--owner", choices=encargos.DUENOS_GENERACION, required=True)
    p.add_argument("--max", type=int, default=2)
    p.set_defaults(func=cmd_codex_tomar)
    p = sub.add_parser("codex-generado")
    p.add_argument("--encargo", required=True)
    p.add_argument("--owner", choices=encargos.DUENOS_GENERACION, required=True)
    p.add_argument("--imagen", action="append", required=True)
    p.set_defaults(func=cmd_codex_generado)
    p = sub.add_parser("codex-fallo")
    p.add_argument("--encargo", required=True)
    p.add_argument("--owner", choices=encargos.DUENOS_GENERACION, required=True)
    p.add_argument("--nota", required=True)
    p.set_defaults(func=cmd_codex_fallo)
    p = sub.add_parser("generar")
    p.add_argument("--encargo", required=True)
    p.add_argument("--timeout", type=int, default=TIMEOUT_CODEX_S)
    p.set_defaults(func=cmd_generar)

    p = sub.add_parser("manifiesto-api")
    p.add_argument("--run-group", required=True)
    p.add_argument("--asset", required=True)
    p.add_argument("--caption", action="append", required=True, help="plataforma=ruta_del_pie")
    p.add_argument("--family")
    p.set_defaults(func=cmd_manifiesto_api)
    p = sub.add_parser("manifiesto-verificacion")
    p.add_argument("--run-group", required=True)
    p.add_argument("--post", action="append", default=[], help="plataforma=post_id")
    p.add_argument("--instagram-shortcode", help="shortcode del permalink (publicaciones por teléfono)")
    p.add_argument("--superficie", action="append", default=[], help="plataforma=story|feed")
    p.set_defaults(func=cmd_manifiesto_verificacion)

    p = sub.add_parser("metricas-registrar")
    p.add_argument("--run", required=True)
    p.add_argument("--run-group", required=True, help="debe coincidir con run_group_id del resultado")
    p.add_argument("--resultado", required=True, help="ruta del verification-result.json dentro del repo")
    p.add_argument("--instantanea", required=True, choices=metricas.INSTANTANEAS)
    p.set_defaults(func=cmd_metricas_registrar)

    p = sub.add_parser("telefono-subir")
    p.add_argument("--local", required=True, help="imagen bajo experiments/media-lab/ (.png, .jpg o .jpeg)")
    p.set_defaults(func=cmd_telefono_subir)
    p = sub.add_parser("telefono-captura")
    p.add_argument("--run", required=True)
    p.add_argument("--nombre", required=True)
    p.set_defaults(func=cmd_telefono_captura)
    p = sub.add_parser("telefono-atras")
    p.add_argument("--app", choices=textos.APPS_TELEFONO, default="instagram",
                   help="app que debe estar en primer plano (por defecto instagram, forma de la fase 1)")
    p.add_argument("--run", required=True)
    p.add_argument("--nombre", required=True)
    p.set_defaults(func=cmd_telefono_atras)
    p = sub.add_parser("telefono-descartar")
    p.add_argument("--app", choices=textos.APPS_TELEFONO, required=True,
                   help="app cuyo diálogo de descarte exacto se espera")
    p.add_argument("--run", required=True)
    p.add_argument("--nombre", required=True)
    p.set_defaults(func=cmd_telefono_descartar)
    p = sub.add_parser("sonda")
    p.add_argument("app", choices=textos.APPS_TELEFONO + ("edits",), help="app del teléfono")
    p.add_argument("accion", choices=ACCIONES_SONDA,
                   help="tocar exige un criterio; las demás no admiten ninguno")
    p.add_argument("--run", required=True)
    p.add_argument("--nombre", required=True)
    p.add_argument("--supervisada", action="store_true",
                   help="obligatorio: sesión de exploración dirigida, nunca desde la ventana desatendida")
    grupo = p.add_mutually_exclusive_group()
    grupo.add_argument("--texto", help="etiqueta exacta del nodo")
    grupo.add_argument("--desc", help="etiqueta exacta del nodo")
    grupo.add_argument("--resource-id", help="id del nodo; basta el final tras /")
    p.set_defaults(func=cmd_sonda)
    p = sub.add_parser("fixture-podar")
    p.add_argument("--app", choices=textos.APPS_TELEFONO, required=True, help="app del teléfono")
    p.add_argument("--desde", required=True, help="volcado crudo bajo experiments/media-lab/evidence/android/")
    p.add_argument("--pantalla", required=True, help="nombre del fixture, sin .xml")
    p.set_defaults(func=cmd_fixture_podar)
    p = sub.add_parser("ig")
    p.add_argument("paso", choices=("abrir", "recorte", "editor", "audio", "detalles", "pie", "compartir"))
    p.add_argument("--run", required=True)
    p.add_argument("--pie", help="archivo del pie (pie, compartir)")
    p.add_argument("--subido-en", help="subido_en que devolvió telefono-subir (abrir)")
    p.add_argument("--tema", help="tema que devolvió ig audio (detalles, compartir)")
    p.add_argument("--publicaciones-antes", type=_publicaciones_antes, default=SIN_PUBLICACIONES_ANTES,
                   help="entero ≥ 0 de ig abrir; none o null si lo dio null")
    p.add_argument("--produccion-cercana", action="store_true",
                   help="preflight trajo espera: un confirmado baja a confirmado_sin_conteo (compartir)")
    p.set_defaults(func=cmd_ig)

    p = sub.add_parser("sitio", help="cita de sabiduriadebolsillo.net a Story o Reel, un paso por llamada")
    p.add_argument("paso", choices=("elegir", "cola", "compartir", "musica", "enlace", "pie", "publicar", "verificar",
                                     "descartar"))
    p.add_argument("--run", help="id del run (todos los pasos salvo elegir)")
    p.add_argument("--superficie", choices=("feed", "reel", "story", "linkedin", "threads", "tiktok"))
    p.add_argument("--url", help="URL de la Página de Cita (compartir, enlace)")
    p.add_argument("--plantilla", default="papel", choices=("papel", "tinta", "siena"))
    p.add_argument("--pie", help="archivo del pie: el pie.txt que deja compartir (pie, verificar de feed y reel)")
    p.add_argument("--slug", help="slug de la cita (publicar)")
    p.add_argument("--pista", help="título de la pista que devolvió musica (publicar, verificar)")
    p.add_argument("--veredicto", help="última línea del revisor visual: PASS (publicar)")
    p.add_argument("--dueno", type=_dueno, help="dueño del cerrojo: si ya no lo tiene, sale con 3 sin tocar nada")
    p.add_argument("--archivo", help="imagen de la pieza de la cola que devolvió `sitio cola` (compartir)")
    p.add_argument("--pieza", help="id de la pieza de la cola (pie, publicar): cruces apagados y la pieza anotada")
    p.set_defaults(func=cmd_sitio)

    p = sub.add_parser("ritmo", help="ritmo automático: teléfono disponible, avisos, redes en pausa y bitácora")
    p.set_defaults(func=cmd_ritmo)
    ps = p.add_subparsers(dest="paso", required=True, metavar="paso")
    ps.add_parser("estado", help="si se puede publicar y qué avisos hay que enviar (4 si no se puede)")
    q = ps.add_parser("avisado", help="el aviso ya se envió; con --via mac lo envía este comando")
    q.add_argument("--clave", required=True)
    q.add_argument("--via", required=True, choices=("push", "mac"))
    q = ps.add_parser("pausar", help="dejar de publicar en una red hasta que el usuario la reanude")
    q.add_argument("--red", required=True, choices=REDES_RITMO)
    q.add_argument("--motivo", required=True)
    q = ps.add_parser("reanudar", help="quitar la pausa de una red (solo cuando lo diga el usuario)")
    q.add_argument("--red", required=True, choices=REDES_RITMO)
    q = ps.add_parser("fin", help="anotar en la bitácora cómo acabó la hora")
    q.add_argument("--resultado", required=True, choices=("publicado", "parcial", "saltado"))
    q.add_argument("--detalle", required=True)

    p = sub.add_parser("narrado", help="reel narrado de una cita: elegir, construir y revisar, un paso por llamada")
    p.set_defaults(func=cmd_narrado)
    ps = p.add_subparsers(dest="paso", required=True, metavar="paso")
    ps.add_parser("elegir", help="la primera pieza elegible")
    q = ps.add_parser("figura", help="recortar una imagen de fondo verde y anotarla como figura, sin aprobar")
    q.add_argument("--id", required=True, help="id de la figura nueva")
    q.add_argument("--imagen", required=True, help="imagen original, sobre fondo verde liso")
    q.add_argument("--muestra", required=True, help="qué muestra")
    q.add_argument("--tipo", required=True, choices=("retrato", "silueta", "objeto"))
    q.add_argument("--encuadre", required=True, choices=("medio", "entero"))
    q.add_argument("--persona", default="", help="de quién es (retratos)")
    q.add_argument("--murio", type=int, help="año de su muerte (retratos)")
    q.add_argument("--prompt", default="", help="instrucciones con que se generó")
    q = ps.add_parser("construir", help="construir el mp4 de la pieza")
    q.add_argument("--pieza", help="id de la pieza")
    q.add_argument("--motor", default="kokoro", choices=("kokoro", "say"), help="motor de voz")
    q = ps.add_parser("revisar", help="anotar el veredicto del revisor visual")
    q.add_argument("--pieza", help="id de la pieza")
    q.add_argument("--veredicto", help="PASS o FAIL del revisor visual")
    for paso, ayuda in (("subir", "subir el mp4 revisado al teléfono"), ("abrir", "abrir el reel en Instagram"),
                        ("musica", "tras abrir: canción a volumen 1 y voz a 100"),
                        ("pie", "pegar el pie"), ("publicar", "compartir, una sola vez (no admite más opciones que --pieza)"),
                        ("verificar", "comprobar que salió: recuento y pie"),
                        ("descartar", "salida de cualquier paso anterior a publicar"),
                        ("limpiar", "borrar el vídeo que verificar conservó")):
        q = ps.add_parser(paso, help=f"móvil, con el cerrojo «narrado»: {ayuda}", allow_abbrev=False)
        q.add_argument("--pieza", required=True, help="id de la pieza")

    return ap


def main() -> int:
    a = construir().parse_args()
    try:
        encargo_id = getattr(a, "encargo", None)
        if encargo_id is not None:
            _exigir(bool(encargos._ID.fullmatch(encargo_id)), f"--encargo no válido: {encargo_id!r}")
        for campo in ("run", "nombre"):
            valor = getattr(a, campo, None)
            if valor is not None:
                _exigir(bool(_NOMBRE.fullmatch(valor)),
                        f"--{campo} solo admite letras, dígitos, punto, guion y guion bajo: {valor!r}")
        return a.func(a)
    except (encargos.EncargoError, manifiesto.ManifiestoError, OSError, ValueError, KeyError) as e:
        emitir({"ok": False, "tipo": type(e).__name__, "error": str(e)})
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
