"""Una partida en curso: fases, turnos, dados, movimientos, desconexiones y fin. Toda la lógica vive en el servidor."""
from __future__ import annotations

import logging
import threading
from enum import Enum
from typing import Callable

from . import config
from .dados import Dados
from .gestor_turnos import GestorTurnos
from .modelos import EstadoConexion, Jugador
from .protocolo import Codigo, ErrorProtocolo
from .tablero import Tablero

log = logging.getLogger(__name__)


class Fase(Enum):
    TIRADA_INICIAL = "TIRADA_INICIAL"
    ESPERANDO_LANZAMIENTO = "ESPERANDO_LANZAMIENTO"
    ESPERANDO_JUGADA = "ESPERANDO_JUGADA"
    TERMINADA = "TERMINADA"


class Partida:
    def __init__(self, jugadores: list[Jugador], ctx, al_terminar: Callable[["Partida"], None] | None = None,
                 dados: Dados | None = None, gracia_s: float | None = None):
        self.jugadores = list(jugadores)
        self.ctx = ctx
        self.al_terminar = al_terminar
        self.dados = dados or Dados()
        self.gracia_s = config.GRACIA_DESCONEXION_S if gracia_s is None else gracia_s
        self.tablero = Tablero(self.jugadores)
        self.turnos: GestorTurnos | None = None
        self.fase = Fase.TIRADA_INICIAL
        self._lock = threading.RLock()  # una acción a la vez por partida
        self._ausentes: dict[Jugador, threading.Timer] = {}   # desconectados que aún pueden volver
        self._candidatos: list[Jugador] = []
        self._cola_inicial: list[Jugador] = []
        self._tiradas: dict[str, int] = {}
        self._opciones: dict[int, dict] = {}
        self._intentos_carcel: int | None = None
        self._ultimos_dados: tuple[int, int] = (0, 0)

    # ---------- utilidades ----------
    @property
    def terminada(self) -> bool:
        return self.fase is Fase.TERMINADA

    def broadcast(self, tipo: str, datos: dict | None = None) -> None:
        for j in self.jugadores:
            j.enviar(tipo, datos)

    def estado(self) -> dict:
        turno = self.turnos.turno_actual.nombre if self.turnos else None
        return {"turno": turno, "jugadores": [j.a_dict() for j in self.jugadores]}

    def _broadcast_estado(self) -> None:
        self.broadcast("estado_partida", self.estado())

    def _exigir_turno(self, jugador: Jugador) -> None:
        if self.turnos is None or not self.turnos.es_su_turno(jugador):
            raise ErrorProtocolo(Codigo.NO_ES_TU_TURNO, "Espera tu turno")

    def _datos_inicio(self) -> dict:
        return {"jugadores": [{"nombre": j.nombre, "color": j.color.value} for j in self.jugadores],
                "tablero": self.tablero.info()}

    # ---------- inicio ----------
    def iniciar(self) -> None:
        """Arranca la partida. El lobby ya comprobó (con la ronda Berkeley) que todos están conectados."""
        with self._lock:
            for j in self.jugadores:
                j.partida = self
                j.pares_seguidos = 0
                if j.conexion is not None:
                    j.conexion.estado = EstadoConexion.EN_PARTIDA
            self.broadcast("partida_iniciada", self._datos_inicio())
            self._iniciar_tirada_inicial(self.jugadores)

    def _iniciar_tirada_inicial(self, candidatos: list[Jugador]) -> None:
        self._candidatos = list(candidatos)
        self._cola_inicial = list(candidatos)
        self._tiradas = {}
        self._pedir_tirada_inicial()

    def _pedir_tirada_inicial(self) -> None:
        self.broadcast("turno_de", {"nombre": self._cola_inicial[0].nombre, "intentos_carcel": None,
                                    "tirada_inicial": True})

    # ---------- acciones de los jugadores ----------
    def lanzar_dados(self, jugador: Jugador) -> None:
        with self._lock:
            if self.fase is Fase.TIRADA_INICIAL:
                self._lanzar_inicial(jugador)
            elif self.fase is Fase.ESPERANDO_LANZAMIENTO:
                self._exigir_turno(jugador)
                self._lanzar_turno(jugador)
            elif self.fase is Fase.TERMINADA:
                raise ErrorProtocolo(Codigo.FASE_INVALIDA, "La partida ya terminó")
            else:
                raise ErrorProtocolo(Codigo.FASE_INVALIDA, "Primero debes elegir una jugada")

    def mover(self, jugador: Jugador, opcion_id: int) -> None:
        with self._lock:
            if self.fase is not Fase.ESPERANDO_JUGADA:
                raise ErrorProtocolo(Codigo.FASE_INVALIDA, "Ahora no debes mover")
            self._exigir_turno(jugador)
            opcion = self._opciones.get(opcion_id)
            if opcion is None:
                raise ErrorProtocolo(Codigo.OPCION_INVALIDA, "Esa opción no existe")

            resultado = self.tablero.aplicar(jugador, opcion)
            self._opciones = {}
            self.broadcast("movimiento", {"nombre": jugador.nombre, "ficha": opcion["ficha"],
                                          "desde": resultado["desde"], "hasta": resultado["hasta"],
                                          "estado": resultado["estado"]})
            for captura in resultado["capturas"]:
                self.broadcast("captura", {"captor": jugador.nombre, "capturada": captura})
            self._broadcast_estado()
            self._despues_de_jugada(jugador, self._ultimos_dados[0] == self._ultimos_dados[1])

    def recomendar(self, jugador: Jugador) -> dict:
        with self._lock:
            if self.fase is not Fase.ESPERANDO_JUGADA:
                raise ErrorProtocolo(Codigo.FASE_INVALIDA, "No hay jugadas que recomendar ahora")
            self._exigir_turno(jugador)
            rec = self.ctx.recomendador.mejor_jugada(self.estado(), list(self._opciones.values()))
            return {"opcion_id": rec.opcion_id, "justificacion": rec.justificacion}

    # ---------- desconexión y reconexión ----------
    def buscar_ausente(self, nombre: str) -> Jugador | None:
        with self._lock:
            return next((j for j in self._ausentes if j.nombre == nombre), None)

    def jugador_desconectado(self, jugador: Jugador) -> None:
        """Se le da un plazo (gracia_s) para volver; si no vuelve, la partida sigue sin él."""
        with self._lock:
            jugador.conexion = None
            if self.terminada or jugador.eliminado or jugador in self._ausentes:
                return
            temporizador = threading.Timer(self.gracia_s, self._expirar_gracia, args=(jugador,))
            temporizador.daemon = True
            self._ausentes[jugador] = temporizador
            temporizador.start()
            self.broadcast("jugador_ausente", {"nombre": jugador.nombre, "segundos": self.gracia_s})

    def jugador_reconectado(self, jugador: Jugador, conexion) -> None:
        """El jugador volvió a iniciar sesión dentro del plazo: se le reenvía el estado de la partida."""
        with self._lock:
            temporizador = self._ausentes.pop(jugador, None)
            if temporizador is None or self.terminada:
                return
            temporizador.cancel()
            jugador.conexion = conexion
            conexion.jugador = jugador
            conexion.estado = EstadoConexion.EN_PARTIDA
            jugador.enviar("partida_iniciada", {**self._datos_inicio(), "reconexion": True})
            jugador.enviar("estado_partida", self.estado())
            self.broadcast("jugador_reconectado", {"nombre": jugador.nombre})
            if self.fase is Fase.TIRADA_INICIAL and self._cola_inicial:
                jugador.enviar("turno_de", {"nombre": self._cola_inicial[0].nombre, "intentos_carcel": None,
                                            "tirada_inicial": True})
            elif self.turnos is not None:
                actual = self.turnos.turno_actual
                jugador.enviar("turno_de", {"nombre": actual.nombre, "intentos_carcel": self._intentos_carcel})
                if self.fase is Fase.ESPERANDO_JUGADA and actual is jugador:
                    jugador.enviar("opciones", {"lista": list(self._opciones.values())})

    def _expirar_gracia(self, jugador: Jugador) -> None:
        with self._lock:
            if self.terminada or self._ausentes.pop(jugador, None) is None or jugador.conexion is not None:
                return
            self._eliminar(jugador)

    def _eliminar(self, jugador: Jugador) -> None:
        jugador.eliminado = True
        jugador.partida = None
        for ficha in jugador.fichas:
            ficha.enviar_a_carcel()   # sus fichas salen del tablero: ya no bloquean ni capturan a nadie
        self.broadcast("jugador_eliminado", {"nombre": jugador.nombre, "motivo": "desconexion"})
        restantes = [j for j in self.jugadores if not j.eliminado]
        if len(restantes) < 2:
            self._terminar(restantes[0] if restantes else None, motivo="abandono")
            return
        self._broadcast_estado()
        if self.fase is Fase.TIRADA_INICIAL:
            le_tocaba = bool(self._cola_inicial) and self._cola_inicial[0] is jugador
            self._cola_inicial = [j for j in self._cola_inicial if j is not jugador]
            self._candidatos = [j for j in self._candidatos if j is not jugador]
            self._tiradas.pop(jugador.nombre, None)
            if not self._cola_inicial:
                self._resolver_tirada_inicial()
            elif le_tocaba:
                self._pedir_tirada_inicial()
        elif self.turnos is not None and self.turnos.es_su_turno(jugador):
            self._pasar_turno()

    # ---------- tirada inicial ----------
    def _lanzar_inicial(self, jugador: Jugador) -> None:
        if not self._cola_inicial or self._cola_inicial[0] is not jugador:
            raise ErrorProtocolo(Codigo.NO_ES_TU_TURNO, "Espera tu turno")
        d1, d2 = self.dados.lanzar()
        self._tiradas[jugador.nombre] = d1 + d2
        self.broadcast("tirada_inicial", {"nombre": jugador.nombre, "dado1": d1, "dado2": d2, "total": d1 + d2})
        self._cola_inicial.pop(0)
        if self._cola_inicial:
            self._pedir_tirada_inicial()
        else:
            self._resolver_tirada_inicial()

    def _resolver_tirada_inicial(self) -> None:
        mayor = max(self._tiradas.values())
        empatados = [j for j in self._candidatos if self._tiradas[j.nombre] == mayor]
        if len(empatados) == 1:
            self._empezar_juego(empatados[0])
        else:
            self._iniciar_tirada_inicial(empatados)  # solo repiten los empatados

    def _empezar_juego(self, primero: Jugador) -> None:
        self.turnos = GestorTurnos(self.jugadores, primero)
        self._broadcast_estado()
        self._iniciar_turno(primero)

    # ---------- turnos ----------
    def _iniciar_turno(self, jugador: Jugador) -> None:
        jugador.pares_seguidos = 0
        # Con todas las fichas en la cárcel, el jugador tiene 3 intentos para sacar pares.
        self._intentos_carcel = 3 if jugador.todas_en_carcel() else None
        self._anunciar_turno(jugador)

    def _anunciar_turno(self, jugador: Jugador) -> None:
        self.fase = Fase.ESPERANDO_LANZAMIENTO
        self._opciones = {}
        self.broadcast("turno_de", {"nombre": jugador.nombre, "intentos_carcel": self._intentos_carcel})

    def _pasar_turno(self) -> None:
        siguiente = self.turnos.pasar_turno(omitir=lambda j: j.eliminado)
        self._iniciar_turno(siguiente)

    def _lanzar_turno(self, jugador: Jugador) -> None:
        d1, d2 = self.dados.lanzar()
        self._ultimos_dados = (d1, d2)
        par = d1 == d2
        jugador.pares_seguidos = jugador.pares_seguidos + 1 if par else 0
        self.broadcast("dados_resultado", {"nombre": jugador.nombre, "dado1": d1, "dado2": d2,
                                           "par": par, "pares_seguidos": jugador.pares_seguidos})
        if jugador.pares_seguidos >= 3:
            opciones = self.tablero.opciones_premio(jugador)
        else:
            opciones = self.tablero.movimientos_validos(jugador, d1, d2)

        if not opciones:
            self._sin_jugada(jugador, par)
            return
        self._opciones = {o["opcion_id"]: o for o in opciones}
        self.fase = Fase.ESPERANDO_JUGADA
        jugador.enviar("opciones", {"lista": opciones})

    def _tercer_par(self, jugador: Jugador) -> None:
        """El movimiento del tercer par se pierde (solo vale el premio) pero el turno NO pasa."""
        jugador.pares_seguidos = 0
        self._intentos_carcel = None
        self._anunciar_turno(jugador)

    def _sin_jugada(self, jugador: Jugador, par: bool) -> None:
        if jugador.pares_seguidos >= 3:
            self._tercer_par(jugador)
            return
        if self._intentos_carcel is not None:
            self._intentos_carcel -= 1
            if self._intentos_carcel > 0:
                self._anunciar_turno(jugador)  # le quedan intentos
                return
        if par:
            self._anunciar_turno(jugador)      # un par siempre da otro lanzamiento
        else:
            self._pasar_turno()

    def _despues_de_jugada(self, jugador: Jugador, par: bool) -> None:
        if jugador.todas_en_meta():
            self._terminar(jugador)
        elif jugador.pares_seguidos >= 3:
            self._tercer_par(jugador)
        elif par:
            self._intentos_carcel = None
            self._anunciar_turno(jugador)
        else:
            self._pasar_turno()

    # ---------- fin ----------
    def _terminar(self, ganador: Jugador | None, motivo: str = "meta") -> None:
        self.fase = Fase.TERMINADA
        for temporizador in self._ausentes.values():
            temporizador.cancel()
        self._ausentes.clear()
        clasificacion = sorted(
            ({"nombre": j.nombre, "fichas_en_meta": j.fichas_en_meta()} for j in self.jugadores),
            key=lambda c: -c["fichas_en_meta"],
        )
        nombre_ganador = ganador.nombre if ganador else None
        self.broadcast("partida_terminada", {"ganador": nombre_ganador, "clasificacion": clasificacion})
        try:
            self.ctx.repositorio.guardar_partida({
                "ganador": nombre_ganador,
                "jugadores": [j.nombre for j in self.jugadores],
                "motivo": motivo,
            })
        except Exception:
            log.exception("No se pudo guardar la partida")
        for j in self.jugadores:
            j.partida = None
        if self.al_terminar:
            self.al_terminar(self)
