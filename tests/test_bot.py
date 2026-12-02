"""El bot se prueba sin red: se le inyecta un WebSocket falso y se revisa qué envía."""
import json

import bot_parques
from bot_parques import BotJugador


class WSFalso:
    def __init__(self):
        self.enviados = []

    def send(self, texto):
        self.enviados.append(json.loads(texto))

    def tipos(self):
        return [m["tipo"] for m in self.enviados]


def crear(**kw):
    bot = BotJugador("ws://x/ws", "Bot1", pausa=(0, 0), silencioso=True, **kw)
    bot.ws = WSFalso()
    return bot


def msg(tipo, **datos):
    return {"tipo": tipo, "datos": datos}


def test_lanza_dados_solo_en_su_turno():
    bot = crear()
    bot.atender(msg("turno_de", nombre="otra", intentos_carcel=None))
    assert bot.ws.enviados == []
    bot.atender(msg("turno_de", nombre="Bot1", intentos_carcel=None))
    assert bot.ws.tipos() == ["lanzar_dados"]


def test_sigue_la_recomendacion_del_servidor():
    bot = crear()
    bot.atender(msg("opciones", lista=[{"opcion_id": 1, "tipo": "AVANZAR"}, {"opcion_id": 2, "tipo": "AVANZAR"}]))
    assert bot.ws.tipos() == ["pedir_recomendacion"]
    bot.atender(msg("recomendacion", opcion_id=2, justificacion="porque sí"))
    assert bot.ws.enviados[-1]["tipo"] == "mover" and bot.ws.enviados[-1]["datos"] == {"opcion_id": 2}


def test_si_falla_la_recomendacion_usa_la_regla_local():
    bot = crear()
    bot.atender(msg("opciones", lista=[
        {"opcion_id": 1, "tipo": "AVANZAR", "captura": False},
        {"opcion_id": 2, "tipo": "AVANZAR", "captura": True},
    ]))
    bot.atender(msg("error", codigo="INTERNO", mensaje="x"))
    assert bot.ws.enviados[-1]["datos"] == {"opcion_id": 2}


def test_lobby_elige_color_libre_y_luego_confirma_una_sola_vez():
    bot = crear()
    lobby = [{"nombre": "ana", "color": "rojo", "listo": False}, {"nombre": "Bot1", "color": None, "listo": False}]
    bot.atender(msg("lobby_estado", jugadores=lobby))
    bot.atender(msg("lobby_estado", jugadores=lobby))            # un mensaje repetido no duplica el pedido
    pedidos = [m for m in bot.ws.enviados if m["tipo"] == "elegir_color"]
    assert len(pedidos) == 1 and pedidos[0]["datos"]["color"] != "rojo"

    lobby[1]["color"] = pedidos[0]["datos"]["color"]
    bot.atender(msg("lobby_estado", jugadores=lobby))
    bot.atender(msg("lobby_estado", jugadores=lobby))
    assert bot.ws.tipos().count("listo") == 1


def test_color_ocupado_prueba_otro():
    bot = crear()
    lobby = [{"nombre": "Bot1", "color": None, "listo": False}]
    bot.atender(msg("lobby_estado", jugadores=lobby))
    primero = bot.ws.enviados[-1]["datos"]["color"]
    bot.atender(msg("error", codigo="COLOR_OCUPADO", mensaje="x"))
    assert bot.ws.enviados[-1]["tipo"] == "elegir_color"
    assert bot.ws.enviados[-1]["datos"]["color"] != primero


def test_responde_la_sincronizacion_con_el_mismo_t_servidor():
    bot = crear()
    bot.atender(msg("sync_solicitud", t_servidor=123.5))
    env = bot.ws.enviados[-1]
    assert env["tipo"] == "sync_respuesta" and env["datos"]["t_servidor"] == 123.5


def test_chat_solo_responde_si_lo_mencionan_y_respeta_el_limite():
    bot = crear()
    bot.atender(msg("chat", de="ana", texto="hola a todos"))
    assert bot.ws.enviados == []
    bot.atender(msg("chat", de="ana", texto="Bot1, ¿cómo vas?"))
    bot.atender(msg("chat", de="ana", texto="Bot1, ¿me oyes?"))   # dentro de los 3 s: no responde
    assert bot.ws.tipos() == ["chat"]


def test_al_terminar_vuelve_al_lobby_solo_si_se_pidio_repetir():
    bot = crear(repetir=True)
    bot.atender(msg("partida_terminada", ganador="ana", clasificacion=[]))
    assert bot.ws.tipos() == ["unirse_lobby"] and bot.activo

    otro = crear()
    otro.atender(msg("partida_terminada", ganador="ana", clasificacion=[]))
    assert otro.ws.enviados == [] and not otro.activo


def test_si_hay_partida_en_curso_reintenta_unirse():
    bot = crear()
    bot.atender(msg("error", codigo="PARTIDA_EN_CURSO", mensaje="x"))
    import time
    time.sleep(3.3)
    assert bot.ws.tipos() == ["unirse_lobby"]
