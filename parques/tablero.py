"""Tablero según la Figura 1 del enunciado.

Circuito de 68 casillas que se recorre en sentido antihorario (el turno pasa por la derecha):
  - cada brazo tiene dos columnas laterales de 5 casillas (4 blancas + 1 especial) y una casilla de seguro en la punta;
  - cada esquina tiene un abanico de 6 casillas.
  4 brazos x 11 + 4 abanicos x 6 = 68.  Sumando los 4 pasillos de color (4 x 7 = 28) se obtienen las 96 casillas del enunciado.

Numeración: la casilla 0 es la SALIDA del rojo (columna izquierda del brazo superior) y los índices crecen en el
sentido del juego. El circuito se divide en 4 tramos de 17 casillas, uno por color, en el orden
rojo, amarillo, azul, verde (antihorario). En cada tramo, con s = salida del color:
    s      SALIDA            s+1..s+6   abanico (6 casillas)     s+7   SEGURO
    s+8..s+11  blancas       s+12       SEGURO (punta del brazo del color siguiente)
    s+13..s+16 blancas
La punta del brazo de un color (su «entrada al pasillo») es la casilla s-5: desde ahí sus fichas giran al pasillo.
Las casillas 8 seguros + 4 salidas son las que muestra la figura.
"""
from __future__ import annotations

from enum import Enum

from . import config
from .modelos import Color, EstadoFicha, Ficha, Jugador

CASILLAS_ANILLO = 68
CASILLAS_POR_TRAMO = 17
LONGITUD_PASILLO = 7
TOTAL_CASILLAS = CASILLAS_ANILLO + 4 * LONGITUD_PASILLO   # 96, como dice el enunciado

COLORES_ANTIHORARIO = [Color.ROJO, Color.AMARILLO, Color.AZUL, Color.VERDE]
SALIDA_POR_COLOR = {c: CASILLAS_POR_TRAMO * k for k, c in enumerate(COLORES_ANTIHORARIO)}
ENTRADA_PASILLO_POR_COLOR = {c: (s - 5) % CASILLAS_ANILLO for c, s in SALIDA_POR_COLOR.items()}

SALIDAS = frozenset(SALIDA_POR_COLOR.values())
SEGUROS = frozenset({(s + 7) % CASILLAS_ANILLO for s in SALIDAS} | set(ENTRADA_PASILLO_POR_COLOR.values()))


class TipoCasilla(str, Enum):
    NORMAL = "NORMAL"
    SEGURO = "SEGURO"
    SALIDA = "SALIDA"


def tipo_casilla(indice: int) -> TipoCasilla:
    if indice in SALIDAS:
        return TipoCasilla.SALIDA
    if indice in SEGUROS:
        return TipoCasilla.SEGURO
    return TipoCasilla.NORMAL


def destino_ficha(color: Color, ficha: Ficha, pasos: int) -> tuple[str, int | None] | None:
    """A dónde llega `ficha` si avanza `pasos`: ('ANILLO', casilla), ('PASILLO', índice), ('META', None) o None."""
    if ficha.estado is EstadoFicha.EN_JUEGO:
        hasta_entrada = (ENTRADA_PASILLO_POR_COLOR[color] - ficha.casilla) % CASILLAS_ANILLO
        if pasos <= hasta_entrada:
            return "ANILLO", (ficha.casilla + pasos) % CASILLAS_ANILLO
        en_pasillo = pasos - hasta_entrada - 1          # 0 = primera casilla del pasillo
    elif ficha.estado is EstadoFicha.PASILLO:
        en_pasillo = ficha.casilla + pasos
    else:
        return None
    if en_pasillo < LONGITUD_PASILLO:
        return "PASILLO", en_pasillo
    if en_pasillo == LONGITUD_PASILLO or not config.META_EXACTA:
        return "META", None
    return None                                         # se pasaría de la meta y se exige tirada exacta


class Tablero:
    """No guarda estado propio: las fichas viven en los jugadores y se consultan desde aquí."""

    def __init__(self, jugadores: list[Jugador]):
        self.jugadores = jugadores

    def info(self) -> dict:
        """Datos fijos que el cliente necesita una sola vez para pintar el tablero."""
        return {
            "num_casillas": CASILLAS_ANILLO,
            "orden_colores": [c.value for c in COLORES_ANTIHORARIO],
            "salidas": {c.value: i for c, i in SALIDA_POR_COLOR.items()},
            "entradas": {c.value: i for c, i in ENTRADA_PASILLO_POR_COLOR.items()},
            "seguros": sorted(SEGUROS),
            "longitud_pasillo": LONGITUD_PASILLO,
        }

    def ocupantes(self, casilla: int, excepto: Jugador | None = None) -> list[tuple[Jugador, Ficha]]:
        """Fichas en una casilla del circuito. Las del pasillo y la meta no cuentan: están protegidas."""
        return [
            (j, f)
            for j in self.jugadores
            if j is not excepto
            for f in j.fichas
            if f.estado is EstadoFicha.EN_JUEGO and f.casilla == casilla
        ]

    def _hay_captura(self, jugador: Jugador, destino: int) -> bool:
        # En casillas de seguro o salida la captura no tiene efecto.
        return tipo_casilla(destino) is TipoCasilla.NORMAL and bool(self.ocupantes(destino, excepto=jugador))

    def movimientos_validos(self, jugador: Jugador, dado1: int, dado2: int) -> list[dict]:
        """Jugadas legales (los dados se suman). Cada opción: opcion_id, ficha, tipo, destino, pasillo, captura, seguro."""
        opciones: list[dict] = []

        def nueva(ficha: Ficha, tipo: str, destino=None, pasillo=None, captura=False, seguro=False) -> None:
            opciones.append({"opcion_id": len(opciones) + 1, "ficha": ficha.id, "tipo": tipo, "destino": destino,
                             "pasillo": pasillo, "captura": captura, "seguro": seguro})

        par = dado1 == dado2
        pasos = dado1 + dado2
        for ficha in jugador.fichas:
            if ficha.estado is EstadoFicha.CARCEL:
                if par:   # un par saca una ficha de la cárcel a la casilla de salida
                    nueva(ficha, "SALIR_CARCEL", destino=SALIDA_POR_COLOR[jugador.color], seguro=True)
                continue
            llegada = destino_ficha(jugador.color, ficha, pasos)
            if llegada is None:
                continue
            zona, valor = llegada
            if zona == "ANILLO":
                nueva(ficha, "AVANZAR", destino=valor, captura=self._hay_captura(jugador, valor),
                      seguro=tipo_casilla(valor) is not TipoCasilla.NORMAL)
            elif zona == "PASILLO":
                nueva(ficha, "ENTRAR_PASILLO" if ficha.estado is EstadoFicha.EN_JUEGO else "AVANZAR",
                      pasillo=valor, seguro=True)
            else:
                nueva(ficha, "LLEGAR_META", seguro=True)
        return opciones

    def opciones_premio(self, jugador: Jugador) -> list[dict]:
        """Tres pares seguidos: el jugador lleva a la meta la ficha que escoja, esté donde esté."""
        elegibles = [f for f in jugador.fichas if f.estado is not EstadoFicha.META]
        return [{"opcion_id": i + 1, "ficha": f.id, "tipo": "RETIRAR_FICHA", "destino": None, "pasillo": None,
                 "captura": False, "seguro": True} for i, f in enumerate(elegibles)]

    def aplicar(self, jugador: Jugador, opcion: dict) -> dict:
        """Ejecuta una opción ya validada. Devuelve {'desde', 'hasta', 'estado', 'capturas': [...]}."""
        ficha = jugador.fichas[opcion["ficha"]]
        desde = ficha.casilla
        capturas: list[dict] = []
        tipo = opcion["tipo"]

        if tipo in ("LLEGAR_META", "RETIRAR_FICHA"):
            ficha.estado, ficha.casilla = EstadoFicha.META, None
        elif opcion.get("pasillo") is not None:
            ficha.estado, ficha.casilla = EstadoFicha.PASILLO, opcion["pasillo"]
        else:
            destino = opcion["destino"]
            ficha.estado, ficha.casilla = EstadoFicha.EN_JUEGO, destino
            if tipo_casilla(destino) is TipoCasilla.NORMAL:
                for otro, ficha_ajena in self.ocupantes(destino, excepto=jugador):
                    ficha_ajena.enviar_a_carcel()
                    capturas.append({"jugador": otro.nombre, "ficha": ficha_ajena.id})

        return {"desde": desde, "hasta": ficha.casilla, "estado": ficha.estado.value, "capturas": capturas}
