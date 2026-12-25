"""
Generador de la página de un reel narrado en el diseño «collage» (papeles, figuras recortadas y stop-motion).

`bloques` agrupa las escenas que comparten decorado; `html` pinta cada bloque con su molde (`MOLDES`) en una
sola página con una línea de tiempo GSAP en pausa, y `escribir` deja el proyecto en disco sin nada de red.
Cada molde devuelve su par marcado/animación, con los segundos absolutos del reel.

Todo el texto queda en la zona segura (x 120–780, y 288–1248) también con la cámara al máximo: escala 1,05
con origen en (450, 768). Los bloques sobrios, y la mitad oscura de un contraste, solo funden y se
desplazan despacio.
"""
from __future__ import annotations

import json
import re
import shutil
from html import escape
from pathlib import Path
from types import SimpleNamespace

from . import narrado_collage_piezas as pz
from . import narrado_figuras as nf
from . import narrado_papel as npa
from .narrado_guion import FUNCIONALES, clave, tono
from .narrado_proyecto import FUENTES, PLANTILLA, _n

IMAGENES = PLANTILLA / "collage" / "imagenes"
MOLDE_DE = {"tachado": "hoja", "cita": "hoja", "nombre_ano": "retrato", "texto": "texto",
            "contraste": "contraste", "pregunta": "cierre"}
SUBE, SUBE_SOBRIO = 0.5, 0.8     # s que tarda en subir la hoja de un bloque
ARRANQUE = 0.05                  # la mano tira de la etiqueta, tras el fin de la frase del `tachado`
SELLO = 0.93                     # cae el sello, tras el fin de esa frase; todo cabe en su pausa de 1,3 s
CAE_SELLO = 0.17                 # lo que tarda en caer: toca el papel en SELLO + CAE_SELLO
RETIRADA = 1.1                   # s que tarda en irse la etiqueta de un `tachado` sobrio

HOJA_ARRIBA, HOJA_ALTO = 250, 690
ETIQUETA_ARRIBA = 765
CITA_IZQ, CITA_ANCHO = 150, 600
FILA_HOJA, FILA_RETRATO = 1070, 1125     # centro de las filas de rótulos
PAPEL_ANCHO, PAPEL_TEXTO = 300, 240      # contraste: cada papel y su texto
CLARO, OSCURO = 290, 610                 # contraste: centro de los papeles de cada mitad


def bloques(escenas: list[dict]) -> list[dict]:
    """Los decorados del reel, en orden: qué escenas comparte cada uno y con qué molde se pinta."""
    salida: list[dict] = []
    for i, e in enumerate(escenas):
        tipo, suyo = e["tipo"], tono(escenas, i)
        previo = salida[-1] if salida else None
        if previo and previo["tono"] == suyo:
            tipos = [escenas[k]["tipo"] for k in previo["escenas"]]
            suelto = tipo == "texto" and not e.get("figura") and not e.get("decorado")
            if suelto or (tipo == "cita" and "tachado" in tipos and "cita" not in tipos):
                previo["escenas"].append(i)
                continue
        salida.append({"molde": MOLDE_DE[tipo], "escenas": [i], "tono": suyo, "figura": e.get("figura"),
                       "decorado": list(e.get("decorado") or [])})
    return salida


def _paletas(bs: list[dict]) -> list[str]:
    """verde, terracota o noche. Dos bloques normales seguidos de retrato o texto no repiten la terracota."""
    salida: list[str] = []
    for k, b in enumerate(bs):
        if b["tono"] == "sobrio":
            salida.append("noche")
        elif b["molde"] in ("hoja", "cierre"):
            salida.append("verde")
        elif b["molde"] != "contraste" and k and salida[-1] == "terracota" and bs[k - 1]["molde"] == b["molde"]:
            salida.append("verde")
        else:
            salida.append("terracota")
    return salida


# ── piezas comunes de los moldes ────────────────────────────────────────────────────────────

def _figura(c, id_: str, ficha: dict, izq: float, arriba: float, ancho: float, pies: float) -> str:
    """La figura entera dentro de su caja, apoyada en `pies` o, si su ficha trae `alza`, esos píxeles más arriba."""
    pies -= ficha.get("alza", 0)
    marcado = (f'<img class="r" src="assets/figuras/{escape(ficha["archivo"], quote=True)}" '
               f'style="{pz.caja(izq, arriba, ancho, pies - arriba)};object-fit:contain;object-position:50% 100%"/>')
    return pz.capa(marcado, id_, f"transform-origin:{_n(izq + ancho / 2)}px {_n(pies)}px")


def _filas_de_texto(c, k: int, centro: float) -> list[pz.Fila]:
    """El texto de la escena `k` del bloque en papeles: sus rótulos o, sin ellos, `texto` por líneas."""
    i, e, t, r = c.escenas[k]
    p, id_ = e["pantalla"], f"b{c.b}e{k}"
    if p.get("rotulos"):
        return _filas_de_rotulos(c, k, list(zip(p["rotulos"], r["rotulos"])), centro)
    px, lineas = pz.parrafo(p["texto"], pz.ANCHO_FILA - 2 * pz.MARGEN, 220, 66, 34, 1.6, "texto", i + 1)
    empiezan, n = [], 0
    for linea in lineas:
        empiezan.append(r["palabras"][n])
        n += len(linea.split())
    marcado, js = pz.papeles_por_linea(id_, lineas, px, empiezan, centro - len(lineas) * px * .8, c.sobrio, alto=1.6)
    return [pz.Fila(f"{id_}t", empiezan[0], marcado, js)]


def _filas_de_rotulos(c, k: int, rotulos: list[tuple[str, float]], centro: float, sufijo: str = "") -> list[pz.Fila]:
    i, e, _, _ = c.escenas[k]
    cabe = min(npa.ajustar(x, pz.ANCHO_FILA - 2 * pz.MARGEN, pz.PX_ROTULO, pz.PX_ROTULO_MIN, "rotulos", i + 1)
               for x, _ in rotulos)
    # Algo más pequeños si así van más juntos: menos filas son más tiempo para leer cada una
    px = min(range(cabe, max(pz.PX_ROTULO_MIN, round(cabe * .85)) - 1, -1),
             key=lambda n: (len(npa.filas([x for x, _ in rotulos], n, pz.ANCHO_FILA, pz.HUECO, pz.MARGEN)), -n))
    vivo = "crema" if c.sobrio else "rojo" if e["tipo"] == "tachado" else "amarillo"
    return pz.filas_de_rotulos(f"b{c.b}e{k}{sufijo}", rotulos, px, centro, e["pantalla"].get("destacar") or [],
                               vivo, c.sobrio)


def _medir_campo(c, campo: str, alto: int = 200) -> tuple[int, list[str], float]:
    """Letra, líneas y alto que ocupa en papeles un campo de la primera escena del bloque."""
    i, e, _, _ = c.escenas[0]
    px, lineas = pz.parrafo(e["pantalla"][campo], pz.ANCHO_FILA - 2 * pz.MARGEN, alto, 70, 34, 1.6, campo, i + 1)
    return px, lineas, len(lineas) * px * 1.6


def _fila_de_campo(c, campo: str, cuando: float, arriba: float | None = None, centro: float = FILA_RETRATO,
                   visible: bool = False, alto: int = 200) -> pz.Fila:
    """Un campo suelto en papeles, desde `arriba` o centrados a la altura `centro`."""
    px, lineas, mide = _medir_campo(c, campo, alto)
    fin = max(c.escenas[0][2]["fin"], cuando)
    marcado, js = pz.papeles_por_linea(f"b{c.b}{campo}", lineas, px, pz.repartir(lineas, cuando, fin),
                                       centro - mide / 2 if arriba is None else arriba, c.sobrio, visible=visible,
                                       alto=1.6)
    return pz.Fila(f"b{c.b}{campo}f", cuando, marcado, js)


def _continuacion(c, centro: float) -> list[pz.Fila]:
    """Las filas de las escenas `texto` que siguen en el decorado del bloque."""
    return [fila for k, (_, e, _, _) in enumerate(c.escenas) if k and e["tipo"] == "texto"
            for fila in _filas_de_texto(c, k, centro)]


def _escenario(c, ficha: dict | None, arriba: float, pies: float, golpe: float) -> tuple[str, list[str]]:
    """Fondo, decorado y figura de un retrato o de un texto. La figura `entero` pisa el suelo en `pies`; a la
    `medio` la tapa por abajo una tira de papel. En `golpe`, el último acento, saltan los rayos."""
    b, js = c.b, []
    entero = bool(ficha) and ficha["encuadre"] == "entero"
    figura = _figura(c, f"b{b}fig", ficha, 20, arriba, 860, pies) if ficha else ""
    capas = [pz.capa(pz.fondo(c.paleta, c.abre))]
    base = pies if entero else 1010
    if c.sobrio:
        mas, menos = _decorado_sobrio(c, base)
        capas += mas
        js += menos
        capas.append(pz.capa(pz.suelo("noche", base + 260)) if entero or not ficha else "")
        capas.insert(-1, figura)
        if ficha and not entero:
            capas.append(pz.capa(pz.suelo("noche", pies - 150)))
        return "".join(capas), js

    centro = arriba + (200 if not entero else (pies - arriba) * .35)
    capas.append(pz.capa(
        pz.img("rayos", f"left:-300px;top:{_n(centro - 750)}px;width:1500px;opacity:0", f"b{b}rayos")
        + pz.img("disco", f"left:100px;top:{_n(centro - 350)}px;width:700px{"" if c.abre else ";transform:scale(0)"}", f"b{b}disco", "s")))
    rayos = c.llega + .3 if "sol" in c.bloque["decorado"] else golpe
    js += [f'ver("#b{b}rayos", {_n(rayos)});',
           f'a("#b{b}rayos", {{scale:.3}}, {{scale:1}}, .42, "back.out(1.4)", {_n(rayos)});',
           f'a("#b{b}rayos", {{rotation:-4}}, {{rotation:4}}, {_n(max(1, c.hasta - rayos))}, "none", {_n(rayos)});']
    if not c.abre:
        js.append(f'a("#b{b}disco", {{scale:0}}, {{scale:1}}, .42, "back.out(1.6)", {_n(c.llega - .12)});')
    if not ficha:
        return "".join(capas) + pz.capa(pz.ESCRITORIO), js
    tira = pz.capa(pz.suelo(c.paleta, pies - 110 if entero else pies - 150))
    capas += [tira, figura] if entero else [figura, tira]
    if not c.abre:
        js += [f'tl.set("#b{b}fig", {{y:1500}}, 0);',
               f'a("#b{b}fig", {{y:1500, rotation:5}}, {{y:0, rotation:0}}, .5, "back.out(1.3)", {_n(c.llega - .2)});']
    # La figura no se queda quieta: se mece a un lado y a otro, y da un respingo con el acento
    t, lado, antes = c.llega + 1.3, -1, 0
    while t + .5 < golpe:
        js.append(f'a("#b{b}fig", {{rotation:{antes}}}, {{rotation:{lado * .8}}}, .5, "sine.inOut", {_n(t)});')
        t, lado, antes = t + 1.2, -lado, lado * .8
    js.append(f'a("#b{b}fig", {{rotation:{antes}, y:0}}, {{rotation:0, y:-14}}, .25, "power2.out", {_n(golpe)});')
    return "".join(capas), js


def _decorado_sobrio(c, base: float) -> tuple[list[str], list[str]]:
    """Sol de papel, tierra y alambrada. La alambrada se abre, y el sol sube, al empezar el `texto` que
    continúa el bloque; hasta entonces todo está quieto."""
    b, js, capas = c.b, [], []
    alambrada = "alambrada" in c.bloque["decorado"]
    sigue = next((t["inicio"] for k, (_, e, t, _) in enumerate(c.escenas) if k and e["tipo"] == "texto"), None)
    if "sol" in c.bloque["decorado"]:
        halo = ("background:radial-gradient(circle,rgba(255,226,164,.75) 18%,rgba(255,214,140,.28) 42%,"
                "transparent 68%)")
        capas.append(pz.capa(
            f'<div id="b{b}halo" style="{pz.caja(-250, base - 1100, 1400, 1400)};{halo};opacity:0"></div>'
            + pz.img("alba", f"left:120px;top:{_n(base - 730)}px;width:660px;opacity:.35", f"b{b}sol")))
        t = c.llega + .5 if sigue is None else sigue
        js += [f'tl.set("#b{b}sol", {{y:120}}, 0);',
               f'f("#b{b}sol", {{opacity:.35, y:120}}, {{opacity:1, y:0}}, 2.6, "sine.inOut", {_n(t)});',
               f'f("#b{b}halo", {{opacity:0}}, {{opacity:1}}, 2.8, "sine.inOut", {_n(t)});']
    capas.append(pz.capa(pz.img("suelo1", f"left:-40px;top:{_n(base - 210)}px;width:1160px;height:2160px")))
    if alambrada:
        lado = f"top:{_n(base - 620)}px;width:640px;transform-origin"
        capas.append(pz.capa(pz.img("alambre_i", f"left:-190px;{lado}:0 50%", f"b{b}ai", "s")
                             + pz.img("alambre_d", f"left:450px;{lado}:100% 50%", f"b{b}ad", "s")))
        if sigue is not None:
            js += [f'f("#b{b}ai", {{scaleX:1, x:0}}, {{scaleX:.42, x:45}}, 1.5, "sine.inOut", {_n(sigue)});',
                   f'f("#b{b}ad", {{scaleX:1, x:0}}, {{scaleX:.42, x:70}}, 1.5, "sine.inOut", {_n(sigue)});']
    capas.append(pz.capa(pz.img("suelo2", f"left:-40px;top:{_n(base - 110)}px;width:1160px;height:2160px")))
    figura = c.figuras.get(c.bloque["figura"]) if c.bloque["figura"] else None
    if alambrada and sigue is not None and figura and figura["encuadre"] == "entero":
        for k in range(5):      # cinco pasos hacia el fondo
            t, s, g = sigue + .6 + k * .5, 1 - .035 * k, .5 if k % 2 else -.5
            js += [f'f("#b{b}fig", {{scale:{_n(s)}, y:0, rotation:{g}}}, {{scale:{_n(s - .0175)}, y:-7, rotation:0}}, '
                   f'.25, "sine.inOut", {_n(t)});',
                   f'f("#b{b}fig", {{scale:{_n(s - .0175)}, y:-7, rotation:0}}, {{scale:{_n(s - .035)}, y:0, '
                   f'rotation:{-g}}}, .25, "sine.inOut", {_n(t + .25)});']
    return capas, js


def _camara(c, golpe: float | None = None) -> list[str]:
    """Un acercamiento lento y seguido; con `golpe`, un empujón corto en ese instante."""
    cam = f'"#cam{c.b}"'
    if c.sobrio:
        return [f'f({cam}, {{scale:1.05}}, {{scale:1}}, {_n(c.hasta - c.desde)}, "none", {_n(c.desde)});']
    if golpe is None or not c.llega + .5 < golpe < c.hasta - .5:
        return [f'f({cam}, {{scale:1}}, {{scale:1.04}}, {_n(c.hasta - c.desde)}, "none", {_n(c.desde)});']
    return [f'f({cam}, {{scale:1}}, {{scale:1.02}}, {_n(golpe - c.desde)}, "none", {_n(c.desde)});',
            f'f({cam}, {{scale:1.02}}, {{scale:1.04}}, .4, "power3.out", {_n(golpe)});',
            f'f({cam}, {{scale:1.04}}, {{scale:1.05}}, {_n(c.hasta - golpe - .4)}, "none", {_n(golpe + .4)});']


def _hoja_con_cita(c, arriba: float, alto: float, cita_arriba: float, cita_alto: float, px_max: int, px_min: int,
                   marca: bool) -> str:
    px, lineas = pz.parrafo(f"“{c.cita}”", CITA_ANCHO, cita_alto, px_max, px_min, 1.17, "cita", c.cita_escena)
    aire = max(0, (cita_alto - len(lineas) * px * 1.17) / 2)
    return (pz.img("hoja", pz.caja(60, arriba, 780, alto), clase="s")
            + pz.lineas_marcables(c.cita_destacar, lineas, px, 1.17, cita_arriba + aire, CITA_IZQ, marca, clave)
            + pz.img("celo", f"left:335px;top:{_n(arriba - 14)}px;transform:rotate(-3deg)"))


def _mesa(c) -> str:
    """El fondo de las hojas. El verde ya trae sus tiras de papel abajo; el de noche necesita una."""
    return pz.fondo(c.paleta, c.abre) + (pz.suelo("noche", 1540) if c.sobrio else "")


def _etiqueta(fondo: str, contenido: str, id_: str = "", extra: str = "", arriba: float = ETIQUETA_ARRIBA) -> str:
    """La etiqueta amarilla del pie de la hoja."""
    return (f'<div{f" id={chr(34)}{id_}{chr(34)}" if id_ else ""} style="{pz.caja(84, arriba, 720, 190)};'
            f'transform-origin:5% 50%{extra}">{pz.lamina(fondo)}{contenido}</div>')


# ── moldes ──────────────────────────────────────────────────────────────────────────────────

def _hoja(c) -> tuple[str, list[str]]:
    b, js = c.b, []
    tachado = next(((i, e, t) for i, e, t, _ in c.escenas if e["tipo"] == "tachado"), None)
    dicha = next(((t, r) for _, e, t, r in c.escenas if e["tipo"] == "cita"), None)
    filas, fin_filas = [], None
    if tachado:
        # Lo que niega el nombre se lee siempre: en los rótulos o, sin ellos, en `etiqueta`. En sobrio no hay
        # sello que lo repita y aguanta hasta que la etiqueta amarilla se ha ido
        fin_filas = tachado[2]["fin"] + (ARRANQUE + RETIRADA if c.sobrio else SELLO)
        if tachado[1]["pantalla"].get("rotulos"):
            filas = _filas_de_texto(c, 0, FILA_HOJA)
        else:
            entra_en = 0 if c.abre else max(c.escenas[0][3]["campos"]["etiqueta"], c.llega)
            filas = [_fila_de_campo(c, "etiqueta", entra_en, centro=FILA_HOJA, visible=c.abre)]
    siguen = _continuacion(c, FILA_HOJA)
    marcado_filas, js_filas = pz.poner_filas(filas, fin_filas)
    if siguen:
        hasta = dicha[0]["inicio"] if tachado and dicha and siguen[-1].t < dicha[0]["inicio"] else None
        mas, menos = pz.poner_filas(siguen, hasta)
        marcado_filas, js_filas = marcado_filas + mas, js_filas + menos

    if tachado or siguen:
        papel = _hoja_con_cita(c, HOJA_ARRIBA, HOJA_ALTO, 325, 435, 72, 44, bool(dicha))
    else:       # la cita sola: la hoja crece y baja al centro
        papel = _hoja_con_cita(c, 330, 800, 430, 600, 82, 44, True)
    mano = ""
    if tachado:
        papel, mano, js = _arrancar(c, papel, *tachado, bool(dicha))
    entra = "" if c.abre else ";opacity:0"
    ficha = c.figuras[c.bloque["figura"]] if c.bloque["figura"] else None
    abajo = pz.ESCRITORIO
    if ficha:
        abajo = _figura(c, f"b{b}fig", ficha, 60, 1180, 780, 1930)
    if "sol" in c.bloque["decorado"]:
        abajo = pz.img("alba" if c.sobrio else "disco", "left:140px;top:1200px;width:620px", clase="s") + abajo
    if "alambrada" in c.bloque["decorado"]:
        abajo = (pz.img("alambre_i", "left:-190px;top:1250px;width:640px", clase="s")
                 + pz.img("alambre_d", "left:450px;top:1250px;width:640px", clase="s") + abajo)
    marcado = (pz.capa(_mesa(c)) + pz.capa(abajo, f"b{b}bajo")
               + pz.capa(papel, f"b{b}hoja", f"transform-origin:450px 320px{entra}") + mano + marcado_filas)
    if not c.abre:
        js.insert(0, pz.entrada(f"b{b}hoja", c.llega - .05, -1, 780, c.sobrio, 1.12))
    if dicha:
        js.append(pz.rotulador(f"#b{b}hoja .m", dicha[1]["palabras"], dicha[0]["fin"]))
    if c.sobrio:
        return marcado, js + js_filas + _camara(c)
    js.append(f'f("#b{b}bajo", {{y:0}}, {{y:-26}}, {_n(c.hasta - c.desde)}, "none", {_n(c.desde)});')
    return marcado, js + js_filas + _camara(c, tachado[2]["fin"] + ARRANQUE if tachado else None)


def _arrancar(c, papel: str, i: int, e: dict, t: dict, con_cita: bool) -> tuple[str, str, list[str]]:
    """La etiqueta con el nombre falso: una mano la arranca y cae el sello. En sobrio, se retira despacio."""
    b, y = c.b, ETIQUETA_ARRIBA
    nombre = f"— {e['pantalla']['nombre']}"
    px = npa.ajustar(nombre, 560, 72, 34, "nombre", i + 1, "lora-cursiva")
    # Mientras tira, el nombre sigue en la zona segura; al lanzarla se borra, y el papel sale entero
    tiron = _n(min(95, 760 - 146 - npa.ancho(nombre, px, "lora-cursiva")))
    texto = (f'<div class="nom" style="left:62px;top:0;width:640px;font-size:{px}px;line-height:184px">'
             f'{escape(nombre)}</div>')
    entra = "" if c.abre else ";opacity:0"
    hueco = pz.img("hueco", f"left:110px;top:{y + 22}px;width:640px;height:160px;opacity:.75")
    tira = t["fin"] + ARRANQUE
    if c.sobrio:
        etiqueta = _etiqueta("etiqueta", texto, f"b{b}et")
        return papel + hueco + etiqueta, "", [
            f'f("#b{b}et", {{x:0, opacity:1}}, {{x:40, opacity:0}}, {RETIRADA}, "sine.inOut", {_n(tira)});']

    sello = (f'<div id="b{b}sello" class="sello" style="left:232px;top:{y + 26}px;width:480px;height:130px;opacity:0">'
             '¿DE QUIÉN?</div>')
    trozo = lambda id_, corte, dentro, origen: (
        f'<div id="b{b}{id_}" style="{pz.caja(84, y, 720, 190)};transform-origin:{origen};opacity:0"><div class="r" '
        f'style="inset:0"><div style="inset:0;clip-path:polygon({corte});background:url(assets/etiqueta.webp) '
        f'0 0/100% 100%"></div></div><div style="inset:0;clip-path:polygon({corte})">{dentro}</div></div>')
    izquierdo = trozo("ti", "0 0,13% 0,10.5% 16%,14.5% 30%,11% 45%,15% 58%,11.5% 74%,14% 100%,0 100%", "", "5% 50%")
    derecho = trozo("td", "13% 0,100% 0,100% 100%,14% 100%,11.5% 74%,15% 58%,11% 45%,14.5% 30%,10.5% 16%",
                    f'<div id="b{b}tn" style="inset:0">{texto}</div>', "95% 50%")
    mano = pz.capa(derecho + _etiqueta("etiqueta", texto, f"b{b}et")
                   + pz.img("mano", f"left:636px;top:{y - 116}px;width:760px;transform:translate(700px,640px) rotate(14deg)",
                            f"b{b}mano", "r"),
                   f"b{b}tiron", f"transform-origin:715px {y + 100}px{entra}")
    js = [] if c.abre else [f'ver("#b{b}tiron", {_n(c.llega - .05)});']
    js += [f'a("#b{b}mano", {{x:700, y:640, rotation:14}}, {{x:0, y:0, rotation:0}}, .6, "power3.out", {_n(tira - 1)});',
           f'a("#b{b}et", {{rotation:0}}, {{rotation:-1.8}}, .25, "power1.in", {_n(tira - .25)});',
           f'tl.set("#b{b}td", {{rotation:-1.8}}, 0);',
           f'ver(["#b{b}td", "#b{b}ti"], {_n(tira)});',
           f'quita("#b{b}et", {_n(tira)});',
           f'a("#b{b}tiron", {{x:0, y:0, rotation:0}}, {{x:{tiron}, y:-18, rotation:3}}, .34, "power1.inOut", {_n(tira)});',
           f'a("#b{b}tiron", {{x:{tiron}, y:-18, rotation:3}}, {{x:1250, y:380, rotation:30}}, .5, "power2.in", '
           f'{_n(tira + .34)});',
           f'a("#b{b}tn", {{opacity:1}}, {{opacity:0}}, .16, "none", {_n(tira + .34)});',
           f'quita("#b{b}tiron", {_n(tira + .84)});',
           # la hoja respira mientras la agarran y recibe el tirón
           f'a("#b{b}hoja", {{rotation:-1}}, {{rotation:-.4}}, {_n(max(.5, tira - c.llega - .4))}, "sine.inOut", '
           f'{_n(c.llega + .2)});',
           f'a("#b{b}hoja", {{rotation:-.4}}, {{rotation:2.2}}, .25, "power2.out", {_n(tira)});',
           f'a("#b{b}hoja", {{rotation:2.2}}, {{rotation:-1}}, .6, "back.out(3)", {_n(tira + .25)});',
           f'ver("#b{b}sello", {_n(t["fin"] + SELLO)});',
           f'a("#b{b}sello", {{scale:1.35, rotation:-13}}, {{scale:1, rotation:-5}}, {_n(CAE_SELLO).lstrip("0")}, "power3.in", '
           f'{_n(t["fin"] + SELLO)});']
    if con_cita:        # dicha la cita, el sello vuelve a preguntar
        fin = next(x["fin"] for _, e2, x, _ in c.escenas if e2["tipo"] == "cita")
        js += [f'a("#b{b}sello", {{scale:1, rotation:-5}}, {{scale:1.14, rotation:-7}}, .17, "power2.out", {_n(fin)});',
               f'a("#b{b}sello", {{scale:1.14, rotation:-7}}, {{scale:1, rotation:-5}}, .17, "power2.in", {_n(fin + .17)});']
    return papel + hueco + izquierdo + sello, mano, js


def _repite(rotulo: str, claves: set[str]) -> bool:
    """El rótulo, sin sus palabras funcionales, solo dice palabras de `claves`."""
    propias = [clave(w) for w in rotulo.split() if clave(w) and w.strip(".,;:!?…¿¡\"'«»“”()").lower() not in FUNCIONALES]
    return bool(propias) and all(w in claves for w in propias)


def _cifras(c, id_: str, ano: str, t: float, arriba: float, visible: bool) -> tuple[str, list[str]]:
    """El año, una cifra por papel."""
    color, tinta = ("gris", pz.NOCHE) if c.sobrio else ("crema", pz.ROJO)
    ancho, hueco = 150, 6
    if not ano.isdigit():       # «c. 1850»: un solo papel
        px, lineas = pz.lineas_max(ano, pz.ANCHO_FILA - 2 * pz.MARGEN, 1, 120, 44, "ano", c.escenas[0][0] + 1)
        return pz.papeles_por_linea(id_, lineas, px, [t], arriba, c.sobrio, visible=visible, alto=1.6)
    izq = pz.CENTRO - (len(ano) * ancho + (len(ano) - 1) * hueco) / 2
    marcado, js = "", []
    for k, cifra in enumerate(ano):
        giro = 0 if c.sobrio else (-3.5, 2, -2, 3.5)[k % 4]
        uno = f"{id_}{k}"
        marcado += (f'<div class="dig" id="{uno}" style="{pz.caja(izq + k * (ancho + hueco), arriba, ancho, 200)};'
                    f'color:{tinta};transform:rotate({giro}deg){"" if visible else ";opacity:0"}">'
                    f'{pz.lamina(f"cifra-{color}-{k % 2 + 1}")}<span>{escape(cifra)}</span></div>')
        if not visible:
            js.append(pz.entrada(uno, t + (0 if c.sobrio else k * .17), giro, ancho, c.sobrio, 1.25))
    return marcado, js


def _reparto_retrato(p: dict, r: dict, temprano: float) -> tuple[list, float, float | None, str | None]:
    """Los rótulos de un retrato, por tramos, y cuándo se oyen el nombre y el año; `ano` es `None` si no
    lleva cifras propias. El rótulo del nombre pone la etiqueta y el del año lanza las cifras; ninguno se
    repite."""
    campos = r["campos"]
    ano, t_nombre, t_ano = p.get("ano"), campos["nombre"], campos.get("ano")
    del_nombre, del_ano = {clave(w) for w in p["nombre"].split()}, {clave(ano)} if ano else set()
    tramos: list[list[tuple[str, float]]] = [[]]
    vistos = {"nombre": False}
    for rotulo, cuando in zip(p.get("rotulos") or [], r["rotulos"]):
        cuando = max(cuando, temprano)
        if ano and _repite(rotulo, del_ano):
            t_ano = cuando
            tramos.append([])
        elif _repite(rotulo, del_nombre):
            t_nombre = t_nombre if vistos["nombre"] else cuando
            vistos["nombre"] = True
        else:
            tramos[-1].append((rotulo, cuando))
            if ano and any(clave(w) == clave(ano) for w in rotulo.split()):
                ano = None      # ya se lee dentro de un rótulo
    return tramos, t_nombre, t_ano, ano


def _retrato(c) -> tuple[str, list[str]]:
    b = c.b
    i, e, t, r = c.escenas[0]
    p, campos = e["pantalla"], r["campos"]
    ficha = c.figuras[c.bloque["figura"]] if c.bloque["figura"] else None
    entero = bool(ficha) and ficha["encuadre"] == "entero"
    temprano = c.llega     # nada entra antes de que la hoja esté puesta
    sueltas, js, filas = "", [], []

    tramos, t_nombre, t_ano, ano = _reparto_retrato(p, r, temprano)
    con_rotulos = bool(p.get("rotulos"))
    for n, tramo in enumerate(tramos):
        if tramo:
            filas += _filas_de_rotulos(c, 0, tramo, FILA_RETRATO, f"s{n}")

    if c.abre:      # portada: etiqueta, nombre, año y nota, a la vez y desde el primer fotograma
        t_ano = campos.get("ano")
        # De abajo arriba: la nota acaba en la zona segura, y el año y la etiqueta, encima de lo que mida
        pie, alto = 1055, 160
        if p.get("nota") and not con_rotulos:
            pie = min(pie, 1215 - _medir_campo(c, "nota", alto)[2])
            sueltas += _fila_de_campo(c, "nota", 0, pie, visible=True, alto=alto).marcado
        if ano:
            sueltas += _cifras(c, f"b{b}d", ano, 0, pie - 205, True)[0]
        if con_rotulos:     # los rótulos ocupan luego el sitio de la etiqueta
            filas.append(_fila_de_campo(c, "etiqueta", 0, visible=True, alto=140))
        else:
            techo = min(735, pie - 208 - _medir_campo(c, "etiqueta", alto)[2]) if ano else \
                min(900, pie - 10 - _medir_campo(c, "etiqueta", alto)[2])
            sueltas += _fila_de_campo(c, "etiqueta", 0, techo, visible=True, alto=alto).marcado
    else:
        if ano:
            marcado, suyo = _cifras(c, f"b{b}d", ano, max(t_ano, temprano), 1000, False)
            filas.append(pz.Fila(f"b{b}df", max(t_ano, temprano), marcado, suyo))
        if not con_rotulos:
            t_etiqueta = max(campos["etiqueta"], temprano)
            if ano and t_etiqueta >= t_ano:     # el año se dijo antes: la etiqueta entra encima, sin quitarlo
                una = _fila_de_campo(c, "etiqueta", t_etiqueta, min(880, 995 - _medir_campo(c, "etiqueta")[2]))
                sueltas, js = una.marcado, una.js
            else:
                filas.append(_fila_de_campo(c, "etiqueta", t_etiqueta))
            if p.get("nota"):
                # el año, una cifra tras otra, necesita su tiempo antes de que la nota ocupe el sitio
                t_nota = max(campos["nota"], temprano, t_ano + 1.2 if ano and campos["nota"] > t_ano else 0)
                filas.append(_fila_de_campo(c, "nota", t_nota))

    propias = [x.t for x in filas]
    siguen = _continuacion(c, FILA_RETRATO)
    marcado_filas, js_filas = pz.poner_filas(filas + siguen)
    if sueltas and siguen:      # lo que no va en filas deja libre el sitio al texto que sigue
        js.append(f'quita("#b{b}sueltas", {_n(siguen[0].t)});')

    nombre = p["nombre"]      # sin raya: sobre el retrato se leería como la firma de la cita
    px = npa.ajustar(nombre, 600, 66, 36, "nombre", i + 1, "lora-cursiva")
    ancho = npa.ancho(nombre, px, "lora-cursiva") + 130
    arriba = 300 if ficha else 545
    giro = -.8 if c.sobrio else -2
    placa = (f'<div id="b{b}et" class="nom" style="{pz.caja(pz.CENTRO - ancho / 2, arriba, ancho, 150)};'
             f'font-size:{px}px;line-height:142px;text-align:center;transform:rotate({giro}deg)'
             f'{"" if c.abre else ";opacity:0"}">{pz.lamina("etiqueta2")}<span>'
             f'{escape(nombre)}</span></div>')
    t_nombre = max(t_nombre, temprano)
    if not c.abre:
        js.append(pz.entrada(f"b{b}et", t_nombre, giro, ancho, c.sobrio, 1.1))
    golpe = max([t_nombre, *propias]) + (.68 if ano and not c.abre and propias and max(propias) == t_ano else 0)
    escenario, js_escenario = _escenario(c, ficha, 462, 1000 if entero else 1590, golpe)
    marcado = escenario + pz.capa(placa) + (pz.capa(sueltas, f"b{b}sueltas") if sueltas else "") + marcado_filas
    return marcado, js_escenario + js + js_filas + _camara(c, golpe)


def _texto(c) -> tuple[str, list[str]]:
    b = c.b
    i, e, t, r = c.escenas[0]
    p = e["pantalla"]
    ficha = c.figuras[c.bloque["figura"]] if c.bloque["figura"] else None
    entero = bool(ficha) and ficha["encuadre"] == "entero"
    if p.get("rotulos"):
        marcado, js = pz.poner_filas(_filas_de_texto(c, 0, FILA_RETRATO) + _continuacion(c, FILA_RETRATO), c.tapa)
        escenario, js_escenario = _escenario(c, ficha, 290 if entero else 360, 1000 if entero else 1565,
                                             max(r["rotulos"][-1], c.llega + .3))
        return escenario + marcado, js_escenario + js + _camara(c, r["rotulos"][-1])

    # El texto entero en un papel grande, visible desde el principio; el rotulador sigue la voz
    interlineado = 1.2
    px, lineas = pz.parrafo(p["texto"], CITA_ANCHO, 360, 82, 44, interlineado, "texto", i + 1)
    alto = len(lineas) * px * interlineado
    ancho = max(npa.ancho(li, px) for li in lineas)
    arriba = 345 if ficha else 640 - alto / 2
    izq = pz.CENTRO - ancho / 2
    papel = (f'<div style="{pz.caja(izq - 80, arriba - 65, ancho + 160, alto + 130)}">'
             f'{pz.rasgado("hoja", alto + 130, corte=60)}</div>'
             + pz.lineas_marcables([], lineas, px, interlineado, arriba, izq, True, clave)
             + pz.img("celo", f"left:335px;top:{_n(arriba - 78)}px;transform:rotate(-3deg)"))
    abajo = arriba + alto + 65
    marcado_filas, js_filas = pz.poner_filas(_continuacion(c, FILA_RETRATO))
    escenario, js = _escenario(c, ficha, abajo + 15, 1590 if entero else 1700, r["palabras"][-1])
    marcado = (escenario + pz.capa(papel, f"b{b}hoja", f"transform-origin:450px {_n(arriba)}px"
                                                       + ("" if c.abre else ";opacity:0")) + marcado_filas)
    if not c.abre:
        js.append(pz.entrada(f"b{b}hoja", c.llega - .05, -1, 780, c.sobrio, 1.12))
    elif not c.sobrio:
        js.append(f'a("#b{b}hoja", {{rotation:-1}}, {{rotation:.4}}, 1.6, "sine.inOut", 0);')
    js.append(pz.rotulador(f"#b{b}hoja .m", r["palabras"], t["fin"]))
    return marcado, js + js_filas + _camara(c, r["palabras"][-1])


def _empieza_oscuro(rotulos: list[str], instantes: list[float], oscuro: str, cuando: float) -> int:
    """El rótulo en que empieza a decirse `oscuro`: donde sus palabras salen seguidas; si no salen, el que
    trae la primera; y si tampoco, el que suena en `cuando`. Nunca el primero: la mitad clara va antes."""
    dichas = [(clave(w), k) for k, x in enumerate(rotulos) for w in x.split() if clave(w)]
    buscadas = [clave(w) for w in oscuro.split() if clave(w)]
    for largo in (len(buscadas), 1):
        for n in range(len(dichas)):
            if dichas[n][1] and [w for w, _ in dichas[n:n + largo]] == buscadas[:largo]:
                return dichas[n][1]
    return next((k for k, x in enumerate(instantes) if k and x >= cuando), len(rotulos) - 1)


def _mitad(c, id_: str, textos: list[tuple[str, float]], fin: float, centro: float, sobrio: bool,
           campo: str) -> tuple[str, list[str]]:
    """Los papeles de una mitad del contraste: dos a la vez como mucho, en y 980–1200."""
    i = c.escenas[0][0]
    paginas: list[tuple[float, list]] = []
    for k, (texto, t) in enumerate(textos):
        hasta = textos[k + 1][1] if k + 1 < len(textos) else fin
        try:        # en una línea si se lee bien; si no, un papel por línea
            una = npa.ancho(texto, 35) <= PAPEL_TEXTO
            px, lineas = pz.lineas_max(texto, PAPEL_TEXTO, 1 if una else 2, 54, 34, campo, i + 1)
            piezas = [(px, [li], u) for li, u in zip(lineas, repartir_pronto(lineas, t, hasta))]
        except pz.NoCabe:       # largo: un solo papel con varias líneas
            px, lineas = npa.parrafo(texto, PAPEL_TEXTO, 190, 40, 29, 1.2, campo, i + 1)
            piezas = [(px, lineas, t)]
        if paginas and len(paginas[-1][1]) + len(piezas) <= 2 and max(
                len(x[1]) for x in paginas[-1][1] + piezas) == 1:
            paginas[-1][1].extend(piezas)
        else:
            paginas.append((t, piezas))
    filas, n = [], 0
    for pagina, (t, piezas) in enumerate(paginas):
        marcado, js = "", []
        for k, (px, lineas, cuando) in enumerate(piezas):
            varias = len(lineas) > 1
            alto = 220 if varias else 106
            arriba = 980 + 114 * k if len(piezas) > 1 or varias else 1037
            giro = (-1.5, 1.2)[k % 2] * (.5 if sobrio else 1)
            marcado += pz.papel(f"{id_}{n}", lineas, centro - PAPEL_ANCHO / 2, arriba, PAPEL_ANCHO, alto, px,
                                f"{'gris' if sobrio else 'crema'}-{n % 2 + 1}", giro=giro,
                                interlineado=1.2 if varias else 0)
            js.append(pz.entrada(f"{id_}{n}", cuando, giro, PAPEL_ANCHO, sobrio, 1.2))
            n += 1
        filas.append(pz.Fila(f"{id_}p{pagina}", t, marcado, js))
    return pz.poner_filas(filas)


def repartir_pronto(lineas: list[str], desde: float, hasta: float) -> list[float]:
    """Como `repartir`, sin que la segunda línea de un mismo rótulo espere más de medio segundo."""
    return [min(t, desde + .5 * k) for k, t in enumerate(pz.repartir(lineas, desde, hasta))]


def _reparto_contraste(p: dict, r: dict, llega: float) -> tuple[list, list, float]:
    """Lo que dice cada mitad de un contraste, con su instante, y cuándo entra la hoja oscura."""
    campos = r["campos"]
    if p.get("rotulos"):
        todos = [(x, max(u, llega)) for x, u in zip(p["rotulos"], r["rotulos"])]
        corte = _empieza_oscuro(p["rotulos"], r["rotulos"], p["oscuro"], campos["oscuro"]) if len(todos) > 1 else 1
        claros, oscuros = todos[:corte], todos[corte:]
    else:
        claros, oscuros = [(p["claro"], max(campos["claro"], llega))], [(p["oscuro"], campos["oscuro"])]
    # Con un solo rótulo no hay con qué partir: la mitad oscura dice su campo
    oscuros = oscuros or [(p["oscuro"], campos["oscuro"])]
    entra = max(oscuros[0][1] - .7, llega)
    return claros, [(x, max(u, entra + .72)) for x, u in oscuros], entra


def _contraste(c) -> tuple[str, list[str]]:
    b = c.b
    i, e, t, r = c.escenas[0]
    p = e["pantalla"]
    claros, oscuros, entra = _reparto_contraste(p, r, c.llega)
    campo_c, campo_o = ("rotulos", "rotulos") if p.get("rotulos") else ("claro", "oscuro")
    fin_oscuro = max(t["fin"], oscuros[-1][1] + .3)
    papeles_c, js_c = _mitad(c, f"b{b}c", claros, oscuros[0][1], CLARO, c.sobrio, campo_c)
    papeles_o, js_o = _mitad(c, f"b{b}n", oscuros, fin_oscuro, OSCURO, True, campo_o)

    ficha_c, ficha_o = (c.figuras[e[x]] if e.get(x) else None for x in ("figura_claro", "figura_oscuro"))
    disco = pz.img("alba" if c.sobrio else "disco", "left:-40px;top:330px;width:570px", clase="s")
    if ficha_c and ficha_c["encuadre"] == "entero":
        izquierda = pz.capa(pz.suelo(c.paleta, 890)) + pz.capa(disco + _figura(c, "", ficha_c, -40, 410, 570, 965), f"b{b}izq")
    elif ficha_c:
        izquierda = (pz.capa(disco + _figura(c, "", ficha_c, -75, 440, 640, 1310), f"b{b}izq")
                     + pz.capa(pz.suelo(c.paleta, 1200)))
    else:       # sin figura, los libros sobre la mesa
        izquierda = pz.capa(pz.suelo(c.paleta, 850)) + pz.capa(
            disco + pz.img("libros", f"left:45px;top:640px;width:400px;{pz.LIBROS}", clase="r"), f"b{b}izq")
    mitad = "left:450px;top:-100px;width:900px;height:2160px"
    mascara = "url(assets/noche_v.webp) 26px 0/900px 2160px no-repeat"
    decorado = e.get("decorado") or []
    dentro = pz.img("alba", f"left:95px;top:560px;width:400px;opacity:{.28 if 'sol' in decorado else .12}")
    if "alambrada" in decorado:
        dentro += pz.img("alambre_d", "left:30px;top:640px;width:680px")
    dentro += pz.img("suelo2", "left:-60px;top:1160px;width:1160px;height:2160px")
    if ficha_o:
        entero = ficha_o["encuadre"] == "entero"
        dentro += _figura(c, "", ficha_o, 45, 500 if entero else 560, 520, 1075 if entero else 1400)
    dentro += pz.img("suelo3", "left:-60px;top:1290px;width:1160px;height:2160px")
    derecha = (pz.img("noche_v", f"{mitad};filter:drop-shadow(-12px 0 10px rgba(10,10,14,.55))")
               + f'<div style="{mitad};overflow:hidden;-webkit-mask:{mascara};mask:{mascara}">{dentro}</div>')

    marcado_sigue, js_sigue = pz.poner_filas(_continuacion(c, FILA_RETRATO))
    marcado = (pz.capa(pz.fondo(c.paleta, c.abre)) + izquierda + pz.capa(papeles_c, f"b{b}cl", "transform-origin:290px 1090px")
               + pz.capa(derecha + pz.capa(papeles_o, f"b{b}os"), f"b{b}o") + marcado_sigue)
    # Hasta que entra la oscura, la mitad clara está sola, centrada y con los papeles más grandes
    lento, grande = f'.8, "sine.inOut", {_n(entra)}', 1 if c.sobrio else 1.3
    js = [f'tl.set("#b{b}izq", {{x:205}}, 0);', f'tl.set("#b{b}cl", {{x:160, scale:{grande}}}, 0);', *js_c,
          f'f("#b{b}izq", {{x:205}}, {{x:0}}, {lento});',
          f'f("#b{b}cl", {{x:160, scale:{grande}}}, {{x:0, scale:1}}, {lento});']
    if js_sigue:
        js += [f'quita(["#b{b}cl", "#b{b}os"], {_n(c.escenas[1][2]["inicio"])});', *js_sigue]
    js += _camara(c)
    js += ["// mitad oscura", f'tl.set("#b{b}o", {{x:760}}, 0);',
           f'f("#b{b}o", {{x:760}}, {{x:0}}, {lento});', *js_o]
    return marcado, js


def _cierre(c) -> tuple[str, list[str]]:
    b = c.b
    i, e, t, _ = c.escenas[0]
    fin, y = t["fin"], 700
    linea = ('<div class="nom" style="left:62px;top:0;width:640px;font-size:72px;line-height:184px">—</div>'
             f'<div id="b{b}linea" style="left:150px;top:122px;width:440px;height:6px;border-radius:3px;'
             'background:#2b241a;transform-origin:0 50%"></div>')
    invisible = "" if c.abre else ";opacity:0"
    hueco = pz.img("hueco", f"left:110px;top:{y + 18}px;width:640px;height:150px;opacity:.75") if c.hay_tachado else ""
    papel = (_hoja_con_cita(c, 246, 640, 318, 372, 72, 38, False) + hueco
             + _etiqueta("etiqueta5", linea, f"b{b}blanca", invisible, y))
    alto = 1.6
    px, lineas = pz.parrafo(e["pantalla"]["texto"], pz.ANCHO_FILA - 2 * pz.MARGEN, 232, 62, 34, alto, "texto", i + 1)
    arriba = 1032 - len(lineas) * px * alto / 2
    pregunta, js_pregunta = pz.papeles_por_linea(f"b{b}q", lineas, px, pz.repartir(lineas, max(t["inicio"], c.llega), fin),
                                                 arriba, c.sobrio, "crema" if c.sobrio else "amarillo", c.abre, alto)
    firma = "Sabiduría de Bolsillo"
    ancho = npa.ancho(firma, 31, "poppins") + 21 * 31 * .03 + 90
    tira = (f'<div class="pal" id="b{b}firma" style="{pz.caja(pz.CENTRO - ancho / 2, 1156, ancho, 66)};'
            f'font:500 31px/62px Poppins;letter-spacing:.03em;color:#2b241a{invisible}">'
            f'{pz.rasgado("papel-crema-2", 66)}<span>{firma}</span></div>')
    marcado = (pz.capa(_mesa(c)) + pz.capa(pz.ESCRITORIO)
               + pz.capa(papel, f"b{b}hoja", f"transform-origin:450px 320px{invisible}") + pz.capa(pregunta + tira))
    js = list(js_pregunta)
    if not c.abre:
        js += [pz.entrada(f"b{b}hoja", c.llega - .12, -.6, 780, c.sobrio, 1.12),
               pz.entrada(f"b{b}blanca", fin - .3, -1.2, 720, c.sobrio, 1.12),
               f'tl.set("#b{b}linea", {{scaleX:0}}, 0);',
               f'{"f" if c.sobrio else "a"}("#b{b}linea", {{scaleX:0}}, {{scaleX:1}}, .6, "sine.inOut", {_n(fin)});',
               f'fun("#b{b}firma", {_n(fin + .15)});']
    js.append(f'f("#cam{b}", {{scale:1.04}}, {{scale:1}}, {_n(c.hasta - c.desde)}, "none", {_n(c.desde)});')
    return marcado, js


MOLDES = {"hoja": _hoja, "retrato": _retrato, "texto": _texto, "contraste": _contraste, "cierre": _cierre}


# ── página ──────────────────────────────────────────────────────────────────────────────────

def _subidas(bs: list[dict], tiempos: list[dict]) -> list[tuple[float, float]]:
    """Desde y hasta cuándo sube la hoja de cada bloque: en cuanto acaba la frase anterior, y ya puesta
    cuando empieza la suya, para que su primer texto no entre con la hoja en marcha."""
    salida = [(0.0, 0.0)]
    for b in bs[1:]:
        i, dura = b["escenas"][0], SUBE_SOBRIO if b["tono"] == "sobrio" else SUBE
        llega = min(tiempos[i]["inicio"], tiempos[i - 1]["fin"] + .05 + dura)
        salida.append((round(llega - dura, 3), round(llega, 3)))
    return salida


def html(guion: dict, tiempos: list[dict], total: float, ritmos: list[dict], figuras: dict) -> str:
    """La página completa del reel. Pura: misma entrada, mismo HTML. `ritmos` lleva lo que da
    `narrado_ritmos.de_escena` por escena, y `figuras`, la ficha de cada id del manifiesto."""
    escenas = guion["escenas"]
    if not len(escenas) == len(tiempos) == len(ritmos):
        raise ValueError(f"{len(escenas)} escenas, {len(tiempos)} tiempos y {len(ritmos)} ritmos: deben coincidir")
    for i, e in enumerate(escenas, 1):
        for campo in ("figura", "figura_claro", "figura_oscuro"):
            if e.get(campo) and e[campo] not in figuras:
                raise ValueError(f"escena {i} ({e['tipo']}): la figura {e[campo]!r} de {campo} no está en el manifiesto")
    bs = bloques(escenas)
    subidas, paletas = _subidas(bs, tiempos), _paletas(bs)
    n_cita = next((i for i, e in enumerate(escenas) if e["tipo"] == "cita"), None)
    cita = escenas[n_cita]["pantalla"] if n_cita is not None else {"texto": ""}
    secciones, animaciones = [], []
    for b, bloque in enumerate(bs):
        desde, llega = subidas[b]
        hasta = subidas[b + 1][1] if b + 1 < len(bs) else total
        # A mitad de su subida, la hoja siguiente ya tapa del todo los rótulos de abajo: ahí se retiran
        tapa = sum(subidas[b + 1]) / 2 if b + 1 < len(bs) else None
        c = SimpleNamespace(
            b=b, bloque=bloque, escenas=[(i, escenas[i], tiempos[i], ritmos[i]) for i in bloque["escenas"]],
            sobrio=bloque["tono"] == "sobrio", paleta=paletas[b], abre=b == 0, desde=desde, llega=llega, hasta=hasta, tapa=tapa,
            figuras=figuras, cita=cita["texto"], cita_destacar=cita.get("destacar") or [], cita_escena=(n_cita or 0) + 1,
            hay_tachado=any(e["tipo"] == "tachado" for e in escenas))
        marcado, js = MOLDES[bloque["molde"]](c)
        if b:
            js.insert(0, f'tl.set("#b{b}", {{y:{pz.SUBIDA}}}, 0);')
            mueve, curva = ("f", "sine.inOut") if c.sobrio else ("a", "power3.inOut")
            js.insert(1, f'{mueve}("#b{b}", {{y:{pz.SUBIDA}}}, {{y:0}}, {_n(llega - desde)}, "{curva}", {_n(desde)});')
        # La pista 1 es la de la voz; los bloques se solapan al subir y cada uno lleva la suya
        secciones.append(
            f'<section id="s{b}" class="clip" data-start="{_n(desde)}" data-duration="{_n(hasta - desde)}" '
            f'data-track-index="{b + 1 if b else 0}">\n<div id="b{b}" class="capa"><div id="cam{b}" class="capa cam">'
            f'{marcado}</div><div class="vi"></div><img class="gr" src="assets/grano.webp"/></div>\n</section>')
        animaciones.append("\n".join([f"// bloque {b + 1} · {bloque['molde']} · {bloque['tono']}", *js]))
    return f"""<!doctype html>
<html lang="es" data-resolution="portrait">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=1080, height=1920" />
<script src="assets/gsap.min.js"></script>
<style>{pz.CSS}</style>
</head>
<body>
<div id="root" data-composition-id="main" data-start="0" data-duration="{_n(total)}" data-width="1080" data-height="1920">
{chr(10).join(secciones)}
<audio id="voz" src="assets/voz.wav" data-start="0" data-duration="{_n(total)}" data-track-index="1"></audio>
</div>
<script>{pz.JS}
{chr(10).join(animaciones)}

window.__timelines["main"] = tl;
tl.seek(0);
</script>
</body>
</html>
"""


def escribir(destino: Path, guion: dict, tiempos: list[dict], total: float, ritmos: list[dict], voz: Path,
             carpeta_figuras: Path) -> Path:
    """Escribe el proyecto en `destino` (sobrescribe si existe) con solo los archivos que cita la página."""
    destino = Path(destino)
    pagina = html(guion, tiempos, total, ritmos, nf.cargar(carpeta_figuras))
    for citado in sorted(set(re.findall(r'(?:src="|url\("?)assets/([\w./-]+)', pagina))):
        ruta = destino / "assets" / citado
        ruta.parent.mkdir(parents=True, exist_ok=True)
        origen = (Path(voz) if citado == "voz.wav" else PLANTILLA / citado if citado == "gsap.min.js"
                  else FUENTES / citado if citado.endswith(".ttf")
                  else Path(carpeta_figuras) / ruta.name if citado.startswith("figuras/") else IMAGENES / citado)
        shutil.copyfile(origen, ruta)
    (destino / "index.html").write_text(pagina, encoding="utf-8")
    (destino / "hyperframes.json").write_text(json.dumps({
        "$schema": "https://hyperframes.heygen.com/schema/hyperframes.json",
        "paths": {"blocks": "compositions", "components": "compositions/components", "assets": "assets"},
    }, indent=2) + "\n", encoding="utf-8")
    (destino / "meta.json").write_text(json.dumps(
        {"id": guion["pieza"], "name": guion["pieza"]}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return destino
