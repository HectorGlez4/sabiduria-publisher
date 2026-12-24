"""
Cuándo entra cada cosa en el diseño collage: cada rótulo, palabra marcada y campo, al oírse.

Se comparan las letras de lo que se ve con las de la transcripción (`narrado_chequeos.transcribir`), sin
tildes, signos ni espacios y con los años en palabras, porque Whisper parte, funde y escribe mal las
palabras. Lo que no se puede situar se reparte por longitud entre el principio y el fin de la frase.

Módulo puro: sin red y con el mismo resultado para la misma entrada.
"""
from __future__ import annotations

from bisect import bisect_left
from collections import Counter
from difflib import SequenceMatcher
from itertools import accumulate
from typing import Callable

from .narrado_guion import FUNCIONALES, anos_en_palabras, clave
from .narrado_pronuncia import numero_en_palabras

MINIMO_CASADO = 0.6      # con menos letras casadas, la transcripción no se usa
CAMPOS_CON_INSTANTE = ("etiqueta", "nombre", "ano", "nota", "claro", "oscuro")


def _letras(texto: str) -> str:
    letras = []
    for trozo in str(texto).split():
        try:
            trozo = anos_en_palabras(trozo, numero_en_palabras)
        except ValueError:      # una cifra que no es un año se compara tal cual
            pass
        letras.append(clave(trozo))
    return "".join(letras)


def _reloj(dichas: str, palabras: list[dict], inicio: float,
           fin: float) -> tuple[Callable[[int, int], float], bool]:
    """`(segundo_de, transcrito)`: el segundo absoluto en que empieza el trozo de `n` letras que
    arranca en la letra `k` de `dichas`."""
    inicio, fin = float(inicio), float(fin)
    oidas, momentos, numeros = "", [], []      # por letra oída: su segundo y el número de su palabra
    for numero, p in enumerate(palabras):
        letras = _letras(p["palabra"])
        oidas += letras
        numeros += [numero] * len(letras)
        momentos += [min(max(inicio + p["inicio"], inicio), fin)] * len(letras)
    casadas, palabra_de = {}, {}
    for a, b, n in SequenceMatcher(None, dichas, oidas, autojunk=False).get_matching_blocks():
        casadas.update((a + i, momentos[b + i]) for i in range(n))
        palabra_de.update((a + i, numeros[b + i]) for i in range(n))
    transcrito = len(casadas) >= MINIMO_CASADO * len(dichas)
    if not transcrito:
        casadas = {}
    indices = sorted(casadas)

    def segundo_de(k: int, n: int) -> float:
        if k in casadas:
            return round(casadas[k], 3)
        # Primera letra mal oída: vale la palabra oída que, ella sola, tiene más de la mitad de las letras
        # del trozo (así no cuenta una letra suelta que case en la palabra anterior o en la siguiente).
        resto = [i for i in range(k + 1, k + n) if i in casadas]
        for numero, cuantas in Counter(palabra_de[i] for i in resto).most_common(1):
            if 2 * cuantas > n:
                return round(next(casadas[i] for i in resto if palabra_de[i] == numero), 3)
        # Entre las letras casadas vecinas; sin ninguna a un lado, el principio o el fin de la frase.
        j = bisect_left(indices, k)
        antes, desde = (indices[j - 1], casadas[indices[j - 1]]) if j else (0, inicio)
        despues, hasta = (indices[j], casadas[indices[j]]) if j < len(indices) else (len(dichas), fin)
        return round(desde + (hasta - desde) * (k - antes) / max(despues - antes, 1), 3)

    return segundo_de, transcrito


def instantes(trozos: list[str], palabras: list[dict], inicio: float, fin: float) -> tuple[list[float], bool]:
    """El segundo absoluto en que empieza cada trozo de la frase, y si sale de la transcripción.
    `palabras` son las de la transcripción del wav; `inicio` y `fin`, los de la frase en el reel."""
    letras = [_letras(t) for t in trozos]
    segundo_de, transcrito = _reloj("".join(letras), palabras, inicio, fin)
    comienzos = accumulate(map(len, letras), initial=0)
    return list(accumulate((segundo_de(k, len(t)) for k, t in zip(comienzos, letras)), max)), transcrito


def de_escena(escena: dict, palabras: list[dict], tiempo: dict) -> dict:
    """Los instantes de una escena: `rotulos`, `palabras` (cita, y texto sin rótulos) y `campos`, más
    `transcritos`, falso si algo se tuvo que repartir. `tiempo` es su item de `linea_de_tiempo`."""
    pantalla = escena["pantalla"]
    inicio, fin = tiempo["inicio"], tiempo["fin"]
    voz = [_letras(w) for w in escena["voz"].split()]
    dichas = "".join(voz)
    fronteras = set(accumulate(map(len, voz), initial=0))    # donde empieza o acaba una palabra
    segundo_de, transcritos = _reloj(dichas, palabras, inicio, fin)

    def buscar(letras: str, desde: int) -> int | None:
        k = dichas.find(letras, desde)
        while k >= 0 and not (k in fronteras and k + len(letras) in fronteras):
            k = dichas.find(letras, k + 1)
        return k if k >= 0 else None

    def primera_dicha(texto: str, desde: int) -> tuple[str, int | None]:
        """La primera palabra no funcional del texto que la voz dice, y dónde."""
        for palabra in texto.split():
            letras = _letras(palabra)
            if letras and palabra.strip(".,;:!?…¿¡\"'«»“”‘’()").lower() not in FUNCIONALES:
                k = buscar(letras, desde)
                if k is None:
                    k = buscar(letras, 0)
                if k is not None:
                    return letras, k
        return "", None

    def situar(textos: list[str], por_palabra: bool = False) -> list[float]:
        nonlocal transcritos
        letras = [_letras(t) for t in textos]
        total = sum(map(len, letras))
        salida, cursor, previas = [], 0, 0
        for texto, una in zip(textos, letras):
            dicha, k = una, buscar(una, cursor)
            if k is None:
                k = buscar(una, 0)
            if k is None and por_palabra:       # un campo dicho a medias entra con esa palabra
                dicha, k = primera_dicha(texto, cursor)
            if k is None:       # no está en la voz: su sitio es proporcional dentro de lo pedido
                transcritos = False
                salida.append(round(inicio + (fin - inicio) * previas / total, 3))
            else:
                salida.append(segundo_de(k, len(dicha)))
                cursor = k + len(dicha)
            previas += len(una)
        return salida

    rotulos = pantalla.get("rotulos") or []
    marcadas = []
    if escena["tipo"] == "cita" or (escena["tipo"] == "texto" and not rotulos):
        marcadas = pantalla["texto"].split()
    nombres = [c for c in CAMPOS_CON_INSTANTE if pantalla.get(c)]
    return {"rotulos": list(accumulate(situar(rotulos), max)),
            "palabras": list(accumulate(situar(marcadas), max)),
            "campos": dict(zip(nombres, situar([pantalla[c] for c in nombres], por_palabra=True))),
            "transcritos": transcritos}
