"""Efectos de la plantilla collage, creados por código y con semilla fija.

`filt`, `toque`, `rasgar` y `soplo` vienen de la prueba del 2026-12-23 (son.py). Todos salen
en WAV mono de 48 kHz con RMS de -20 dBFS; si los picos no caben, se limitan con suavidad.

    ../../../.venv-voz/bin/python -I crear_sonidos.py
"""
from pathlib import Path

import numpy as np
import soundfile as sf

SALIDA = Path(__file__).resolve().parent / "sonidos"
SR = 48000
RMS = 10 ** (-20 / 20)
TECHO = .97
rng = np.random.default_rng(3)


def filt(x, lo, hi):
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    X *= (1 / (1 + (lo / np.maximum(f, 1)) ** 4)) * (1 / (1 + (f / hi) ** 4))
    return np.fft.irfft(X, len(x))


def toque(d=.2):  # papel sobre papel
    t = np.arange(int(SR * d)) / SR
    a = filt(rng.normal(size=len(t)), 500, 6000) * np.exp(-t * 38)
    b = np.sin(2 * np.pi * (95 * t - 60 * t * t)) * np.exp(-t * 32)
    return a / np.abs(a).max() * .55 + b * .7


def rasgar(d):
    m = int(SR * d)
    x = filt(rng.normal(size=m), 900, 11000)
    t = np.linspace(0, 1, m)
    gr = np.repeat(rng.gamma(.7, 1, size=m // 110 + 1), 110)[:m]
    gr = np.convolve(gr, np.ones(60) / 60, "same")
    e = np.minimum(t / .06, 1) * (1 - t) ** .45
    y = x * gr * e
    return y / np.abs(y).max()


def soplo(d):
    m = int(SR * d)
    t = np.linspace(0, 1, m)
    y = filt(rng.normal(size=m), 250, 2200) * np.sin(np.pi * t) ** 2
    return y / np.abs(y).max()


def roce(d):  # una hoja que se desliza sobre otra
    m = int(SR * d)
    t = np.linspace(0, 1, m)
    grano = np.convolve(np.repeat(rng.gamma(2, 1, size=m // 240 + 1), 240)[:m], np.ones(240) / 240, "same")
    return filt(rng.normal(size=m), 1200, 7000) * grano * np.sin(np.pi * t) ** 1.2


def golpe(d):  # un recorte que cae de plano: el toque, con más cuerpo
    # Se crea de 0,3 s y se corta en `d`, fundiendo los últimos 20 ms: así `rng` avanza lo mismo y los
    # sonidos siguientes no cambian
    t = np.arange(int(SR * .3)) / SR
    y = (toque(.3) + np.sin(2 * np.pi * 68 * t) * np.exp(-t * 20) * .8)[:int(SR * d)]
    n = int(SR * .02)
    y[-n:] *= np.linspace(1, 0, n)
    return y


def linea(d):  # trazo de plumilla
    m = int(SR * d)
    t = np.linspace(0, 1, m)
    return filt(rng.normal(size=m), 2500, 7000) * np.minimum(t / .08, 1) * np.minimum((1 - t) / .2, 1)


def viento(d):
    m = int(SR * d)
    t = np.linspace(0, 1, m)
    y = filt(rng.normal(size=m), 120, 700)
    return y * np.minimum(t / .1, 1) * np.minimum((1 - t) / .12, 1) * (.7 + .3 * np.sin(t * 9))


def nivelar(x):
    """Lleva a RMS -20 dBFS. Devuelve (señal, dB que se recortaron al pico más alto)."""
    # 2 ms de entrada y salida: el filtro por FFT es circular y los extremos chasquean.
    n = int(SR * .002)
    x = x.copy()
    x[:n] *= np.linspace(0, 1, n)
    x[-n:] *= np.linspace(1, 0, n)
    g = RMS / np.sqrt(np.mean(x ** 2))
    if np.abs(x * g).max() <= TECHO:
        return x * g, 0.0
    codo = .6

    def limitar(y):
        exceso = np.maximum(np.abs(y) - codo, 0)
        return np.where(exceso > 0, np.sign(y) * (codo + (TECHO - codo) * np.tanh(exceso / (TECHO - codo))), y)

    for _ in range(40):  # limitar quita energía: se compensa hasta volver al RMS
        g *= RMS / np.sqrt(np.mean(limitar(x * g) ** 2))
    y = limitar(x * g)
    return y, 20 * np.log10(np.abs(x * g).max() / np.abs(y).max())


SALIDA.mkdir(exist_ok=True)
for nombre, x in (("toque", toque(.2)), ("roce", roce(.35)), ("rasgado", rasgar(.75)),
                  ("golpe", golpe(.18)), ("soplo", soplo(.6)), ("linea", linea(.55)),
                  ("viento", viento(12))):
    y, recorte = nivelar(x)
    sf.write(SALIDA / f"{nombre}.wav", y, SR, subtype="PCM_16")
    print(f"{nombre}: {len(y) / SR:.2f} s" + (f", picos limitados {recorte:.1f} dB" if recorte else ""))
