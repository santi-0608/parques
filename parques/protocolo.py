"""Formato de mensajes JSON entre cliente y servidor (ver el documento de protocolo)."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any


class Codigo:
    """Códigos de error. Los marcados con (nuevo) aún no están en el documento del protocolo."""
    ESTADO_INVALIDO = "ESTADO_INVALIDO"
    CREDENCIALES_INVALIDAS = "CREDENCIALES_INVALIDAS"
    USUARIO_EXISTE = "USUARIO_EXISTE"
    PARTIDA_EN_CURSO = "PARTIDA_EN_CURSO"
    LOBBY_LLENO = "LOBBY_LLENO"
    COLOR_OCUPADO = "COLOR_OCUPADO"
    NO_ES_TU_TURNO = "NO_ES_TU_TURNO"
    OPCION_INVALIDA = "OPCION_INVALIDA"
    MENSAJE_MALFORMADO = "MENSAJE_MALFORMADO"
    COLOR_INVALIDO = "COLOR_INVALIDO"                  # (nuevo)
    COLOR_REQUERIDO = "COLOR_REQUERIDO"                # (nuevo)
    USUARIO_YA_CONECTADO = "USUARIO_YA_CONECTADO"      # (nuevo)
    FASE_INVALIDA = "FASE_INVALIDA"                    # (nuevo)
    INTERNO = "INTERNO"                                # (nuevo)


class ErrorProtocolo(Exception):
    """Error que se devuelve al cliente como mensaje `error`."""

    def __init__(self, codigo: str, mensaje: str = ""):
        super().__init__(f"{codigo}: {mensaje}")
        self.codigo = codigo
        self.mensaje = mensaje


@dataclass
class Mensaje:
    tipo: str
    datos: dict[str, Any] = field(default_factory=dict)
    id: int | None = None


def decodificar(texto: str) -> Mensaje:
    try:
        obj = json.loads(texto)
    except (ValueError, TypeError):
        raise ErrorProtocolo(Codigo.MENSAJE_MALFORMADO, "JSON inválido")
    if not isinstance(obj, dict) or not isinstance(obj.get("tipo"), str):
        raise ErrorProtocolo(Codigo.MENSAJE_MALFORMADO, "Falta el campo 'tipo'")
    datos = obj.get("datos")
    if datos is None:
        datos = {}
    if not isinstance(datos, dict):
        raise ErrorProtocolo(Codigo.MENSAJE_MALFORMADO, "'datos' debe ser un objeto")
    id_ = obj.get("id")
    if id_ is not None and (isinstance(id_, bool) or not isinstance(id_, int)):
        raise ErrorProtocolo(Codigo.MENSAJE_MALFORMADO, "'id' debe ser un número entero")
    return Mensaje(tipo=obj["tipo"], datos=datos, id=id_)


def codificar(tipo: str, datos: dict | None = None, id: int | None = None) -> str:
    sobre: dict[str, Any] = {"tipo": tipo, "datos": datos or {}}
    if id is not None:
        sobre["id"] = id
    return json.dumps(sobre, ensure_ascii=False)
