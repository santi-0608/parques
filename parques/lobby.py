"""Sala de espera: cupos, colores únicos y bloqueo mientras hay una partida en curso.

Cuando todos confirman, el lobby corre una ronda de sincronización Berkeley: solo empiezan los jugadores que
responden dentro del plazo, lo que garantiza que están conectados al mismo tiempo.
"""
from __future__ import annotations

import threading

from . import config
from .modelos import Color, EstadoConexion, Jugador
from .partida import Partida
from .protocolo import Codigo, ErrorProtocolo


class Lobby:
    def __init__(self, ctx):
        self.ctx = ctx
        self._lock = threading.RLock()
        self._jugadores: list[Jugador] = []
        self._iniciando = False               # hay una ronda de sincronización en marcha
        self.partida_activa: Partida | None = None

    @property
    def partida_en_curso(self) -> bool:
        return self._iniciando or (self.partida_activa is not None and not self.partida_activa.terminada)

    def broadcast(self, tipo: str, datos: dict | None = None) -> None:
        with self._lock:
            destinatarios = list(self._jugadores)
        for j in destinatarios:
            j.enviar(tipo, datos)

    def _emitir_estado(self) -> None:
        with self._lock:
            datos = {
                "jugadores": [{"nombre": j.nombre, "color": j.color.value if j.color else None,
                               "listo": j.listo} for j in self._jugadores],
                "cupos_libres": config.MAX_JUGADORES - len(self._jugadores),
                "partida_en_curso": self.partida_en_curso,
            }
        self.broadcast("lobby_estado", datos)

    def _sacar(self, jugador: Jugador) -> None:
        if jugador in self._jugadores:
            self._jugadores.remove(jugador)
        jugador.color = None
        jugador.listo = False

    # ---------- acciones ----------
    def unirse(self, jugador: Jugador) -> None:
        with self._lock:
            if self.partida_en_curso:
                raise ErrorProtocolo(Codigo.PARTIDA_EN_CURSO, "Hay una partida en curso; espera a que termine")
            if jugador in self._jugadores:
                return
            if len(self._jugadores) >= config.MAX_JUGADORES:
                raise ErrorProtocolo(Codigo.LOBBY_LLENO, "El lobby ya tiene 4 jugadores")
            jugador.color = None
            jugador.listo = False
            self._jugadores.append(jugador)
            jugador.conexion.estado = EstadoConexion.EN_LOBBY
        self._emitir_estado()

    def elegir_color(self, jugador: Jugador, color: str) -> None:
        try:
            nuevo = Color(color)
        except ValueError:
            raise ErrorProtocolo(Codigo.COLOR_INVALIDO, "Colores válidos: rojo, verde, azul, amarillo")
        with self._lock:
            if self._iniciando:
                raise ErrorProtocolo(Codigo.FASE_INVALIDA, "La partida está por comenzar")
            if any(j.color is nuevo for j in self._jugadores if j is not jugador):
                raise ErrorProtocolo(Codigo.COLOR_OCUPADO, "Otro jugador ya eligió ese color")
            jugador.color = nuevo
            jugador.listo = False  # cambiar de color obliga a confirmar de nuevo
        self._emitir_estado()

    def listo(self, jugador: Jugador) -> None:
        with self._lock:
            if self._iniciando:
                raise ErrorProtocolo(Codigo.FASE_INVALIDA, "La partida está por comenzar")
            if jugador.color is None:
                raise ErrorProtocolo(Codigo.COLOR_REQUERIDO, "Elige un color antes de confirmar")
            jugador.listo = True
            self._emitir_estado()
            if config.MIN_JUGADORES <= len(self._jugadores) <= config.MAX_JUGADORES \
                    and all(j.listo for j in self._jugadores):
                self._sincronizar_y_comenzar()

    def salir(self, jugador: Jugador) -> None:
        with self._lock:
            self._sacar(jugador)
            if jugador.conexion is not None:
                jugador.conexion.estado = EstadoConexion.AUTENTICADO
        self._emitir_estado()

    def desconectado(self, jugador: Jugador) -> None:
        """Se llama cuando se cae la conexión de un jugador, esté donde esté."""
        with self._lock:
            en_lobby = jugador in self._jugadores
            if en_lobby:
                self._sacar(jugador)
        if en_lobby:
            self._emitir_estado()
        elif jugador.partida is not None:
            jugador.partida.jugador_desconectado(jugador)

    def reconectar(self, nombre: str, conexion) -> Jugador | None:
        """Si `nombre` estaba jugando y se desconectó hace poco, lo devuelve a su partida."""
        partida = self.partida_activa
        if partida is None or partida.terminada:
            return None
        jugador = partida.buscar_ausente(nombre)
        if jugador is None:
            return None
        partida.jugador_reconectado(jugador, conexion)
        return jugador if jugador.conexion is conexion else None

    # ---------- inicio de partida ----------
    def _sincronizar_y_comenzar(self) -> None:
        self._iniciando = True   # bloquea nuevos ingresos mientras se comprueba la conexión de todos
        self.ctx.sincronizador.iniciar_ronda([j.conexion for j in self._jugadores],
                                             al_cerrar=self._tras_sincronizacion)

    def _tras_sincronizacion(self, respondieron: set) -> None:
        with self._lock:
            participantes = [j for j in self._jugadores if j.conexion in respondieron]
            for j in [j for j in self._jugadores if j not in participantes]:
                self._sacar(j)
                if j.conexion is not None:
                    j.conexion.estado = EstadoConexion.AUTENTICADO
                j.enviar("sync_fallida", {"salio": True,
                                          "mensaje": "No respondiste a la sincronización de relojes; vuelve a unirte"})
            if len(participantes) < config.MIN_JUGADORES:
                for j in participantes:
                    j.listo = False
                    j.enviar("sync_fallida", {"salio": False,
                                              "mensaje": "No hay suficientes jugadores conectados; confirma de nuevo"})
                self._iniciando = False
                self._emitir_estado()
                return
            self._jugadores.clear()   # el lobby queda cerrado mientras dure la partida
            self.partida_activa = Partida(participantes, self.ctx, al_terminar=self._partida_terminada)
            self._iniciando = False
            self.partida_activa.iniciar()

    def _partida_terminada(self, partida: Partida) -> None:
        for j in partida.jugadores:
            j.color = None
            j.listo = False
            if j.conexion is not None:
                j.conexion.estado = EstadoConexion.AUTENTICADO
        with self._lock:
            if self.partida_activa is partida:
                self.partida_activa = None
