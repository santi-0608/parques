"""Contexto compartido: reúne los servicios y el lobby para inyectarlos donde se necesiten."""
from __future__ import annotations

import threading
from dataclasses import dataclass, field

from .lobby import Lobby
from .servicios.auth import AuthService
from .servicios.estadisticas import EstadisticasService
from .servicios.recomendador import Recomendador
from .servicios.reloj_externo import RelojExterno
from .servicios.repositorio import crear_repositorio
from .servicios.sincronizador import SincronizadorReloj


@dataclass
class Contexto:
    repositorio: object
    auth: AuthService
    estadisticas: EstadisticasService
    recomendador: Recomendador
    sincronizador: SincronizadorReloj
    lobby: Lobby | None = None
    sesiones: set = field(default_factory=set)  # nombres de usuario con sesión activa
    lock_sesiones: threading.Lock = field(default_factory=threading.Lock)


def crear_contexto() -> Contexto:
    repo = crear_repositorio()
    ctx = Contexto(
        repositorio=repo,
        auth=AuthService(repo),
        estadisticas=EstadisticasService(repo),
        recomendador=Recomendador(),
        sincronizador=SincronizadorReloj(RelojExterno()),
    )
    ctx.lobby = Lobby(ctx)
    return ctx
