"""Modelos de dominio compartidos: colores, fichas, jugadores y estados."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class Color(str, Enum):
    ROJO = "rojo"
    VERDE = "verde"
    AZUL = "azul"
    AMARILLO = "amarillo"


class EstadoFicha(str, Enum):
    CARCEL = "CARCEL"
    EN_JUEGO = "EN_JUEGO"
    PASILLO = "PASILLO"
    META = "META"


class EstadoConexion(str, Enum):
    CONECTADO = "CONECTADO"
    AUTENTICADO = "AUTENTICADO"
    EN_LOBBY = "EN_LOBBY"
    EN_PARTIDA = "EN_PARTIDA"


@dataclass
class Ficha:
    id: int
    estado: EstadoFicha = EstadoFicha.CARCEL
    casilla: int | None = None

    def enviar_a_carcel(self) -> None:
        self.estado = EstadoFicha.CARCEL
        self.casilla = None

    def a_dict(self) -> dict:
        return {"id": self.id, "estado": self.estado.value, "casilla": self.casilla}


@dataclass(eq=False)  # eq=False: los jugadores se comparan por identidad
class Jugador:
    nombre: str
    color: Color | None = None
    listo: bool = False
    pares_seguidos: int = 0
    eliminado: bool = False  # salió de la partida (p. ej. no volvió tras desconectarse)
    fichas: list[Ficha] = field(default_factory=lambda: [Ficha(i) for i in range(4)])
    conexion: Any = None  # ClienteHandler (o un doble de prueba); debe tener enviar() y estado
    partida: Any = None   # Partida en la que está jugando, si hay

    def todas_en_carcel(self) -> bool:
        return all(f.estado is EstadoFicha.CARCEL for f in self.fichas)

    def todas_en_meta(self) -> bool:
        return all(f.estado is EstadoFicha.META for f in self.fichas)

    def fichas_en_meta(self) -> int:
        return sum(1 for f in self.fichas if f.estado is EstadoFicha.META)

    def enviar(self, tipo: str, datos: dict | None = None) -> None:
        """Envía un mensaje a este jugador si sigue conectado."""
        if self.conexion is not None:
            self.conexion.enviar(tipo, datos)

    def a_dict(self) -> dict:
        return {
            "nombre": self.nombre,
            "color": self.color.value if self.color else None,
            "eliminado": self.eliminado,
            "fichas": [f.a_dict() for f in self.fichas],
        }
