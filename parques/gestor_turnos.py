"""Control de turnos con threading.Condition (equivale a un semáforo por jugador)."""
from __future__ import annotations

import threading
from typing import Callable

from .modelos import Jugador


class GestorTurnos:
    def __init__(self, jugadores: list[Jugador], primero: Jugador):
        i = jugadores.index(primero)
        self._orden = jugadores[i:] + jugadores[:i]
        self._indice = 0
        self._cond = threading.Condition()

    @property
    def turno_actual(self) -> Jugador:
        with self._cond:
            return self._orden[self._indice]

    def es_su_turno(self, jugador: Jugador) -> bool:
        with self._cond:
            return self._orden[self._indice] is jugador

    def esperar_turno(self, jugador: Jugador, timeout: float | None = None) -> bool:
        """Bloquea el hilo hasta que sea el turno de `jugador`. Devuelve False si vence el timeout."""
        with self._cond:
            return self._cond.wait_for(lambda: self._orden[self._indice] is jugador, timeout)

    def pasar_turno(self, omitir: Callable[[Jugador], bool] | None = None) -> Jugador:
        """Avanza al siguiente jugador (saltando a los que cumplan `omitir`) y despierta a los hilos."""
        with self._cond:
            for _ in range(len(self._orden)):
                self._indice = (self._indice + 1) % len(self._orden)
                if omitir is None or not omitir(self._orden[self._indice]):
                    break
            self._cond.notify_all()
            return self._orden[self._indice]
