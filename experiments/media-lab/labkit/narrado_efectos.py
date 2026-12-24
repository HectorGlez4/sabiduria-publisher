"""
Efectos de sonido del diseño collage: qué suena, cuándo y a cuánto de la voz.

Cada efecto cae en un gesto que se ve en la página (`narrado_collage`): la hoja que sube, la etiqueta que
se arranca, el sello, el nombre y el año de un retrato, la mitad oscura de un contraste y la línea del
cierre. En los bloques sobrios solo hay roces, un viento suave y, si son el cierre, su línea.

`eventos` es puro; `pistas` los deja listos para `narrado_voz.mezclar`, con el viento recortado a su tramo.
"""
from __future__ import annotations

import wave
from array import array
from pathlib import Path

from . import narrado_collage as nco
from .narrado_proyecto import PLANTILLA

SONIDOS = PLANTILLA / "collage" / "sonidos"

# dB respecto a la RMS de la voz: en un hueco entre frases y, si la cola del sonido pisa una frase, encima
EN_HUECO = {"rasgado": -8, "golpe": -7, "toque": -10, "roce": -12, "linea": -14}
SOBRE_VOZ = -18
VIENTO_DB = -23          # suena de fondo, en huecos y sobre la voz: su ráfaga (50 ms) sube 4,4 dB sobre la media
VIENTO_PASO = 10.5       # s entre repeticiones: se pisan los fundidos propios del archivo, de 12 s
VIENTO_FUNDIDO = 0.6     # s del fundido al cortarlo donde acaba el tramo sobrio


def _dura(sonido: str) -> float:
    with wave.open(str(SONIDOS / f"{sonido}.wav")) as w:
        return w.getnframes() / w.getframerate()


def _tramos_sobrios(bs: list[dict], subidas: list[tuple[float, float]], total: float) -> list[tuple[float, float]]:
    """Desde que sube el primero de unos bloques sobrios seguidos hasta que otra hoja empieza a taparlos."""
    tramos: list[tuple[float, float]] = []
    for k, b in enumerate(bs):
        if b["tono"] != "sobrio":
            continue
        desde, hasta = subidas[k][0], subidas[k + 1][0] if k + 1 < len(bs) else total
        if k and bs[k - 1]["tono"] == "sobrio":
            desde = tramos.pop()[0]
        tramos.append((desde, hasta))
    return tramos


def _gestos(guion: dict, tiempos: list[dict], ritmos: list[dict]):
    """`(sonido, segundo)` de cada gesto de la página que se oye."""
    escenas = guion["escenas"]
    bs = nco.bloques(escenas)
    for k, (bloque, (desde, llega)) in enumerate(zip(bs, nco._subidas(bs, tiempos))):
        i, sobrio = bloque["escenas"][0], bloque["tono"] == "sobrio"
        p, r = escenas[i]["pantalla"], ritmos[i]
        if k:       # la hoja empieza a moverse con la frase anterior a punto de acabar: el roce, tras ella
            yield "roce", max(desde, tiempos[i - 1]["fin"])
        if bloque["molde"] == "hoja" and not sobrio:
            tachado = next((j for j in bloque["escenas"] if escenas[j]["tipo"] == "tachado"), None)
            if tachado is not None:
                yield "rasgado", tiempos[tachado]["fin"] + nco.ARRANQUE
                yield "golpe", tiempos[tachado]["fin"] + nco.SELLO + nco.CAE_SELLO
        elif bloque["molde"] == "retrato" and not sobrio and k:     # en la portada ya está todo puesto
            _, t_nombre, t_ano, ano = nco._reparto_retrato(p, r, llega)
            yield "toque", max(t_nombre, llega)
            if ano:
                yield "toque", max(t_ano, llega)
        elif bloque["molde"] == "contraste":
            yield "roce", nco._reparto_contraste(p, r, llega)[2]
        elif bloque["molde"] == "cierre":
            yield "linea", tiempos[i]["fin"]


def eventos(guion: dict, tiempos: list[dict], ritmos: list[dict]) -> list[tuple[str, float, float]]:
    """Cada efecto del reel: sonido, segundo y dB respecto a la voz, por orden."""
    total = tiempos[-1]["escena_hasta"]
    salida = []
    for sonido, t in _gestos(guion, tiempos, ritmos):
        t, fin = round(t, 3), t + _dura(sonido)
        if fin > total:
            continue
        pisa = any(t < x["fin"] and fin > x["inicio"] for x in tiempos)
        salida.append((sonido, t, SOBRE_VOZ if pisa else EN_HUECO[sonido]))
    bs = nco.bloques(guion["escenas"])
    for desde, hasta in _tramos_sobrios(bs, nco._subidas(bs, tiempos), total):
        t = desde
        while True:
            salida.append(("viento", round(t, 3), VIENTO_DB))
            if t + _dura("viento") >= hasta:
                break
            t += VIENTO_PASO
    return sorted(salida, key=lambda x: x[1])


def _cortar(origen: Path, segundos: float, destino: Path) -> Path:
    """Los primeros `segundos` de un WAV mono de 16 bits, con fundido de salida."""
    with wave.open(str(origen)) as w:
        params = w.getparams()
        muestras = array("h", w.readframes(min(round(segundos * params.framerate), params.nframes)))
    n = min(round(VIENTO_FUNDIDO * params.framerate), len(muestras))
    for k in range(n):
        muestras[-1 - k] = int(muestras[-1 - k] * k / n)
    with wave.open(str(destino), "wb") as w:
        w.setparams(params)
        w.writeframes(muestras.tobytes())
    return destino


def pistas(guion: dict, tiempos: list[dict], ritmos: list[dict], carpeta: Path) -> list[tuple[Path, float, float]]:
    """Los `eventos` como `efectos` de `narrado_voz.mezclar`: el viento, cortado en `carpeta` donde acaba su
    tramo sobrio."""
    total = tiempos[-1]["escena_hasta"]
    bs = nco.bloques(guion["escenas"])
    tramos = _tramos_sobrios(bs, nco._subidas(bs, tiempos), total)
    salida = []
    for sonido, t, db in eventos(guion, tiempos, ritmos):
        ruta = SONIDOS / f"{sonido}.wav"
        if sonido == "viento":
            hasta = next(z for a, z in tramos if a - .001 <= t < z)
            if t + _dura(sonido) > hasta:
                ruta = _cortar(ruta, hasta - t, Path(carpeta) / f"viento-{round(t * 1000)}.wav")
        salida.append((ruta, t, db))
    return salida
