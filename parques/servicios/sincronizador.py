"""Sincronización de relojes estilo Berkeley (ver sección 6.2 del documento de protocolo).

Además de alinear los relojes, la ronda comprueba que todos los jugadores están conectados al mismo tiempo:
el lobby solo arranca la partida con quienes responden dentro del plazo.
"""
from __future__ import annotations

import threading
import time
from typing import Callable

from .. import config


class RondaBerkeley:
    def __init__(self, t_ref: float, clientes: list, al_cerrar: Callable[[set], None] | None = None):
        self.t_ref = t_ref
        self.clientes = list(clientes)
        self.al_cerrar = al_cerrar
        self.envio: dict = {}      # cliente -> instante (monotonic) en que se envió la solicitud
        self.desfases: dict = {}   # cliente -> desfase estimado en ms
        self.cerrada = False
        self.temporizador: threading.Timer | None = None
        self._lock = threading.Lock()

    def registrar(self, cliente, t_cliente: float, t_servidor: float) -> None:
        with self._lock:
            if self.cerrada or cliente not in self.envio or cliente in self.desfases:
                return
            rtt_ms = (time.monotonic() - self.envio[cliente]) * 1000
            self.desfases[cliente] = t_cliente - (t_servidor + rtt_ms / 2)
            completa = len(self.desfases) == len(self.clientes)
        if completa:
            self.cerrar()

    def cerrar(self) -> None:
        """Calcula el promedio, envía a cada cliente su ajuste y avisa quiénes respondieron.
        Se llama al completarse la ronda o por vencimiento del plazo."""
        with self._lock:
            if self.cerrada:
                return
            self.cerrada = True
            desfases = dict(self.desfases)
        if self.temporizador is not None:
            self.temporizador.cancel()
        if desfases:
            promedio = sum(desfases.values()) / (len(desfases) + 1)  # +1: el servidor, con desfase 0
            for cliente, desfase in desfases.items():
                cliente.enviar("sync_ajuste", {"ajuste_ms": round(promedio - desfase, 2)})
        if self.al_cerrar is not None:
            self.al_cerrar(set(desfases))


class SincronizadorReloj:
    def __init__(self, reloj_externo, timeout_s: float | None = None):
        self.reloj = reloj_externo
        self.timeout_s = config.TIMEOUT_SINCRONIZACION_S if timeout_s is None else timeout_s
        self._lock = threading.Lock()
        self._rondas: dict = {}  # cliente -> ronda vigente

    def iniciar_ronda(self, clientes: list, al_cerrar: Callable[[set], None] | None = None) -> None:
        clientes = list(clientes)
        t_ref = self.reloj.hora_referencia_ms()
        ronda = RondaBerkeley(t_ref, clientes, al_cerrar)
        if not clientes:
            ronda.cerrar()
            return
        with self._lock:
            for c in clientes:
                self._rondas[c] = ronda
        for c in clientes:
            ronda.envio[c] = time.monotonic()
        ronda.temporizador = threading.Timer(self.timeout_s, ronda.cerrar)
        ronda.temporizador.daemon = True
        ronda.temporizador.start()
        for c in clientes:
            c.enviar("sync_solicitud", {"t_servidor": t_ref})

    def registrar_respuesta(self, cliente, t_cliente: float, t_servidor: float) -> None:
        with self._lock:
            ronda = self._rondas.get(cliente)
        if ronda is not None:
            ronda.registrar(cliente, t_cliente, t_servidor)

    def olvidar(self, cliente) -> None:
        with self._lock:
            self._rondas.pop(cliente, None)
