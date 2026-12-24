"""
Piezas de papel del diseño collage: estilos, funciones de animación de la página, papeles con texto,
filas que se sustituyen y fondos. `narrado_collage` las coloca en cada molde.

Todo texto se mide con `narrado_papel` y se pinta con la misma fuente, peso y tamaño, línea a línea, para
que el navegador no lo vuelva a partir. Capas, sombras y curvas salen de `referencia.html`, el reel hecho
a mano. Lo que nace invisible lleva `opacity:0` en su marcado: así el primer fotograma no depende de GSAP.
"""
from __future__ import annotations

from html import escape

from . import narrado_papel as npa
from .narrado_proyecto import NoCabe, _n

CENTRO = 450                    # centro de la zona segura (x 120–780) y origen de la cámara
ANCHO_FILA = 610                # con la cámara al máximo (1,05) sigue dentro de la zona segura
MARGEN, HUECO = 36, 14          # los que mide `narrado_papel.filas`
PX_ROTULO, PX_ROTULO_MIN = 78, 40
ALTO_PAPEL = 1.72               # alto de un papel de una línea, en veces su letra
GIROS = (-2.5, 2, -1.5, 2.5, -2, 1.5)

TINTA, ROJO, CLARA, NOCHE = "#231d14", "#a8341f", "#fff6e6", "#2f3745"
SUBIDA = 2060                   # desde dónde sube la hoja de un bloque
COLORES = {"crema": "#f4ecda", "amarillo": "#deac3a", "rojo": "#c43e2a", "gris": "#e8e5dc"}

CSS = """
@font-face{font-family:"Lora";src:url("assets/Lora-Variable.ttf");font-weight:400 700}
@font-face{font-family:"Lora";font-style:italic;src:url("assets/Lora-Italic-Variable.ttf");font-weight:400 700}
@font-face{font-family:"Poppins";src:url("assets/Poppins-Medium.ttf");font-weight:500}
*{margin:0;padding:0;box-sizing:border-box}
html,body{width:1080px;height:1920px;overflow:hidden;background:#123c40}
#root,.clip,.capa{position:absolute;left:0;top:0;width:1080px;height:1920px}
#root{overflow:hidden}
.cam{transform-origin:450px 768px}
.capa img,.capa div{position:absolute}
.capa div,.capa span{white-space:nowrap}
.capa b{position:absolute;inset:0;border:0 solid transparent}
.pal span,.dig span,.nom span{position:absolute;inset:0;display:block}
.s{filter:drop-shadow(5px 9px 5px rgba(8,16,18,.45))}
.r{filter:drop-shadow(5px 0 0 #faf4e6) drop-shadow(-5px 0 0 #faf4e6) drop-shadow(0 5px 0 #faf4e6) drop-shadow(0 -5px 0 #faf4e6) drop-shadow(8px 14px 6px rgba(8,16,18,.5))}
.pal{font-family:"Lora";font-weight:700;text-align:center}
.dig{font:700 150px/190px "Lora";text-align:center;font-variant-numeric:lining-nums}
.lin{font-family:"Lora";font-weight:600;color:#2b241a}
.lin i{color:#a8341f}
.nom{font-family:"Lora";font-style:italic;font-weight:600;color:#2b241a}
.m{background:linear-gradient(rgba(232,184,60,.85),rgba(226,174,48,.85)) 0 62%/0% 74% no-repeat;border-radius:4px;padding:0 5px;margin:0 -5px}
.sello{border:9px solid #b3321f;border-radius:10px;color:#b3321f;font:500 66px/112px "Poppins";text-align:center;letter-spacing:.04em}
.gr,.vi{position:absolute;left:0;top:-40px;width:1080px;height:1960px;-webkit-mask:linear-gradient(transparent,#000 70px);mask:linear-gradient(transparent,#000 70px)}
.gr{mix-blend-mode:overlay;opacity:.38}
.vi{background:radial-gradient(ellipse at 45% 38%,transparent 45%,rgba(4,16,20,.55) 100%)}
"""

# `a` mueve a 12 poses por segundo, como un stop-motion; `f`, seguido: la cámara y todo lo sobrio.
JS = """
window.__timelines = window.__timelines || {};
const tl = gsap.timeline({paused: true});
const st = (e, d) => {const f = gsap.parseEase(e), n = Math.max(1, Math.round(d * 12)); return p => p >= 1 ? 1 : f(Math.floor(p * n + 1e-6) / n)};
const a = (s, de, hasta, d, e, t) => tl.fromTo(s, de, {...hasta, duration: d, ease: st(e, d), immediateRender: false}, t);
const f = (s, de, hasta, d, e, t) => tl.fromTo(s, de, {...hasta, duration: d, ease: e, immediateRender: false}, t);
const ver = (s, t) => tl.set(s, {opacity: 1}, t);
const quita = (s, t) => tl.set(s, {opacity: 0}, t);
const pon = (s, t, r, e) => {ver(s, t); a(s, {scale: e, rotation: r * 2.6}, {scale: 1, rotation: r}, .17, "power2.out", t)};
const fun = (s, t, d = .25) => f(s, {opacity: 0, y: 14}, {opacity: 1, y: 0}, d, "power1.out", t);
const marca = (s, ts) => document.querySelectorAll(s).forEach((m, k) => f(m, {backgroundSize: "0% 74%"}, {backgroundSize: "100% 74%"}, ts[k][1], "none", ts[k][0]));
"""


def caja(izq: float, alto: float, ancho: float, largo: float) -> str:
    """`left, top, width, height` en CSS."""
    return f"left:{_n(izq)}px;top:{_n(alto)}px;width:{_n(ancho)}px;height:{_n(largo)}px"


def img(nombre: str, estilo: str, id_: str = "", clase: str = "") -> str:
    return (f'<img{f" id={chr(34)}{id_}{chr(34)}" if id_ else ""}{f" class={chr(34)}{clase}{chr(34)}" if clase else ""} '
            f'src="assets/{nombre}.webp" style="{estilo}"/>')


def capa(contenido: str, id_: str = "", estilo: str = "") -> str:
    return (f'<div class="capa"{f" id={chr(34)}{id_}{chr(34)}" if id_ else ""}'
            f'{f" style={chr(34)}{estilo}{chr(34)}" if estilo else ""}>{contenido}</div>')


# ── papeles con texto ───────────────────────────────────────────────────────────────────────

def rasgado(archivo: str, alto: float, color: str = "crema", corte: int = 40) -> str:
    """El papel de detrás de un texto, con su sombra. Va aparte: dentro de un elemento girado con filtro,
    el Chrome que renderiza llega a no pintar el texto. En los papeles bajos el borde rasgado se estrecha, y
    el color liso de debajo tapa las rayas que deja el giro entre los trozos de `border-image`."""
    borde = min(corte, alto * .27)
    liso = f"calc(100% - {_n(borde * 1.3)}px)"
    return (f'<b class="s" style="background:linear-gradient({COLORES[color]},{COLORES[color]}) 50%/{liso} {liso} '
            f'no-repeat;border-image:url(assets/{archivo}.webp) {corte} fill / {_n(borde)}px stretch"></b>')


def lamina(archivo: str) -> str:
    """Como `rasgado`, con una imagen que se estira entera."""
    return f'<b class="s" style="background:url(assets/{archivo}.webp) 0 0/100% 100%"></b>'


def parrafo(texto: str, ancho: int, alto: int, px_max: int, px_min: int, interlineado: float, campo: str,
            escena: int) -> tuple[int, list[str]]:
    """`narrado_papel.parrafo`; si la última línea es una sola palabra, baja hasta un 15 % la letra para
    recogerla en una línea menos."""
    px, lineas = npa.parrafo(texto, ancho, alto, px_max, px_min, interlineado, campo, escena)
    if len(lineas) > 1 and " " not in lineas[-1]:
        for menor in range(px - 1, max(px_min, round(px * .85)) - 1, -1):
            otras = npa.parrafo(texto, ancho, alto, menor, menor, interlineado, campo, escena)[1]
            if len(otras) < len(lineas):
                return menor, otras
    return px, lineas


def papel(id_: str, lineas: list[str], izq: float, arriba: float, ancho: float, alto: float, px: int, color: str,
          visible: bool = False, giro: float = 0, interlineado: float = 0) -> str:
    """Un papel rasgado con una o varias líneas ya medidas. Sin `interlineado`, la línea ocupa el alto."""
    tinta = CLARA if color.startswith("rojo") else NOCHE if color.startswith("gris") else TINTA
    alto_linea = px * interlineado if interlineado else alto - 4
    aire = (alto - alto_linea * len(lineas)) / 2 if interlineado else 0
    texto = "<br/>".join(escape(li) for li in lineas)
    estilo = (f"{caja(izq, arriba, ancho, alto)};font-size:{px}px;"
              f"line-height:{_n(alto_linea)}px;color:{tinta};transform:rotate({_n(giro)}deg)")
    return (f'<div class="pal" id="{id_}" style="{estilo}{"" if visible else ";opacity:0"}">'
            f'{rasgado(f"papel-{color}", alto, color[:-2])}<span style="top:{_n(aire)}px">{texto}</span></div>')


def lineas_max(texto: str, ancho: int, maximo: int, px_max: int, px_min: int, campo: str,
               escena: int) -> tuple[int, list[str]]:
    """El mayor tamaño con el que el texto cabe en `maximo` líneas de `ancho` px, y esas líneas."""
    for px in range(px_max, px_min, -1):
        try:
            return npa.parrafo(texto, ancho, maximo * px, px, px, 1, campo, escena)
        except NoCabe:
            continue
    return npa.parrafo(texto, ancho, maximo * px_min, px_min, px_min, 1, campo, escena)


def repartir(lineas: list[str], desde: float, hasta: float) -> list[float]:
    """El instante de cada línea, proporcional a las letras que van delante."""
    total = sum(map(len, lineas))
    return [round(desde + (hasta - desde) * sum(map(len, lineas[:k])) / total, 3) for k in range(len(lineas))]


def entrada(id_: str, t: float, giro: float, ancho: float, sobrio: bool, golpe: float = 1.35) -> str:
    """La entrada de un papel: puesto de golpe, o fundido si es sobrio. Lo ancho crece menos, para no salirse."""
    if sobrio:
        return f'fun("#{id_}", {_n(t)});'
    return f'pon("#{id_}", {_n(t)}, {_n(giro)}, {_n(max(1.06, min(golpe, 660 / ancho)))});'


class Fila:
    """Papeles que se ven a la vez en el mismo sitio, hasta que entra la fila siguiente."""

    def __init__(self, id_: str, t: float, marcado: str, js: list[str]):
        self.id, self.t, self.marcado, self.js = id_, t, marcado, js


def poner_filas(filas: list[Fila], fin: float | None = None) -> tuple[str, list[str]]:
    """Marcado y animación de las filas, por orden de entrada: cada una se quita al llegar la siguiente."""
    filas = sorted(filas, key=lambda x: x.t)
    js = []
    for k, una in enumerate(filas):
        js += una.js
        fuera = filas[k + 1].t if k + 1 < len(filas) else fin
        if fuera is not None:
            js.append(f'quita("#{una.id}", {_n(fuera)});')
    return "".join(capa(x.marcado, x.id) for x in filas), js


def filas_de_rotulos(id_: str, rotulos: list[tuple[str, float]], px: int, centro: float, destacados: list[str],
                     vivo: str, sobrio: bool) -> list[Fila]:
    """Los rótulos `(texto, instante)` en filas centradas a la altura `centro`."""
    textos = [r for r, _ in rotulos]
    alto, salida = px * ALTO_PAPEL, []
    for n, fila in enumerate(npa.filas(textos, px, ANCHO_FILA, HUECO, MARGEN)):
        anchos = [npa.ancho(textos[k], px) + 2 * MARGEN for k in fila]
        izq = CENTRO - (sum(anchos) + HUECO * (len(fila) - 1)) / 2
        marcado, js = "", []
        for k, ancho in zip(fila, anchos):
            color = vivo if textos[k] in destacados else "gris" if sobrio else "crema"
            giro = GIROS[k % len(GIROS)] * (.4 if sobrio else 1)
            uno = f"{id_}r{k}"
            marcado += papel(uno, [textos[k]], izq, centro - alto / 2, ancho, alto, px, f"{color}-{k % 2 + 1}",
                             giro=giro)
            js.append(entrada(uno, rotulos[k][1], giro, ancho, sobrio))
            izq += ancho + HUECO
        salida.append(Fila(f"{id_}f{n}", rotulos[fila[0]][1], marcado, js))
    return salida


def papeles_por_linea(id_: str, lineas: list[str], px: int, instantes: list[float], arriba: float, sobrio: bool,
                      ultima: str = "", visible: bool = False, alto: float = ALTO_PAPEL) -> tuple[str, list[str]]:
    """Un papel por línea, uno bajo otro y centrados; el último, en el color `ultima` si se da."""
    marcado, js = "", []
    for k, linea in enumerate(lineas):
        ancho = npa.ancho(linea, px) + 2 * MARGEN
        color = ultima if ultima and k == len(lineas) - 1 else "gris" if sobrio else "crema"
        giro = GIROS[k % len(GIROS)] * .4       # apilados: poco giro, para que no se tapen
        uno = f"{id_}l{k}"
        marcado += papel(uno, [linea], CENTRO - ancho / 2, arriba + k * px * alto, ancho, px * alto, px,
                         f"{color}-{k % 2 + 1}", visible, giro)
        if not visible:
            js.append(entrada(uno, instantes[k], giro, ancho, sobrio, 1.25))
    return marcado, js


def lineas_marcables(destacar: list[str], lineas: list[str], px: int, interlineado: float, arriba: float,
                     izq: float, marca: bool, clave) -> str:
    """Las líneas de una cita o de un texto grande, cada una en su elemento; con `marca`, cada palabra en
    un `.m` por el que pasa el rotulador."""
    vivas = {clave(d) for d in destacar}
    salida = ""
    for k, linea in enumerate(lineas):
        palabras = []
        for w in linea.split():
            pieza = f"<i>{escape(w)}</i>" if clave(w) in vivas else escape(w)
            palabras.append(f'<span class="m">{pieza}</span>' if marca else pieza)
        salida += (f'<div class="lin" style="left:{_n(izq)}px;top:{_n(arriba + k * px * interlineado)}px;'
                   f'font-size:{px}px;line-height:{_n(px * interlineado)}px">{" ".join(palabras)}</div>')
    return salida


def rotulador(selector: str, instantes: list[float], fin: float) -> str:
    """El rotulador pasa por cada palabra entre su instante y el de la siguiente."""
    limites = instantes[1:] + [fin]
    pares = ", ".join(f"[{_n(t)}, {_n(max(.12, (s - t) * .8))}]" for t, s in zip(instantes, limites))
    return f'marca("{selector}", [{pares}]);'


# ── fondos ──────────────────────────────────────────────────────────────────────────────────

def fondo(paleta: str, abre: bool) -> str:
    """El papel de fondo. El que abre el reel no enseña su borde rasgado; el que sube, sí."""
    if paleta == "verde":
        return (img("fondo", "left:-40px;top:-40px;width:1160px;height:2000px;object-fit:cover") if abre
                else img("fondo5", "left:-40px;top:-130px;width:1160px;height:2080px"))
    return img("cielo" if paleta == "noche" else "fondo2", "left:-40px;top:-130px;width:1160px;height:2160px")


def suelo(paleta: str, y: float) -> str:
    """Una tira de papel más oscura por delante, con el borde rasgado a la altura `y`."""
    estilo = f"left:-40px;top:{_n(y - 10)}px;width:1160px;height:2160px"
    if paleta == "noche":
        return img("suelo3", estilo)
    oscura = "fondo5" if paleta == "verde" else "fondo2"
    return img(oscura, f"{estilo};filter:brightness(.5) drop-shadow(0 -8px 8px rgba(20,8,4,.5))")


LIBROS = "transform:rotate(-4deg)"
ESCRITORIO = (img("libros", f"left:90px;top:1420px;width:480px;{LIBROS}", clase="r")
              + img("tintero", "left:600px;top:1310px;width:330px;transform:rotate(3deg)", clase="r"))
