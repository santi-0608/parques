"""Dados del juego. Se puede inyectar un generador propio para hacer pruebas deterministas."""
from __future__ import annotations

import random


class Dados:
    def __init__(self, rng: random.Random | None = None):
        self._rng = rng or random.Random()

    def lanzar(self) -> tuple[int, int]:
        return self._rng.randint(1, 6), self._rng.randint(1, 6)

    @staticmethod
    def es_par(dado1: int, dado2: int) -> bool:
        return dado1 == dado2
