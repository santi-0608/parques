"""Pruebas del lobby y de la partida usando conexiones falsas (sin red)."""
import time

import pytest

from parques import config
from parques.contexto import crear_contexto
from parques.modelos import EstadoConexion, EstadoFicha, Jugador
from parques.protocolo import Codigo, ErrorProtocolo


class ConexionFalsa:
    """Se comporta como un cliente: responde la sincronización salvo que `responde_sync` sea False."""

    def __init__(self, ctx, responde_sync=True):
        self.ctx = ctx
        self.responde_sync = responde_sync
        self.estado = EstadoConexion.AUTENTICADO
        self.mensajes = []
        self.jugador = None

    def enviar(self, tipo, datos=None, id=None):
        self.mensajes.append((tipo, datos))
        if tipo == "sync_solicitud" and self.responde_sync:
            self.ctx.sincronizador.registrar_respuesta(self, datos["t_servidor"] + 5.0, datos["t_servidor"])

    def tipos(self):
        return [t for t, _ in self.mensajes]

    def ultimo(self, tipo):
        return [d for t, d in self.mensajes if t == tipo][-1]


class DadosFijos:
    def __init__(self, *tiradas):
        self._tiradas = list(tiradas)

    def lanzar(self):
        return self._tiradas.pop(0)


def jugador(ctx, nombre, **kw):
    c = ConexionFalsa(ctx, **kw)
    j = Jugador(nombre=nombre, conexion=c)
    c.jugador = j
    return j, c


def entrar(ctx, *nombres_colores):
    """Une al lobby a varios jugadores (nombre, color) y los deja listos. Devuelve [(jugador, conexión), ...]."""
    gente = []
    for nombre, color in nombres_colores:
        j, c = jugador(ctx, nombre)
        ctx.lobby.unirse(j)
        ctx.lobby.elegir_color(j, color)
        gente.append((j, c))
    for j, _ in gente:
        ctx.lobby.listo(j)
    return gente


@pytest.fixture
def ctx():
    return crear_contexto()


@pytest.fixture
def partida_de_dos(ctx):
    """Ana (rojo) y Beto (verde) con la partida iniciada. Devuelve (ctx, ana, ca, beto, cb)."""
    (ana, ca), (beto, cb) = entrar(ctx, ("ana", "rojo"), ("beto", "verde"))
    return ctx, ana, ca, beto, cb


def _empezar_con_ana(ctx, ana, beto, *tiradas):
    p = ctx.lobby.partida_activa
    p.dados = DadosFijos((6, 5), (1, 2), *tiradas)   # Ana gana la tirada inicial
    p.lanzar_dados(ana)
    p.lanzar_dados(beto)
    assert p.turnos.turno_actual is ana
    return p


# ---------- lobby ----------
def test_lobby_no_inicia_con_un_solo_jugador(ctx):
    ana, _ = jugador(ctx, "ana")
    ctx.lobby.unirse(ana)
    ctx.lobby.elegir_color(ana, "rojo")
    ctx.lobby.listo(ana)
    assert not ctx.lobby.partida_en_curso


def test_color_unico(ctx):
    ana, _ = jugador(ctx, "ana")
    beto, _ = jugador(ctx, "beto")
    ctx.lobby.unirse(ana)
    ctx.lobby.unirse(beto)
    ctx.lobby.elegir_color(ana, "rojo")
    with pytest.raises(ErrorProtocolo) as e:
        ctx.lobby.elegir_color(beto, "rojo")
    assert e.value.codigo == Codigo.COLOR_OCUPADO


def test_listo_exige_color(ctx):
    ana, _ = jugador(ctx, "ana")
    ctx.lobby.unirse(ana)
    with pytest.raises(ErrorProtocolo) as e:
        ctx.lobby.listo(ana)
    assert e.value.codigo == Codigo.COLOR_REQUERIDO


def test_inicio_de_partida_y_bloqueo_del_lobby(partida_de_dos):
    ctx, ana, ca, beto, cb = partida_de_dos
    assert ctx.lobby.partida_en_curso
    for tipo in ("sync_solicitud", "sync_ajuste", "partida_iniciada", "turno_de"):
        assert tipo in ca.tipos() and tipo in cb.tipos()
    # La sincronización va ANTES de la partida: así se sabe que todos están conectados a la vez.
    assert ca.tipos().index("sync_ajuste") < ca.tipos().index("partida_iniciada")
    assert ca.estado is EstadoConexion.EN_PARTIDA

    tercero, _ = jugador(ctx, "carla")
    with pytest.raises(ErrorProtocolo) as e:
        ctx.lobby.unirse(tercero)
    assert e.value.codigo == Codigo.PARTIDA_EN_CURSO


def test_sin_respuesta_de_sincronizacion_no_se_arranca(monkeypatch):
    monkeypatch.setattr(config, "TIMEOUT_SINCRONIZACION_S", 0.2)
    ctx = crear_contexto()
    ana, ca = jugador(ctx, "ana")
    beto, cb = jugador(ctx, "beto", responde_sync=False)     # Beto «no está conectado»
    for j, color in ((ana, "rojo"), (beto, "verde")):
        ctx.lobby.unirse(j)
        ctx.lobby.elegir_color(j, color)
    ctx.lobby.listo(ana)
    ctx.lobby.listo(beto)
    time.sleep(0.5)
    assert not ctx.lobby.partida_en_curso                    # quedaba 1 jugador: no se puede jugar
    assert "partida_iniciada" not in ca.tipos()
    assert cb.estado is EstadoConexion.AUTENTICADO and "sync_fallida" in cb.tipos()
    assert ana.listo is False and "sync_fallida" in ca.tipos()   # Ana sigue en el lobby y debe confirmar de nuevo


def test_con_tres_jugadores_empieza_sin_el_que_no_responde(monkeypatch):
    monkeypatch.setattr(config, "TIMEOUT_SINCRONIZACION_S", 0.2)
    ctx = crear_contexto()
    ana, ca = jugador(ctx, "ana")
    beto, cb = jugador(ctx, "beto")
    carla, cc = jugador(ctx, "carla", responde_sync=False)
    for j, color in ((ana, "rojo"), (beto, "verde"), (carla, "azul")):
        ctx.lobby.unirse(j)
        ctx.lobby.elegir_color(j, color)
    for j in (ana, beto, carla):                              # todos entran primero y luego confirman
        ctx.lobby.listo(j)
    time.sleep(0.5)
    assert ctx.lobby.partida_activa is not None
    assert [j.nombre for j in ctx.lobby.partida_activa.jugadores] == ["ana", "beto"]
    assert "partida_iniciada" not in cc.tipos()


# ---------- turnos ----------
def test_tirada_inicial_gana_el_mayor_y_el_empate_se_repite(partida_de_dos):
    ctx, ana, ca, beto, cb = partida_de_dos
    p = ctx.lobby.partida_activa
    p.dados = DadosFijos((4, 3), (5, 2), (1, 2), (6, 5))    # empate 7-7 y luego gana Beto
    p.lanzar_dados(ana)
    p.lanzar_dados(beto)
    assert p.turnos is None
    p.lanzar_dados(ana)
    p.lanzar_dados(beto)
    assert p.turnos.turno_actual is beto


def test_fuera_de_turno_se_rechaza(partida_de_dos):
    ctx, ana, ca, beto, cb = partida_de_dos
    with pytest.raises(ErrorProtocolo) as e:
        ctx.lobby.partida_activa.lanzar_dados(beto)
    assert e.value.codigo == Codigo.NO_ES_TU_TURNO


def test_par_saca_una_ficha_de_la_carcel_y_repite_turno(partida_de_dos):
    ctx, ana, ca, beto, cb = partida_de_dos
    p = _empezar_con_ana(ctx, ana, beto, (3, 3))
    p.lanzar_dados(ana)
    opciones = ca.ultimo("opciones")["lista"]
    assert {o["tipo"] for o in opciones} == {"SALIR_CARCEL"} and len(opciones) == 4
    p.mover(ana, opciones[0]["opcion_id"])
    assert ana.fichas[0].estado is EstadoFicha.EN_JUEGO and ana.fichas[0].casilla == 0   # salida del rojo
    assert [f.estado for f in ana.fichas[1:]] == [EstadoFicha.CARCEL] * 3                # sale UNA por cada par
    assert p.turnos.turno_actual is ana


def test_tres_intentos_en_la_carcel_y_pasa_el_turno(partida_de_dos):
    ctx, ana, ca, beto, cb = partida_de_dos
    p = _empezar_con_ana(ctx, ana, beto, (1, 2), (1, 3), (2, 4))
    for _ in range(3):
        assert p.turnos.turno_actual is ana
        p.lanzar_dados(ana)
    assert p.turnos.turno_actual is beto


def test_tres_pares_seguidos_llevan_una_ficha_a_la_meta_y_el_turno_no_pasa(partida_de_dos):
    ctx, ana, ca, beto, cb = partida_de_dos
    p = _empezar_con_ana(ctx, ana, beto, (2, 2), (3, 3), (4, 4))
    p.lanzar_dados(ana)
    p.mover(ana, ca.ultimo("opciones")["lista"][0]["opcion_id"])         # par 1: sale una ficha
    p.lanzar_dados(ana)
    p.mover(ana, ca.ultimo("opciones")["lista"][0]["opcion_id"])         # par 2: avanza 6
    p.lanzar_dados(ana)                                                  # par 3: solo vale el premio
    premio = ca.ultimo("opciones")["lista"]
    assert {o["tipo"] for o in premio} == {"RETIRAR_FICHA"} and len(premio) == 4   # incluso las de la cárcel
    p.mover(ana, next(o["opcion_id"] for o in premio if o["ficha"] == 3))
    assert ana.fichas[3].estado is EstadoFicha.META
    assert ana.fichas[0].casilla == 6                                    # el movimiento del tercer par se perdió
    assert p.turnos.turno_actual is ana and ana.pares_seguidos == 0      # el turno no pasa


def test_llegar_a_la_meta_con_la_ultima_ficha_gana_y_se_reabre_el_lobby(partida_de_dos):
    ctx, ana, ca, beto, cb = partida_de_dos
    p = _empezar_con_ana(ctx, ana, beto, (1, 2))
    for f in ana.fichas[:3]:
        f.estado, f.casilla = EstadoFicha.META, None
    ana.fichas[3].estado, ana.fichas[3].casilla = EstadoFicha.PASILLO, 5   # a 3 pasos de pasarse de la meta
    p.lanzar_dados(ana)
    opcion = ca.ultimo("opciones")["lista"][0]
    assert opcion["tipo"] == "LLEGAR_META"
    p.mover(ana, opcion["opcion_id"])
    assert p.terminada and cb.ultimo("partida_terminada")["ganador"] == "ana"
    assert not ctx.lobby.partida_en_curso and ca.estado is EstadoConexion.AUTENTICADO
    assert ctx.estadisticas.ranking(5)[0] == {"nombre": "ana", "victorias": 1, "partidas": 1}


def test_captura_envia_la_ficha_ajena_a_la_carcel(partida_de_dos):
    ctx, ana, ca, beto, cb = partida_de_dos
    p = _empezar_con_ana(ctx, ana, beto, (1, 2))
    ana.fichas[0].estado, ana.fichas[0].casilla = EstadoFicha.EN_JUEGO, 10
    beto.fichas[0].estado, beto.fichas[0].casilla = EstadoFicha.EN_JUEGO, 13   # casilla normal
    p.lanzar_dados(ana)
    opcion = next(o for o in ca.ultimo("opciones")["lista"] if o["destino"] == 13)
    assert opcion["captura"] is True
    p.mover(ana, opcion["opcion_id"])
    assert beto.fichas[0].estado is EstadoFicha.CARCEL and "captura" in cb.tipos()


def test_recomendacion_prefiere_capturar(partida_de_dos):
    ctx, ana, ca, beto, cb = partida_de_dos
    p = _empezar_con_ana(ctx, ana, beto, (1, 2))
    ana.fichas[0].estado, ana.fichas[0].casilla = EstadoFicha.EN_JUEGO, 10
    ana.fichas[1].estado, ana.fichas[1].casilla = EstadoFicha.EN_JUEGO, 30
    beto.fichas[0].estado, beto.fichas[0].casilla = EstadoFicha.EN_JUEGO, 13
    p.lanzar_dados(ana)
    rec = p.recomendar(ana)
    elegida = next(o for o in ca.ultimo("opciones")["lista"] if o["opcion_id"] == rec["opcion_id"])
    assert elegida["destino"] == 13 and "captura" in rec["justificacion"]


# ---------- desconexión (1 minuto de gracia; aquí se acorta) ----------
@pytest.fixture
def corta(monkeypatch):
    monkeypatch.setattr(config, "GRACIA_DESCONEXION_S", 0.2)


def test_si_vuelve_dentro_del_plazo_sigue_en_la_partida(corta):
    ctx = crear_contexto()
    (ana, ca), (beto, cb) = entrar(ctx, ("ana", "rojo"), ("beto", "verde"))
    p = ctx.lobby.partida_activa
    ctx.lobby.desconectado(ana)
    assert "jugador_ausente" in cb.tipos()
    nueva = ConexionFalsa(ctx)
    assert ctx.lobby.reconectar("ana", nueva) is ana
    assert ana.conexion is nueva and nueva.estado is EstadoConexion.EN_PARTIDA
    for tipo in ("partida_iniciada", "estado_partida", "turno_de"):
        assert tipo in nueva.tipos()
    assert nueva.ultimo("partida_iniciada")["reconexion"] is True and "jugador_reconectado" in cb.tipos()
    time.sleep(0.5)                                          # vence el plazo original: ya no debe eliminarla
    assert not p.terminada and not ana.eliminado


def test_si_no_vuelve_la_partida_sigue_sin_el_y_le_pasa_el_turno(corta):
    ctx = crear_contexto()
    (ana, ca), (beto, cb), (carla, cc) = entrar(ctx, ("ana", "rojo"), ("beto", "verde"), ("carla", "azul"))
    p = ctx.lobby.partida_activa
    p.dados = DadosFijos((6, 6), (1, 1), (2, 2))             # Ana empieza; Beto y Carla pierden la tirada
    p.lanzar_dados(ana)
    p.lanzar_dados(beto)
    p.lanzar_dados(carla)
    assert p.turnos.turno_actual is ana
    ctx.lobby.desconectado(ana)                              # se cae en su turno: la partida la espera
    assert p.turnos.turno_actual is ana
    time.sleep(0.5)
    assert ana.eliminado and not p.terminada
    assert "jugador_eliminado" in cb.tipos()
    assert p.turnos.turno_actual is beto                     # ya no la espera: sigue el siguiente


def test_si_eran_dos_y_uno_no_vuelve_gana_el_que_queda(corta):
    ctx = crear_contexto()
    (ana, ca), (beto, cb) = entrar(ctx, ("ana", "rojo"), ("beto", "verde"))
    p = ctx.lobby.partida_activa
    ctx.lobby.desconectado(ana)
    assert not p.terminada                                   # durante el plazo todavía no se decide nada
    time.sleep(0.5)
    assert p.terminada and cb.ultimo("partida_terminada")["ganador"] == "beto"
    assert not ctx.lobby.partida_en_curso and cb.estado is EstadoConexion.AUTENTICADO
    assert ctx.estadisticas.ranking(5)[0]["nombre"] == "beto"
    assert ctx.lobby.reconectar("ana", ConexionFalsa(ctx)) is None     # ya no hay a dónde volver
