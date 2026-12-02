"""Manejador de una conexión WebSocket. Corre en su propio hilo (un hilo por cliente)."""
from __future__ import annotations

import logging
import threading

from simple_websocket import ConnectionClosed

from .modelos import EstadoConexion, Jugador
from .protocolo import Codigo, ErrorProtocolo, Mensaje, codificar, decodificar

log = logging.getLogger(__name__)

E = EstadoConexion
_AUTENTICADOS = {E.AUTENTICADO, E.EN_LOBBY, E.EN_PARTIDA}


class ClienteHandler:
    def __init__(self, ws, ctx):
        self.ws = ws
        self.ctx = ctx
        self.estado = E.CONECTADO
        self.jugador: Jugador | None = None
        self._lock_envio = threading.Lock()  # varios hilos pueden escribir al mismo socket
        # tipo de mensaje -> (función que lo atiende, estados en los que se permite)
        self._acciones = {
            "registrar": (self._registrar, {E.CONECTADO}),
            "login": (self._login, {E.CONECTADO}),
            "unirse_lobby": (self._unirse_lobby, {E.AUTENTICADO}),
            "elegir_color": (self._elegir_color, {E.EN_LOBBY}),
            "listo": (self._listo, {E.EN_LOBBY}),
            "salir_lobby": (self._salir_lobby, {E.EN_LOBBY}),
            "lanzar_dados": (self._lanzar_dados, {E.EN_PARTIDA}),
            "mover": (self._mover, {E.EN_PARTIDA}),
            "pedir_recomendacion": (self._pedir_recomendacion, {E.EN_PARTIDA}),
            "consultar_ranking": (self._consultar_ranking, {E.AUTENTICADO}),
            "consultar_probabilidad": (self._consultar_probabilidad, {E.AUTENTICADO}),
            "consultar_historial": (self._consultar_historial, {E.AUTENTICADO}),
            "sync_respuesta": (self._sync_respuesta, _AUTENTICADOS),
            "chat": (self._chat, _AUTENTICADOS),
        }

    # ---------- ciclo de vida ----------
    def run(self) -> None:
        try:
            while True:
                texto = self.ws.receive()
                if texto is None:
                    break
                self._atender(texto)
        except ConnectionClosed:
            pass
        finally:
            self._limpiar()

    def _limpiar(self) -> None:
        if self.jugador is not None:
            self.ctx.lobby.desconectado(self.jugador)
            with self.ctx.lock_sesiones:
                self.ctx.sesiones.discard(self.jugador.nombre)
        self.ctx.sincronizador.olvidar(self)

    def enviar(self, tipo: str, datos: dict | None = None, id: int | None = None) -> None:
        try:
            with self._lock_envio:
                self.ws.send(codificar(tipo, datos, id))
        except Exception:
            log.debug("No se pudo enviar '%s' (conexión cerrada)", tipo)

    # ---------- despacho ----------
    def _atender(self, texto: str) -> None:
        msg: Mensaje | None = None
        try:
            msg = decodificar(texto)
            accion = self._acciones.get(msg.tipo)
            if accion is None:
                raise ErrorProtocolo(Codigo.MENSAJE_MALFORMADO, f"Tipo de mensaje desconocido: {msg.tipo}")
            funcion, estados_permitidos = accion
            if self.estado not in estados_permitidos:
                raise ErrorProtocolo(Codigo.ESTADO_INVALIDO,
                                     f"'{msg.tipo}' no está permitido en el estado {self.estado.value}")
            funcion(msg)
        except ErrorProtocolo as e:
            self.enviar("error", {"codigo": e.codigo, "mensaje": e.mensaje}, msg.id if msg else None)
        except Exception:
            log.exception("Error inesperado atendiendo un mensaje")
            self.enviar("error", {"codigo": Codigo.INTERNO, "mensaje": "Error interno del servidor"},
                        msg.id if msg else None)

    @staticmethod
    def _campo(datos: dict, nombre: str, tipo):
        valor = datos.get(nombre)
        if isinstance(valor, bool) or not isinstance(valor, tipo):
            raise ErrorProtocolo(Codigo.MENSAJE_MALFORMADO, f"Falta o es inválido el campo '{nombre}'")
        return valor

    # ---------- cuenta ----------
    def _registrar(self, msg: Mensaje) -> None:
        self.ctx.auth.registrar(self._campo(msg.datos, "nombre", str), self._campo(msg.datos, "clave", str))
        self.enviar("ok", id=msg.id)

    def _login(self, msg: Mensaje) -> None:
        nombre = self._campo(msg.datos, "nombre", str).strip()
        self.ctx.auth.login(nombre, self._campo(msg.datos, "clave", str))
        with self.ctx.lock_sesiones:
            if nombre in self.ctx.sesiones:
                raise ErrorProtocolo(Codigo.USUARIO_YA_CONECTADO, "Ese usuario ya tiene una sesión abierta")
            self.ctx.sesiones.add(nombre)
        self.estado = E.AUTENTICADO
        self.enviar("ok", id=msg.id)
        # Si estaba jugando y se desconectó hace poco, vuelve a su partida (el lobby le reenvía el estado).
        self.jugador = self.ctx.lobby.reconectar(nombre, self) or Jugador(nombre=nombre, conexion=self)

    # ---------- lobby ----------
    def _unirse_lobby(self, msg: Mensaje) -> None:
        self.ctx.lobby.unirse(self.jugador)
        self.enviar("ok", id=msg.id)

    def _elegir_color(self, msg: Mensaje) -> None:
        self.ctx.lobby.elegir_color(self.jugador, self._campo(msg.datos, "color", str))
        self.enviar("ok", id=msg.id)

    def _listo(self, msg: Mensaje) -> None:
        self.ctx.lobby.listo(self.jugador)
        self.enviar("ok", id=msg.id)

    def _salir_lobby(self, msg: Mensaje) -> None:
        self.ctx.lobby.salir(self.jugador)
        self.enviar("ok", id=msg.id)

    # ---------- partida ----------
    def _lanzar_dados(self, msg: Mensaje) -> None:
        self.jugador.partida.lanzar_dados(self.jugador)

    def _mover(self, msg: Mensaje) -> None:
        self.jugador.partida.mover(self.jugador, self._campo(msg.datos, "opcion_id", int))

    def _pedir_recomendacion(self, msg: Mensaje) -> None:
        self.enviar("recomendacion", self.jugador.partida.recomendar(self.jugador), msg.id)

    # ---------- consultas ----------
    def _consultar_ranking(self, msg: Mensaje) -> None:
        limite = msg.datos.get("limite", 10)
        if isinstance(limite, bool) or not isinstance(limite, int) or not 1 <= limite <= 50:
            raise ErrorProtocolo(Codigo.MENSAJE_MALFORMADO, "'limite' debe ser un entero entre 1 y 50")
        self.enviar("ranking", {"jugadores": self.ctx.estadisticas.ranking(limite)}, msg.id)

    def _consultar_probabilidad(self, msg: Mensaje) -> None:
        nombre = self._campo(msg.datos, "nombre", str)
        self.enviar("probabilidad", self.ctx.estadisticas.probabilidad(nombre), msg.id)

    def _consultar_historial(self, msg: Mensaje) -> None:
        self.enviar("historial", {"partidas": self.ctx.estadisticas.historial(self.jugador.nombre)}, msg.id)

    # ---------- sincronización y chat ----------
    def _sync_respuesta(self, msg: Mensaje) -> None:
        for campo in ("t_cliente", "t_servidor"):
            if isinstance(msg.datos.get(campo), bool) or not isinstance(msg.datos.get(campo), (int, float)):
                raise ErrorProtocolo(Codigo.MENSAJE_MALFORMADO, f"Falta o es inválido el campo '{campo}'")
        self.ctx.sincronizador.registrar_respuesta(self, float(msg.datos["t_cliente"]),
                                                   float(msg.datos["t_servidor"]))

    def _chat(self, msg: Mensaje) -> None:
        texto = self._campo(msg.datos, "texto", str).strip()
        if not texto or len(texto) > 200:
            raise ErrorProtocolo(Codigo.MENSAJE_MALFORMADO, "El texto debe tener entre 1 y 200 caracteres")
        if self.jugador.partida is not None:
            destino = self.jugador.partida
        elif self.estado is E.EN_LOBBY:
            destino = self.ctx.lobby
        else:
            raise ErrorProtocolo(Codigo.ESTADO_INVALIDO, "Entra al lobby para chatear")
        destino.broadcast("chat", {"de": self.jugador.nombre, "texto": texto})
