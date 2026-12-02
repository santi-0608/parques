"""Pruebas de la geometría lógica del tablero (Figura 1) y de las reglas de movimiento."""
import pytest

from parques import config
from parques.modelos import Color, EstadoFicha, Ficha, Jugador
from parques.tablero import (CASILLAS_ANILLO, ENTRADA_PASILLO_POR_COLOR, LONGITUD_PASILLO, SALIDA_POR_COLOR, SALIDAS,
                             SEGUROS, TOTAL_CASILLAS, Tablero, TipoCasilla, destino_ficha, tipo_casilla)


def test_estructura_de_la_figura_1():
    assert CASILLAS_ANILLO == 4 * 11 + 4 * 6 == 68
    assert TOTAL_CASILLAS == 96                                  # 68 del circuito + 4 pasillos de 7
    assert len(SALIDAS) == 4 and len(SEGUROS) == 8 and not (SALIDAS & SEGUROS)
    assert sorted(SALIDA_POR_COLOR.values()) == [0, 17, 34, 51]  # una por color, equidistantes
    for color, salida in SALIDA_POR_COLOR.items():
        assert ENTRADA_PASILLO_POR_COLOR[color] == (salida - 5) % 68
        assert tipo_casilla(ENTRADA_PASILLO_POR_COLOR[color]) is TipoCasilla.SEGURO   # la punta del brazo es seguro


def ficha(estado, casilla):
    return Ficha(0, estado, casilla)


def test_recorrido_completo_desde_la_salida_hasta_la_meta(monkeypatch):
    monkeypatch.setattr(config, "META_EXACTA", True)
    f = ficha(EstadoFicha.EN_JUEGO, SALIDA_POR_COLOR[Color.ROJO])           # casilla 0
    assert destino_ficha(Color.ROJO, f, 63) == ("ANILLO", 63)               # llega a la punta de su brazo
    assert destino_ficha(Color.ROJO, f, 64) == ("PASILLO", 0)               # entra al pasillo
    assert destino_ficha(Color.ROJO, f, 70) == ("PASILLO", LONGITUD_PASILLO - 1)
    assert destino_ficha(Color.ROJO, f, 71) == ("META", None)               # 63 + 1 + 7: tirada exacta
    assert destino_ficha(Color.ROJO, f, 72) is None                         # se pasaría de la meta


def test_sin_tirada_exacta_basta_con_alcanzar_la_meta(monkeypatch):
    monkeypatch.setattr(config, "META_EXACTA", False)
    assert destino_ficha(Color.AZUL, ficha(EstadoFicha.PASILLO, 5), 12) == ("META", None)


def test_el_circuito_da_la_vuelta():
    f = ficha(EstadoFicha.EN_JUEGO, 66)
    assert destino_ficha(Color.AMARILLO, f, 4) == ("ANILLO", 2)             # 66 -> 67 -> 0 -> 1 -> 2


def partida_de_prueba():
    ana, beto = Jugador("ana", Color.ROJO), Jugador("beto", Color.VERDE)
    return Tablero([ana, beto]), ana, beto


def test_captura_solo_en_casillas_normales():
    tablero, ana, beto = partida_de_prueba()
    beto.fichas[0].estado, beto.fichas[0].casilla = EstadoFicha.EN_JUEGO, 10      # normal
    beto.fichas[1].estado, beto.fichas[1].casilla = EstadoFicha.EN_JUEGO, 7       # seguro
    ana.fichas[0].estado, ana.fichas[0].casilla = EstadoFicha.EN_JUEGO, 5
    ana.fichas[1].estado, ana.fichas[1].casilla = EstadoFicha.EN_JUEGO, 3
    opciones = {o["ficha"]: o for o in tablero.movimientos_validos(ana, 2, 3)}    # suma 5
    assert opciones[0]["destino"] == 10 and opciones[0]["captura"] is True
    assert opciones[1]["destino"] == 8 and opciones[1]["captura"] is False
    resultado = tablero.aplicar(ana, opciones[0])
    assert resultado["capturas"] == [{"jugador": "beto", "ficha": 0}]
    assert beto.fichas[0].estado is EstadoFicha.CARCEL
    # Una ficha rival en un seguro no se captura aunque se caiga encima.
    ana.fichas[2].estado, ana.fichas[2].casilla = EstadoFicha.EN_JUEGO, 2
    en_seguro = next(o for o in tablero.movimientos_validos(ana, 2, 3) if o["ficha"] == 2)
    assert en_seguro["destino"] == 7 and en_seguro["captura"] is False
    tablero.aplicar(ana, en_seguro)
    assert beto.fichas[1].estado is EstadoFicha.EN_JUEGO


def test_las_fichas_del_pasillo_no_se_pueden_capturar():
    tablero, ana, beto = partida_de_prueba()
    beto.fichas[0].estado, beto.fichas[0].casilla = EstadoFicha.PASILLO, 3
    assert tablero.ocupantes(3, excepto=ana) == []


def test_las_fichas_de_la_carcel_solo_salen_con_par():
    tablero, ana, _ = partida_de_prueba()
    assert tablero.movimientos_validos(ana, 1, 2) == []
    salidas = tablero.movimientos_validos(ana, 4, 4)
    assert len(salidas) == 4 and all(o["tipo"] == "SALIR_CARCEL" and o["destino"] == 0 for o in salidas)


def test_no_hay_barreras_ni_limites_por_casilla():
    tablero, ana, _ = partida_de_prueba()
    for i in (0, 1):
        ana.fichas[i].estado, ana.fichas[i].casilla = EstadoFicha.EN_JUEGO, 20
    destinos = [o["destino"] for o in tablero.movimientos_validos(ana, 2, 3)]
    assert destinos == [25, 25]
    ana.fichas[2].estado, ana.fichas[2].casilla = EstadoFicha.EN_JUEGO, 25      # ficha propia en el destino: se permite
    assert 25 in [o["destino"] for o in tablero.movimientos_validos(ana, 2, 3)]
