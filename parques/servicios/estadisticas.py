"""Ranking de ganadores y probabilidad de victoria."""
from __future__ import annotations


class EstadisticasService:
    def __init__(self, repositorio):
        self.repo = repositorio

    def ranking(self, limite: int = 10) -> list[dict]:
        return self.repo.ranking(limite)

    def probabilidad(self, nombre: str) -> dict:
        # TODO: mejorar el cálculo (p. ej. suavizado bayesiano para jugadores con pocas partidas)
        # y comparar con la probabilidad esperada según el número de jugadores (1/n).
        est = self.repo.estadisticas_jugador(nombre)
        prob = est["victorias"] / est["partidas"] if est["partidas"] else None
        return {"nombre": nombre, "partidas": est["partidas"], "victorias": est["victorias"],
                "probabilidad": prob}

    def historial(self, nombre: str, limite: int = 10) -> list[dict]:
        return self.repo.historial(nombre, limite)
