"""Papeles estirables de la plantilla collage: borde rasgado y fibra, con semilla fija.

Funciones tomadas de la prueba del 2026-12-23 (papel1.py). Se usan en CSS con
`border-image: url(...) 40 fill / 40px stretch`: todo el rasgado cae en los 40 px del borde.

    uv run --no-project --python 3.12 --with numpy --with pillow python -I crear_papeles.py
"""
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

SALIDA = Path(__file__).resolve().parent / "imagenes"
rng = np.random.default_rng(7)

CREMA, AMARILLO, ROJO, GRIS = (244, 236, 218), (222, 172, 58), (196, 62, 42), (232, 229, 220)


def ruido(w, h, esc, s=1.0):
    a = rng.normal(size=(max(2, h // esc + 2), max(2, w // esc + 2)))
    im = Image.fromarray(((a - a.min()) / np.ptp(a) * 255).astype("uint8")).resize((w, h), Image.BICUBIC)
    return (np.asarray(im, float) / 255 - .5) * s


def borde(n, amp):
    y = np.zeros(n)
    for ps, g in ((170, .9), (47, .45), (13, .22), (4, .10)):
        k = n // ps + 4
        q = rng.normal(size=k) * amp * g
        x = np.arange(n) / ps
        i = x.astype(int)
        f = x - i
        f = f * f * (3 - 2 * f)
        y += q[i] * (1 - f) + q[i + 1] * f
    return y


def papel(nombre, ancho, alto, color, amp, blanco, m=22):
    """Imagen de ancho×alto: a `m` px del canto, el color; `blanco` px más afuera, la fibra clara."""
    W, H = ancho, alto
    xx, yy = np.meshgrid(np.arange(W), np.arange(H))

    def mascara(ext):
        t = m - ext + borde(W, amp)
        b = H - m + ext + borde(W, amp)
        izq = m - ext + borde(H, amp)
        der = W - m + ext + borde(H, amp)
        return (yy > t[None, :]) & (yy < b[None, :]) & (xx > izq[:, None]) & (xx < der[:, None])

    fuera = mascara(blanco)
    dentro = mascara(0) & fuera
    tex = ruido(W, H, 2, 16) + ruido(W, H, 14, 14) + ruido(W, H, 90, 20) + rng.normal(size=(H, W)) * 4
    c = np.array(color, float)[None, None] + tex[..., None]
    n = np.array([250, 246, 236], float)[None, None] + (ruido(W, H, 2, 14) + rng.normal(size=(H, W)) * 4)[..., None]
    rgb = np.where(dentro[..., None], c, n).clip(0, 255)
    a = Image.fromarray((fuera * 255).astype("uint8")).filter(ImageFilter.GaussianBlur(.8))
    im = Image.fromarray(rgb.astype("uint8")).convert("RGBA")
    im.putalpha(a)
    im.save(SALIDA / f"{nombre}.webp", quality=88, method=6)


SALIDA.mkdir(exist_ok=True)
for tono, color in (("crema", CREMA), ("amarillo", AMARILLO), ("rojo", ROJO), ("gris", GRIS)):
    for k in (1, 2):
        papel(f"papel-{tono}-{k}", 700, 150, color, amp=3.5, blanco=6)
for tono, color in (("crema", CREMA), ("gris", GRIS)):
    for k in (1, 2):
        papel(f"cifra-{tono}-{k}", 190, 230, color, amp=3.5, blanco=6)
