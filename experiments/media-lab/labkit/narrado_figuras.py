"""
Figuras de los reels collage: recortes con fondo transparente y su manifiesto `figuras.json`.

Las imágenes se generan aparte, sobre fondo verde liso. `anadir` las recorta y las anota sin aprobar;
`aprobada_por` lo rellena a mano el usuario, nunca el código. `problemas` es la puerta del constructor:
sin red y sin generar nada, dice qué le falta a cada figura que pide el guion.
"""
from __future__ import annotations

import hashlib
import json
import os
from datetime import date
from pathlib import Path

from PIL import Image, ImageChops, ImageFilter

TIPOS_FIGURA = ("retrato", "silueta", "objeto")
ENCUADRES = ("medio", "entero")
CAMPOS_FIGURA = ("figura", "figura_claro", "figura_oscuro")
MANIFIESTO = "figuras.json"
ANOS_RETRATO = 100   # retrato solo de quien murió hace MÁS de estos años
ALTO = 1600


def cargar(carpeta: Path) -> dict:
    ruta = Path(carpeta) / MANIFIESTO
    if not ruta.exists():
        return {}
    try:
        datos = json.loads(ruta.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise ValueError(f"{ruta}: JSON ilegible ({e})") from e
    if not isinstance(datos, dict):
        raise ValueError(f"{ruta}: el manifiesto debe ser un objeto JSON")
    return datos


def usadas(guion: dict) -> list[str]:
    """Los ids de figura que pide el guion, en orden y sin repetir."""
    ids = [e.get(c) for e in guion.get("escenas") or [] if isinstance(e, dict) for c in CAMPOS_FIGURA]
    return list(dict.fromkeys(i for i in ids if isinstance(i, str) and i))


def _retrato_admisible(e: dict) -> bool:
    try:
        return int(str(e.get("fecha"))[:4]) - int(e.get("murio")) > ANOS_RETRATO
    except (TypeError, ValueError):
        return False


def problemas(guion: dict, carpeta: Path) -> list[str]:
    ids = usadas(guion)
    if not ids:
        return []
    carpeta = Path(carpeta)
    manifiesto = cargar(carpeta)
    salida = []
    for i in ids:
        e = manifiesto.get(i)
        if not isinstance(e, dict):
            salida.append(f"figura {i}: no está en {MANIFIESTO}")
            continue
        if not str(e.get("aprobada_por") or "").strip():
            salida.append(f"figura {i}: sin aprobar (aprobada_por vacío)")
        archivo = carpeta / str(e.get("archivo") or "")
        if not archivo.is_file():
            salida.append(f"figura {i}: falta el archivo {e.get('archivo')!r}")
        elif hashlib.sha256(archivo.read_bytes()).hexdigest() != e.get("sha256"):
            salida.append(f"figura {i}: el sha256 del archivo no coincide con el aprobado")
        if e.get("tipo") not in TIPOS_FIGURA:
            salida.append(f"figura {i}: tipo {e.get('tipo')!r} desconocido (uno de {', '.join(TIPOS_FIGURA)})")
        if e.get("tipo") == "retrato" and not _retrato_admisible(e):
            salida.append(f"figura {i}: retrato de quien no consta que muriera hace más de {ANOS_RETRATO} años")
    return salida


def _clave_verde(im: Image.Image) -> Image.Image:
    """El fondo verde pasa a transparente y se quita el reflejo verde que dejó en la figura."""
    r, g, b = im.split()
    rb = ImageChops.lighter(r, b)
    exceso = ImageChops.subtract(g, rb)
    esquina = sorted(exceso.crop((0, 0, 40, 40)).tobytes())
    ref = esquina[len(esquina) // 2]
    if ref < 40:
        raise ValueError("la imagen no tiene fondo verde liso (se mira la esquina superior izquierda)")
    alfa = exceso.point([round(255 * min(1.0, max(0.0, (ref * .62 - v) / (ref * .4)))) for v in range(256)])

    # Tinte turquesa en zonas claras (cuello, puños): ahí no basta con bajar el verde, porque queda el azul.
    # Claro (g > 110), sin apenas rojo frente a verde y azul, y con g >= b como el fondo. Lo oscuro no entra.
    turquesa = ImageChops.darker(
        ImageChops.darker(ImageChops.subtract(g, r).point(lambda v: 255 * (v > 30)),
                          ImageChops.subtract(b, r).point(lambda v: 255 * (v > 20))),
        ImageChops.darker(g.point(lambda v: 255 * (v > 110)),
                          ImageChops.subtract(b, g).point(lambda v: 255 * (v == 0))))
    g = ImageChops.darker(g, ImageChops.add(rb, Image.new("L", im.size, 4)))
    neutro = ImageChops.add(r, Image.new("L", im.size, 4))
    g = Image.composite(ImageChops.darker(g, neutro), g, turquesa)
    b = Image.composite(ImageChops.darker(b, neutro), b, turquesa)

    salida = Image.merge("RGB", (r, g, b)).convert("RGBA")
    salida.putalpha(alfa.filter(ImageFilter.MinFilter(3)))
    return salida


def _pieza_mayor(alfa: Image.Image) -> Image.Image:
    """El alfa sin las motas sueltas: solo la pieza conexa más grande, buscada a 1/4 de tamaño."""
    chica = alfa.point(lambda v: 255 * (v > 128)).reduce(4).point(lambda v: 255 * (v >= 64))
    ancho, alto = chica.size
    px = chica.tobytes()
    visto = bytearray(len(px))
    mayor: list[int] = []
    for inicio, v in enumerate(px):
        if not v or visto[inicio]:
            continue
        visto[inicio] = 1
        pieza = [inicio]
        for p in pieza:  # la lista crece mientras se recorre
            x = p % ancho
            for q in (p - ancho, p + ancho, p - 1 if x else -1, p + 1 if x < ancho - 1 else -1):
                if 0 <= q < len(px) and px[q] and not visto[q]:
                    visto[q] = 1
                    pieza.append(q)
        if len(pieza) > len(mayor):
            mayor = pieza
    mascara = bytearray(len(px))
    for p in mayor:
        mascara[p] = 255
    # Se dilata un píxel (4 a tamaño real) para no morder los bordes suaves.
    mascara = Image.frombytes("L", chica.size, bytes(mascara)).filter(ImageFilter.MaxFilter(3))
    mascara = mascara.resize((ancho * 4, alto * 4), Image.NEAREST).crop((0, 0, *alfa.size))
    return ImageChops.darker(alfa, mascara)


def recortar(imagen: Path) -> Image.Image:
    """La figura de una imagen sobre fondo verde: RGBA, recortada al contenido y de 1600 px de alto como mucho."""
    with Image.open(imagen) as original:
        figura = _clave_verde(original.convert("RGB"))
    figura.putalpha(_pieza_mayor(figura.getchannel("A")))
    caja = figura.getchannel("A").getbbox()
    if caja is None:
        raise ValueError(f"{imagen}: tras quitar el fondo verde no queda nada")
    figura = figura.crop(caja)
    if figura.height > ALTO:
        figura = figura.resize((round(figura.width * ALTO / figura.height), ALTO), Image.LANCZOS)
    return figura


def anadir(carpeta: Path, id: str, imagen: Path, datos: dict) -> dict:
    """Recorta `imagen`, la guarda como `<id>.webp` y la anota SIN aprobar. No pisa un id que ya exista."""
    carpeta = Path(carpeta)
    if not id or not all(c.isascii() and (c.isalnum() or c in "-_") for c in id):
        raise ValueError(f"id de figura no válido: {id!r} (letras, dígitos, guion y guion bajo)")
    manifiesto = cargar(carpeta)
    archivo = carpeta / f"{id}.webp"
    if id in manifiesto or archivo.exists():
        raise ValueError(f"la figura {id!r} ya existe")
    if datos.get("tipo") not in TIPOS_FIGURA or datos.get("encuadre") not in ENCUADRES:
        raise ValueError(f"tipo debe ser uno de {', '.join(TIPOS_FIGURA)} y encuadre uno de {', '.join(ENCUADRES)}")
    figura = recortar(imagen)
    carpeta.mkdir(parents=True, exist_ok=True)
    temporal = carpeta / f"{MANIFIESTO}.tmp"
    try:  # si algo falla, ni imagen huérfana (el id parecería ocupado) ni manifiesto a medias
        figura.save(archivo, "WEBP", quality=90, method=6)
        entrada = {"archivo": archivo.name, "muestra": datos.get("muestra", ""), "tipo": datos["tipo"],
                   "encuadre": datos["encuadre"], "persona": datos.get("persona", ""), "murio": datos.get("murio"),
                   "origen": datos.get("origen", ""), "prompt": datos.get("prompt", ""),
                   "sha256": hashlib.sha256(archivo.read_bytes()).hexdigest(), "aprobada_por": "",
                   "fecha": date.today().isoformat()}
        manifiesto[id] = entrada
        temporal.write_text(json.dumps(manifiesto, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(temporal, carpeta / MANIFIESTO)
    except BaseException:
        archivo.unlink(missing_ok=True)
        temporal.unlink(missing_ok=True)
        raise
    return entrada
