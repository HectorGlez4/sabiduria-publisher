"""
Chequeos de un reel narrado ya renderizado: composición, audio y viaje de ida y vuelta de la voz.

`chequeo_hyperframes` corre `hyperframes check` sobre el proyecto y devuelve los problemas que
bloquean; `comprimir` deja el render dentro del límite de tamaño; `audio_ok` mide el mp4 con ffmpeg;
`recortar_audio` le quita el silencio final, `transcribir` pasa la voz por Whisper y `comparar` la
contrasta con el guion. Un chequeo que corrió y encontró problemas devuelve una lista; que la
herramienta no corra o no termine lanza `ChequeoFallido`.
"""
from __future__ import annotations

import json
import math
import os
import re
import shutil
import subprocess
import tempfile
import time
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path

from .narrado_guion import _PALABRA
from .narrado_pronuncia import numero_en_palabras

LIMITE_CHECK = 300       # s máximos para `hyperframes check`
LIMITE_TRANSCRIBE = 600  # s máximos para `hyperframes transcribe`
LIMITE_RENDER = 600      # s máximos para `hyperframes render`
LIMITE_FOTOGRAMAS = 300  # s máximos para `hyperframes snapshot`
LIMITE_HERRAMIENTA = 120  # s máximos para ffmpeg y ffprobe
LIMITE_COMPRIMIR = 600   # s máximos para recomprimir el render
VIDEO_MAXRATE = 7_000_000  # b/s de vídeo como mucho al comprimir
AUDIO_BPS = 200_000      # b/s reservados para el audio, que se copia
MARGEN_TAMANO = 0.08     # lo que se deja libre al repartir `max_mb` entre la duración
VERSION = "hyperframes@0.10.67"
AVISOS_QUE_BLOQUEAN = ("outside_safe_zone", "text_below_floor")
SECCIONES_CHECK = ("lint", "runtime", "layout", "motion", "contrast", "craft", "audio")
DURACION_MIN, DURACION_MAX = 25.0, 60.0
SILENCIO_MAX = 1.2
LUFS_MIN, LUFS_MAX = -17.0, -15.0
PICO_MAX = -1.5


class ChequeoFallido(Exception):
    """Una herramienta de chequeo no corrió, no terminó o devolvió algo ilegible."""

    def __init__(self, herramienta: str, motivo: str):
        self.herramienta = herramienta
        self.motivo = motivo
        super().__init__(f"{herramienta}: {motivo}")


def _requiere(herramienta: str) -> str:
    ruta = shutil.which(herramienta)
    if not ruta:
        raise ChequeoFallido(herramienta, f"falta la herramienta «{herramienta}» en el PATH")
    return ruta


def _correr(cmd: list[str], herramienta: str, limite: float, **kw) -> subprocess.CompletedProcess:
    """`subprocess.run` con tope de tiempo: al agotarse lanza ChequeoFallido nombrando herramienta y límite."""
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=limite, **kw)
    except subprocess.TimeoutExpired:
        raise ChequeoFallido(herramienta, f"no terminó en {limite:g} s y se canceló") from None


def _entorno() -> dict:
    return dict(os.environ, DO_NOT_TRACK="1", HYPERFRAMES_SKIP_SKILLS="1")


# ---------------------------------------------------------------- comparar

_MILES = re.compile(r"(?<![\w.,])(\d{1,3})\.(\d{3})(?![\w]|[.,]\d)")
_NUMERO = re.compile(r"(?<!\w)\d+(?!\w)")
_PUNTUACION = re.compile(r"[.,;:!?¿¡…]")
# «una ese» es la letra: Whisper escribe «una S», y a veces la pega a la palabra siguiente («una Scon una raya»).
_LETRAS = {"be": "b", "ce": "c", "de": "d", "efe": "f", "ge": "g", "hache": "h", "jota": "j", "ka": "k", "ele": "l",
           "eme": "m", "ene": "n", "pe": "p", "cu": "q", "erre": "r", "ese": "s", "te": "t", "uve": "v",
           "equis": "x", "zeta": "z"}
PARECIDO_MIN = 0.6  # SequenceMatcher entre lo oído y el nombre escrito o su dicho


def _plegar(palabra: str) -> str:
    base = unicodedata.normalize("NFD", palabra.lower())
    return "".join(c for c in base if c.isalpha() and not unicodedata.combining(c))


def _miles(m: re.Match) -> str:
    """«30.000» como se dice: «treinta mil»; «1.200», «mil doscientos»; «21.500», «veintiún mil quinientos»."""
    miles, resto = int(m.group(1)), int(m.group(2))
    if not miles:
        return m.group()
    delante = "" if miles == 1 else re.sub(r"uno$", "un", numero_en_palabras(miles))
    return f" {delante} mil {numero_en_palabras(resto) if resto else ''} "


def _tokens_con_origen(texto: str) -> list[tuple[str, str]]:
    """`(palabra normalizada, trozo original)`: cifras a palabras (sin punto de miles, las de más de 2999 quedan en cifras y
    no casan con nada), el nombre de una letra tras «una» a la letra, minúsculas, sin tildes y solo letras."""
    def cifra(m: re.Match) -> str:
        n = int(m.group())
        return " " + numero_en_palabras(n) + " " if n <= 2999 else m.group()
    texto = _PUNTUACION.sub(" ", _NUMERO.sub(cifra, _MILES.sub(_miles, texto)))
    salida = []
    for trozo in texto.split():
        limpia = _plegar(trozo) or ("".join(c for c in trozo if c.isdigit()))
        if limpia:
            if salida and salida[-1][0] == "una":
                limpia = _LETRAS.get(limpia, limpia)
            salida.append((limpia, trozo))
    return salida


def _tokens(texto: str) -> list[str]:
    """Palabras normalizadas: cifras a palabras, minúsculas, sin tildes y solo letras."""
    return [t for t, _ in _tokens_con_origen(texto)]


def _suena(palabra: str) -> str:
    """Letras que suenan igual y el reconocedor confunde: b y v («velicosa»), la h muda, no la de «ch»
    («oradadas»), la g ante e o i como j («jeda») y, con seseo, la z y la c ante e o i como s («tasas», «casique»)."""
    palabra = re.sub(r"g(?=[ei])", "j", palabra.replace("v", "b").replace("z", "s"))
    return re.sub(r"c(?=[ei])", "s", re.sub(r"(?<!c)h", "", palabra))


def _juntar(antes: str, palabra: str) -> str:
    """Las palabras seguidas, como suenan: la s final ante otra s no se oye («los salvó» es «lo salvó»)."""
    return antes + (palabra[1:] if antes.endswith("s") and palabra.startswith("s") else palabra)


def _contexto(palabras: list[str], desde: int, hasta: int, margen: int = 2) -> str:
    return " ".join(palabras[max(0, desde - margen):hasta + margen])


def _formas(nombres) -> dict[str, list[str]]:
    """De `nombres` (lista de nombres o `{escrito: [formas aceptadas…]}`) a `{palabra escrita: [formas plegadas]}`."""
    if not nombres:
        return {}
    pares = nombres.items() if isinstance(nombres, dict) else ((n, []) for n in nombres)
    formas: dict[str, list[str]] = {}
    for escrito, aceptadas in pares:
        for palabra in _PALABRA.findall(escrito):
            formas.setdefault(palabra, []).extend(
                f for f in [_plegar(palabra), *(_plegar(a) for a in aceptadas or [])] if f)
    return formas


def comparar(guion_voz: list[str], transcrito: str, nombres: list[str] | dict | None = None) -> str | None:
    """`None` si lo que dijo la voz es el guion; si no, un mensaje con unas cinco palabras de contexto.

    Se normalizan los dos lados: cifras a palabras (`numero_en_palabras`), minúsculas, sin tildes y sin
    nada que no sea letra, de modo que la división de palabras («por qué»/«porqué»), la puntuación y las
    cifras no cuentan; tampoco las letras que suenan igual (`_suena`). Todo lo demás debe coincidir exacto.

    `nombres` son nombres propios del guion que un reconocedor puede escribir distinto («Nietzsche»
    como «Niche», «Frankl» como «Franco»): una lista, o `{escrito: [formas aceptadas, p. ej. el dicho]}`.
    Solo donde el guion escribe uno de esos nombres con mayúscula, la transcripción puede traer otra
    palabra, una sola, que se parezca (`PARECIDO_MIN`) al nombre escrito o a una de sus formas, o el nombre
    partido en dos palabras que juntas suenen exactamente igual («se jeda» por «Segeda»). La misma
    palabra en minúscula no tiene tolerancia, y una palabra ordinaria que falta o sobra sigue siendo
    divergencia aunque se pasen nombres.
    """
    formas = _formas(nombres)
    esperado, partes = [], []
    # partes: ("texto", [palabras]) o ("nombre", [palabra], formas)
    for palabra, trozo in _tokens_con_origen(" ".join(guion_voz)):
        esperado.append(palabra)
        escrito = next((w for w in _PALABRA.findall(trozo) if w[0].isupper() and w in formas), None)
        if escrito is not None:
            partes.append(("nombre", [palabra], formas[escrito]))
        elif partes and partes[-1][0] == "texto":
            partes[-1][1].append(palabra)
        else:
            partes.append(("texto", [palabra], []))
    dicho = _tokens(transcrito)

    i = 0           # palabra de la transcripción por consumir
    pos_guion = 0   # palabra del guion por la que vamos
    for clase, palabras, aceptadas in partes:
        if clase == "nombre":
            if i >= len(dicho):
                return (f"la voz se quedó sin decir «{palabras[0]}» "
                        f"(guion: «…{_contexto(esperado, pos_guion, pos_guion + 1)}…»)")
            partido = _suena("".join(dicho[i:i + 2]))
            if len(dicho) > i + 1 and any(partido == _suena(f) for f in aceptadas):
                i += 2
                pos_guion += 1
                continue
            if max(SequenceMatcher(None, dicho[i], f).ratio() for f in aceptadas) < PARECIDO_MIN:
                return (f"el guion dice el nombre «{palabras[0]}» y la voz dijo «…{_contexto(dicho, i, i + 1)}…», "
                        f"que no se le parece (guion: «…{_contexto(esperado, pos_guion, pos_guion + 1)}…»)")
            i += 1
            pos_guion += 1
            continue
        objetivo, finales = "", []     # finales: hasta dónde llega cada palabra del guion en `objetivo`
        for p in palabras:
            objetivo = _juntar(objetivo, _suena(p))
            finales.append(len(objetivo))
        acumulado, j, inicios = "", i, []
        while len(acumulado) < len(objetivo) and j < len(dicho):
            inicios.append(len(acumulado))
            acumulado = _juntar(acumulado, _suena(dicho[j]))
            j += 1
        if acumulado != objetivo:
            k = 0
            while k < min(len(acumulado), len(objetivo)) and acumulado[k] == objetivo[k]:
                k += 1
            # palabra del guion donde empieza la divergencia
            idx = next((n for n, final in enumerate(finales) if k < final), len(palabras) - 1)
            tok = max((t for t, ini in enumerate(inicios) if ini <= k), default=0)
            tok = i + max(tok, 0)
            if k >= len(acumulado):
                dijo = "(nada más)"
            else:
                dijo = f"«…{_contexto(dicho, tok, tok + 1)}…»"
            return (f"el guion dice «…{_contexto(esperado, pos_guion + idx, pos_guion + idx + 1)}…» "
                    f"y la voz dijo {dijo}")
        i = j
        pos_guion += len(palabras)
    if i < len(dicho):
        return f"la voz dijo de más: «{' '.join(dicho[i:i + 5])}…» (tras «{_contexto(esperado, len(esperado) - 3, len(esperado), 0)}»)"
    return None


# ---------------------------------------------------------------- audio

def _duracion(mp4: Path) -> float:
    r = _correr([_requiere("ffprobe"), "-v", "error", "-show_entries", "format=duration",
                 "-of", "default=nw=1:nk=1", str(mp4)], "ffprobe", LIMITE_HERRAMIENTA)
    try:
        if r.returncode != 0:
            raise ValueError
        return float(r.stdout.strip())
    except ValueError:
        raise ChequeoFallido("ffprobe", f"no pudo medir {Path(mp4).name} (código {r.returncode}): "
                                        f"{(r.stderr.strip() or r.stdout.strip() or 'sin salida')[:300]}") from None


def silencios(mp4: Path) -> list[tuple[float, float]]:
    """Silencios (inicio, fin) con `silencedetect=noise=-40dB:d=0.3`; uno sin `silence_end` llega al final del archivo."""
    r = _correr([_requiere("ffmpeg"), "-hide_banner", "-nostats", "-i", str(mp4), "-vn", "-af",
                 "silencedetect=noise=-40dB:d=0.3", "-f", "null", "-"], "ffmpeg (silencedetect)",
                LIMITE_HERRAMIENTA)
    if r.returncode != 0:
        raise ChequeoFallido("ffmpeg (silencedetect)",
                             f"código {r.returncode}: {r.stderr.strip()[-300:]}")
    inicios = [max(float(x), 0.0) for x in re.findall(r"silence_start: (-?[\d.]+)", r.stderr)]
    fines = [float(x) for x in re.findall(r"silence_end: (-?[\d.]+)", r.stderr)]
    if len(fines) < len(inicios):
        fines.append(max(_duracion(mp4), inicios[len(fines)]))
    return list(zip(inicios, fines))


def medidas(mp4: Path) -> dict:
    """`{"duracion", "lufs", "pico"}`: duración por ffprobe; sonoridad integrada y pico real por `loudnorm`.
    Un valor no finito (audio mudo: -inf) lanza ChequeoFallido."""
    duracion = _duracion(mp4)
    r = _correr([_requiere("ffmpeg"), "-hide_banner", "-nostats", "-i", str(mp4), "-vn", "-af",
                 "loudnorm=print_format=json", "-f", "null", "-"], "ffmpeg (loudnorm)", LIMITE_HERRAMIENTA)
    bloques = re.findall(r"\{[^{}]*\}", r.stderr)
    try:
        datos = json.loads(bloques[-1])
        m = {"duracion": duracion, "lufs": float(datos["input_i"]), "pico": float(datos["input_tp"])}
    except (IndexError, KeyError, ValueError):
        raise ChequeoFallido("ffmpeg (loudnorm)",
                             f"no devolvió las medidas (código {r.returncode}): {r.stderr.strip()[-300:]}") from None
    malas = [k for k, v in m.items() if not math.isfinite(v)]
    if malas:
        raise ChequeoFallido("ffmpeg (loudnorm)", f"medidas no finitas {malas}: ¿audio mudo?")
    return m


def comprimir(mp4: Path, destino: Path, total: float, max_mb: float = 30.0) -> Path:
    """Recomprime el vídeo de `mp4` (de `total` s) en `destino`: H.264 `yuv420p`, `+faststart` y el audio tal
    cual, sin pasar de `VIDEO_MAXRATE` ni de lo que cabe en `max_mb` (millones de bytes). Si aun así se pasa,
    ChequeoFallido y no queda archivo."""
    herramienta = "ffmpeg (comprimir)"
    maxrate = int(min(VIDEO_MAXRATE, max_mb * 8e6 * (1 - MARGEN_TAMANO) / total - AUDIO_BPS))
    if maxrate <= 0:
        raise ChequeoFallido(herramienta, f"en {max_mb:g} MB no caben {total:g} s de vídeo")
    destino = Path(destino)
    r = _correr([_requiere("ffmpeg"), "-y", "-loglevel", "error", "-i", str(mp4), "-c:v", "libx264", "-crf", "18",
                 "-maxrate", str(maxrate), "-bufsize", str(maxrate), "-pix_fmt", "yuv420p", "-c:a", "copy",
                 "-movflags", "+faststart", str(destino)], herramienta, LIMITE_COMPRIMIR)
    if r.returncode != 0 or not destino.exists():
        raise ChequeoFallido(herramienta, f"código {r.returncode}: {r.stderr.strip()[-300:]}")
    pesa = destino.stat().st_size
    if pesa > max_mb * 1e6:
        destino.unlink()
        raise ChequeoFallido(herramienta, f"el mp4 pesa {pesa / 1e6:.2f} MB, más de {max_mb:g}")
    return destino


def recortar_audio(mp4: Path, hasta: float, destino: Path, desde: float = 0) -> Path:
    """El audio de `mp4` entre los segundos `desde` y `hasta`, en WAV. Si el audio no llega hasta ahí,
    ChequeoFallido: faltaría voz."""
    herramienta = "ffmpeg (recortar)"
    destino = Path(destino)
    r = _correr([_requiere("ffmpeg"), "-y", "-loglevel", "error", "-i", str(mp4), "-vn", "-ss", f"{desde:.3f}", "-to", f"{hasta:.3f}",
                 "-c:a", "pcm_s16le", str(destino)], herramienta, LIMITE_HERRAMIENTA)
    if r.returncode != 0 or not destino.exists():
        raise ChequeoFallido(herramienta, f"código {r.returncode}: {r.stderr.strip()[-300:]}")
    dura = _duracion(destino)
    if desde + dura < hasta - 0.05:
        raise ChequeoFallido(herramienta, f"el audio de {Path(mp4).name} acaba en {desde + dura:.2f} s, antes del "
                                          f"corte en {hasta:.2f} s: la voz quedaría cortada")
    return destino


def audio_ok(mp4: Path, fin_narracion: float) -> list[str]:
    """Problemas de audio: duración fuera de 25–60 s, silencio de más de 1,2 s que empiece antes de `fin_narracion` (aunque acabe después),
    sonoridad fuera de −17…−15 LUFS o pico por encima de −1,5 dB. Lista vacía si todo está bien."""
    problemas = []
    m = medidas(mp4)
    if not DURACION_MIN <= m["duracion"] <= DURACION_MAX:
        problemas.append(f"duración {m['duracion']:.1f} s fuera de {DURACION_MIN:g}–{DURACION_MAX:g} s")
    for inicio, fin in silencios(mp4):
        # la cola natural empieza en `fin_narracion`; todo silencio largo que empieza antes es un hueco
        if fin - inicio > SILENCIO_MAX and inicio < fin_narracion - 0.05:
            problemas.append(f"silencio de {fin - inicio:.1f} s entre {inicio:.1f} s y {fin:.1f} s "
                             f"(máximo {SILENCIO_MAX:g} s)")
    if not LUFS_MIN <= m["lufs"] <= LUFS_MAX:
        problemas.append(f"sonoridad {m['lufs']:.1f} LUFS fuera de {LUFS_MIN:g}…{LUFS_MAX:g}")
    if m["pico"] > PICO_MAX:
        problemas.append(f"pico {m['pico']:.1f} dB por encima de {PICO_MAX:g} dB")
    return problemas


# ---------------------------------------------------------------- hyperframes

SECCIONES_ACTIVAS = ("contrast", "craft")  # las que la corrida real de la espiga tenía activadas


def problemas_de_check(informe: dict, codigo_salida: int = 0) -> list[str]:
    """Errores y avisos que bloquean (`outside_safe_zone`, `text_below_floor`) de un informe de `check --json`.

    Un informe en el que el chequeo no pudo correr lanza ChequeoFallido: navegador omitido, informe
    truncado, sin muestras de maquetación, una sección ausente o con `findings` mal formado,
    `contrast`/`craft` desactivados, un `errorCount` mayor que los errores leídos, o la herramienta
    con código de salida distinto de cero sin ningún error en el informe."""
    def falla(motivo: str):
        return ChequeoFallido("hyperframes check", motivo)

    if not isinstance(informe, dict):
        raise falla("el informe no es un objeto JSON")
    if informe.get("browserSkipped"):
        raise falla("el navegador se omitió: la maquetación no se comprobó")
    problemas = []
    total_errores = 0
    for seccion in SECCIONES_CHECK:
        datos = informe.get(seccion)
        if not isinstance(datos, dict):
            raise falla(f"falta la sección «{seccion}» del informe")
        hallazgos = datos.get("findings")
        if not isinstance(hallazgos, list) or not all(isinstance(h, dict) for h in hallazgos):
            raise falla(f"la sección «{seccion}» trae `findings` mal formado")
        if seccion in SECCIONES_ACTIVAS and datos.get("enabled") is not True:
            raise falla(f"la sección «{seccion}» está desactivada")
        if seccion == "layout":
            if datos.get("truncated"):
                raise falla("el informe de «layout» está truncado")
            if not isinstance(datos.get("samples"), list) or not datos["samples"]:
                raise falla("«layout» no tomó ninguna muestra")
        errores = sum(1 for h in hallazgos if h.get("severity") == "error")
        total_errores += errores
        contados = datos.get("errorCount", 0)
        if isinstance(contados, int) and contados > errores:
            raise falla(f"«{seccion}» declara {contados} error(es) y solo se leyeron {errores}")
        for h in hallazgos:
            codigo = h.get("code", "?")
            if h.get("severity") == "error" or (h.get("severity") == "warning" and codigo in AVISOS_QUE_BLOQUEAN):
                cuando = f" t={h['time']:g}s" if isinstance(h.get("time"), (int, float)) else ""
                donde = f" {h['selector']}" if h.get("selector") else ""
                texto = f" «{h['text']}»" if h.get("text") else ""
                problemas.append(f"{seccion}: {codigo}{cuando}{donde}{texto} — {h.get('message', '')}")
    if codigo_salida != 0 and total_errores == 0:
        raise falla(f"terminó con código {codigo_salida} pero el informe no trae ningún error que lo explique")
    return problemas


ATERRIZAJE = .15         # desde que la hoja llega hasta que su papel, que cae ampliado, se queda en su tamaño
MUESTRAS_CHECK = 9       # las que toma `hyperframes check` si no se le dice cuáles
_DURACION = re.compile(r'data-duration="([\d.]+)"')
_SECCION = re.compile(r'<section [^>]*data-start="([\d.]+)" data-duration="([\d.]+)"')


def muestras_check(html: str) -> list[float]:
    """Los nueve instantes de siempre (puntos medios de la duración). El que cae mientras una hoja sube sobre
    la anterior, que la tapa a propósito, o mientras su papel aterriza ampliado, pasa al final del aterrizaje:
    ahí ya se mira la hoja nueva entera y en su sitio."""
    total = float(_DURACION.search(html).group(1))
    hojas = [(float(i), float(i) + float(d)) for i, d in _SECCION.findall(html)]
    subidas = [(nueva[0], vieja[1]) for vieja, nueva in zip(hojas, hojas[1:]) if nueva[0] < vieja[1]]
    muestras = []
    for i in range(MUESTRAS_CHECK):
        t = total * (2 * i + 1) / (2 * MUESTRAS_CHECK)
        for desde, hasta in subidas:
            if desde <= t < hasta + ATERRIZAJE:
                t = hasta + ATERRIZAJE
        muestras.append(round(t, 3))
    return muestras


def chequeo_hyperframes(proyecto: Path) -> list[str]:
    """Corre `hyperframes check` en el proyecto; devuelve sus errores y los avisos de zona segura y de
    texto bajo el mínimo. `timeline_track_too_dense` y `nested_structure_needs_subcomposition` se ignoran.
    Si el chequeo no corrió de verdad lanza ChequeoFallido (ver `problemas_de_check`)."""
    instantes = ",".join(f"{t:g}" for t in muestras_check((Path(proyecto) / "index.html").read_text(encoding="utf-8")))
    r = _correr([_requiere("npx"), "--yes", VERSION, "check", "--no-cache", "--json", "--at", instantes],
                "hyperframes check", LIMITE_CHECK, cwd=str(proyecto), env=_entorno())
    try:
        informe = json.loads(r.stdout)
    except ValueError:
        ultima = (r.stderr.strip().splitlines() or [r.stdout.strip()[:200] or "sin salida"])[-1]
        raise ChequeoFallido("hyperframes check",
                             f"código {r.returncode} y sin informe JSON legible: {ultima[:300]}") from None
    return problemas_de_check(informe, r.returncode)


def palabras_de_transcripcion(crudo: list) -> dict:
    """De la transcripción de Whisper (`[{"text","start","end"}]`) a `{"texto", "palabras"}`."""
    palabras = [{"palabra": str(p["text"]), "inicio": float(p["start"])} for p in crudo]
    return {"texto": " ".join(p["palabra"] for p in palabras), "palabras": palabras}


def transcribir(audio: Path) -> dict:
    """Transcribe `audio` con Whisper `small` en español: `{"texto", "palabras": [{"palabra", "inicio"}]}`."""
    with tempfile.TemporaryDirectory() as d:
        r = _correr([_requiere("npx"), "--yes", VERSION, "transcribe", str(Path(audio).resolve()),
                     "-d", d, "--model", "small", "--language", "es", "--json"],
                    "hyperframes transcribe", LIMITE_TRANSCRIBE, env=_entorno())
        destino = Path(d) / "transcript.json"
        if r.returncode != 0 or not destino.exists():
            ultima = (r.stderr.strip().splitlines() or r.stdout.strip().splitlines() or ["sin salida"])[-1]
            raise ChequeoFallido("hyperframes transcribe", f"código {r.returncode}: {ultima[:300]}")
        try:
            crudo = json.loads(destino.read_text(encoding="utf-8"))
            resultado = palabras_de_transcripcion(crudo)
        except (ValueError, KeyError, TypeError):
            raise ChequeoFallido("hyperframes transcribe", "transcript.json ilegible") from None
    if not resultado["palabras"]:
        raise ChequeoFallido("hyperframes transcribe", "la transcripción no tiene palabras")
    return resultado


_ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


def render(proyecto: Path) -> Path:
    """Renderiza el proyecto con `hyperframes render` y devuelve el `.mp4` más reciente de `renders/`."""
    proyecto = Path(proyecto)
    antes = time.time() - 1
    r = _correr([_requiere("npx"), "--yes", VERSION, "render"], "hyperframes render", LIMITE_RENDER,
                cwd=str(proyecto), env=_entorno())
    if r.returncode != 0:
        ultima = (r.stderr.strip().splitlines() or r.stdout.strip().splitlines() or ["sin salida"])[-1]
        raise ChequeoFallido("hyperframes render", f"código {r.returncode}: {_ANSI.sub('', ultima)[:300]}")
    nuevos = [m for m in (proyecto / "renders").glob("*.mp4") if m.stat().st_mtime >= antes]
    if not nuevos:
        raise ChequeoFallido("hyperframes render", "terminó sin dejar ningún .mp4 en renders/")
    return max(nuevos, key=lambda m: m.stat().st_mtime)


def fotogramas(proyecto: Path, segundos: list[float]) -> Path:
    """Captura un fotograma por instante con `hyperframes snapshot --at` y devuelve la hoja de contactos. Con
    más de nueve instantes hyperframes la parte en páginas (`contact-sheet-1.jpg`…): se juntan en una."""
    proyecto = Path(proyecto)
    if not segundos:
        raise ChequeoFallido("hyperframes snapshot", "no se pidió ningún instante")
    at = ",".join(f"{s:g}" for s in segundos)
    r = _correr([_requiere("npx"), "--yes", VERSION, "snapshot", "--at", at, "--no-end"], "hyperframes snapshot",
                LIMITE_FOTOGRAMAS, cwd=str(proyecto), env=_entorno())
    salida = _ANSI.sub("", r.stdout)
    if r.returncode != 0:
        ultima = (r.stderr.strip().splitlines() or salida.strip().splitlines() or ["sin salida"])[-1]
        raise ChequeoFallido("hyperframes snapshot", f"código {r.returncode}: {ultima[:300]}")
    hojas = []
    for ruta in map(Path, re.findall(r"(\S*contact-sheet(?:-\d+)?\.jpg)", salida)):
        ruta = ruta if ruta.is_absolute() else proyecto / ruta
        if ruta.exists() and ruta not in hojas:
            hojas.append(ruta)
    if not hojas:
        raise ChequeoFallido("hyperframes snapshot", "no informó ninguna contact-sheet.jpg existente")
    return hojas[0] if len(hojas) == 1 else _apilar(hojas, hojas[0].with_name("contact-sheet.jpg"))


def _apilar(hojas: list[Path], destino: Path) -> Path:
    """Las páginas de la hoja de contactos, una debajo de otra."""
    from PIL import Image
    paginas = [Image.open(h).convert("RGB") for h in hojas]
    junta = Image.new("RGB", (max(p.width for p in paginas), sum(p.height for p in paginas)))
    arriba = 0
    for p in paginas:
        junta.paste(p, (0, arriba))
        arriba += p.height
    junta.save(destino, quality=88)
    return destino
