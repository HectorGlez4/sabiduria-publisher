"""
Textos que caben en su papel en el diseño collage.

El navegador pinta con las mismas fuentes de `assets/fonts` al tamaño que se devuelve aquí, así que se
mide con el mismo peso y la misma cursiva. Se mide siempre a 1000 px y se escala: a tamaño pequeño
FreeType redondea cada letra a píxeles enteros y el error se acumula.

Módulo puro: sin red y con el mismo resultado para la misma entrada.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Callable

from PIL import ImageFont

from .narrado_proyecto import FUENTES, NoCabe

# nombre: (archivo, peso del eje variable o None si la fuente ya es de un solo peso)
ARCHIVOS = {"lora": ("Lora-Variable.ttf", 700),
            "lora-cursiva": ("Lora-Italic-Variable.ttf", 600),
            "poppins": ("Poppins-Medium.ttf", None)}
REFERENCIA = 1000


@lru_cache(maxsize=None)
def _fuente(nombre: str) -> ImageFont.FreeTypeFont:
    archivo, peso = ARCHIVOS[nombre]
    fuente = ImageFont.truetype(str(FUENTES / archivo), REFERENCIA,
                                layout_engine=ImageFont.Layout.BASIC)     # la misma en cualquier Pillow
    if peso:
        fuente.set_variation_by_axes([peso])
    return fuente


def ancho(texto: str, px: int, fuente: str = "lora") -> float:
    """Los píxeles que ocupa el texto en una línea."""
    return _fuente(fuente).getlength(texto) * px / REFERENCIA


def _no_cabe(texto: str, cabe: Callable[[str], bool], campo: str, escena: int) -> NoCabe:
    """El máximo que se anuncia es el principio más largo del texto que sí cabe al tamaño mínimo."""
    maximo = next((n for n in range(len(texto) - 1, 0, -1) if cabe(texto[:n])), 0)
    return NoCabe(campo, len(texto), maximo, escena=escena)


def ajustar(texto: str, ancho_max: int, px_max: int, px_min: int, campo: str, escena: int,
            fuente: str = "lora") -> int:
    """El mayor tamaño entre `px_max` y `px_min` con el que el texto cabe en una línea."""
    for px in range(px_max, px_min - 1, -1):
        if ancho(texto, px, fuente) <= ancho_max:
            return px
    raise _no_cabe(texto, lambda t: ancho(t, px_min, fuente) <= ancho_max, campo, escena)


def _lineas(texto: str, px: int, ancho_max: int) -> list[str]:
    """Reparte las palabras en líneas sin partir ninguna: la que no quepa sola se queda en la suya."""
    lineas: list[str] = []
    for palabra in texto.split():
        if lineas and ancho(f"{lineas[-1]} {palabra}", px) <= ancho_max:
            lineas[-1] += f" {palabra}"
        else:
            lineas.append(palabra)
    return lineas


def parrafo(texto: str, ancho_max: int, alto_max: int, px_max: int, px_min: int, interlineado: float,
            campo: str, escena: int) -> tuple[int, list[str]]:
    """El mayor tamaño con el que el texto cabe en la caja, y sus líneas. Cada línea mide de alto
    `px * interlineado`. Se mide en `lora` a 700: la cita (600) y la pregunta (700) se pintan en Lora y no
    salen más anchas. Poppins sí mide más: un párrafo en Poppins no se puede ajustar con esto."""
    def cabe(t: str, px: int) -> bool:
        lineas = _lineas(t, px, ancho_max)
        return len(lineas) * px * interlineado <= alto_max and all(ancho(li, px) <= ancho_max for li in lineas)

    for px in range(px_max, px_min - 1, -1):
        if cabe(texto, px):
            return px, _lineas(texto, px, ancho_max)
    raise _no_cabe(texto, lambda t: cabe(t, px_min), campo, escena)


def filas(rotulos: list[str], px: int, ancho_max: int = 610, hueco: int = 14,
          margen: int = 36) -> list[list[int]]:
    """Los índices de los rótulos que se ven juntos, en orden. Cada papel mide su texto más `margen` a
    cada lado, y `hueco` los separa; el que ni solo quepa en `ancho_max` va en su propia fila."""
    grupos: list[list[int]] = []
    usado = 0.0
    for i, rotulo in enumerate(rotulos):
        papel = ancho(rotulo, px) + 2 * margen
        if grupos and usado + hueco + papel <= ancho_max:
            grupos[-1].append(i)
            usado += hueco + papel
        else:
            grupos.append([i])
            usado = papel
    return grupos
