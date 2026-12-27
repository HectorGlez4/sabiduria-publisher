"""
El estado del ritmo automático entre una hora y la siguiente: qué avisos faltan por enviar y qué redes están en pausa.

Un aviso queda pendiente hasta que alguien confirma que se envió (`marcar_avisado`): si el envío falla, sale otra vez
en la hora siguiente. Y una vez enviado no se repite mientras la situación siga igual. Nada de aquí toca el teléfono.

    {"avisos": {clave: {"texto", "desde", "avisado"}}, "pausas": {red: {"motivo", "desde"}}}
"""
from __future__ import annotations

import copy
import json
import os
from datetime import datetime
from pathlib import Path

REDES = ("instagram", "threads", "linkedin", "tiktok")  # Facebook sale con la foto de Instagram
MINIMO_FRASES = 14 * 16  # 14 días a 16 frases
FALTA, VUELVE, FRASES = "telefono-falta", "telefono-vuelve", "frases"


def leer(ruta: Path) -> dict:
    """El estado guardado, o {} si falta o está roto: un archivo a medias no puede parar las publicaciones."""
    try:
        estado = json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(estado, dict) or not all(isinstance(estado.get(k, {}), dict) for k in ("avisos", "pausas")):
        return {}
    return estado


def guardar(ruta: Path, estado: dict) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    tmp = ruta.with_name(f".{ruta.name}.tmp")
    tmp.write_text(json.dumps(estado, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, ruta)


def _copia(estado: dict) -> dict:
    nuevo = copy.deepcopy(estado)
    nuevo.setdefault("avisos", {})
    nuevo.setdefault("pausas", {})
    return nuevo


def _avisar(estado: dict, clave: str, texto: str, ahora: datetime) -> None:
    """Deja el aviso pendiente. Si ya existía, solo actualiza su texto: ni se duplica ni vuelve a pendiente."""
    aviso = estado["avisos"].setdefault(clave, {"desde": ahora.isoformat(), "avisado": False})
    aviso["texto"] = texto


def motivo_telefono(e: dict) -> str | None:
    """Por qué no se puede usar el teléfono, para decírselo al usuario; None si está listo."""
    if e["listo"]:
        return None
    if not e["adb"]:
        return "no está conectado por USB o no ha autorizado este Mac"
    if e["bloqueado"] is None:
        return "no se puede leer si está bloqueado"
    if not e["despierto"]:
        return "tiene la pantalla apagada"
    return "está bloqueado"


def evaluar(estado: dict, tel: dict, ahora: datetime) -> tuple[dict, bool]:
    """Anota si el teléfono falta o ha vuelto y dice si se puede publicar en alguna red."""
    nuevo = _copia(estado)
    avisos, motivo = nuevo["avisos"], motivo_telefono(tel)
    if motivo:
        # Volvió sin que llegáramos a decirlo: el usuario sigue creyendo que falta, y ahora es verdad.
        sin_decir = VUELVE in avisos
        avisos.pop(VUELVE, None)
        _avisar(nuevo, FALTA, f"Sabiduría: no publico, el teléfono no está disponible ({motivo}).", ahora)
        if sin_decir:
            avisos[FALTA]["avisado"] = True
        return nuevo, False
    falta = avisos.pop(FALTA, None)
    if falta and falta.get("avisado"):
        _avisar(nuevo, VUELVE, "Sabiduría: el teléfono ha vuelto, retomo las frases.", ahora)
    return nuevo, any(red not in nuevo["pausas"] for red in REDES)


def pendientes(estado: dict) -> list[dict]:
    return [{"clave": c, "texto": a["texto"]} for c, a in estado.get("avisos", {}).items() if not a.get("avisado")]


def marcar_avisado(estado: dict, clave: str) -> dict:
    """KeyError si no hay un aviso con esa clave."""
    nuevo = _copia(estado)
    if clave == VUELVE:
        del nuevo["avisos"][clave]  # cierra el asunto: la próxima pérdida empieza de cero
    else:
        nuevo["avisos"][clave]["avisado"] = True
    return nuevo


def pausar(estado: dict, red: str, motivo: str, ahora: datetime) -> dict:
    nuevo = _copia(estado)
    nuevo["pausas"].setdefault(red, {"motivo": motivo, "desde": ahora.isoformat()})
    _avisar(nuevo, f"pausa-{red}",
            f"Sabiduría: {red.capitalize()} en pausa ({motivo}). Dime «reanuda {red}» cuando esté resuelto.", ahora)
    return nuevo


def reanudar(estado: dict, red: str) -> dict:
    nuevo = _copia(estado)
    nuevo["pausas"].pop(red, None)
    nuevo["avisos"].pop(f"pausa-{red}", None)
    return nuevo


def anotar_reserva(estado: dict, quedan: int, ahora: datetime) -> dict:
    nuevo = _copia(estado)
    if quedan < MINIMO_FRASES:
        _avisar(nuevo, FRASES, f"Sabiduría: quedan {quedan} frases sin publicar, menos de 14 días.", ahora)
    else:
        nuevo["avisos"].pop(FRASES, None)
    return nuevo
