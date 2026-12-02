#!/usr/bin/env python3
"""Bot jugador del Parqués (Nota 2 del enunciado).

Es un cliente WebSocket más: usa el mismo protocolo que el cliente web. Se registra, entra al lobby,
elige un color libre, se pone listo y juega siguiendo la jugada que le recomienda el servidor
(el mismo módulo de recomendación que ven los jugadores humanos). También conversa por el chat.

Uso:
    python bot_parques.py                               # contra ws://localhost:5000/ws
    python bot_parques.py --url wss://MI-APP.onrender.com/ws
    python bot_parques.py --cantidad 3 --repetir        # tres bots que juegan partida tras partida
"""
from __future__ import annotations

import argparse
import json
import random
import threading
import time

from simple_websocket import Client, ConnectionClosed

COLORES = ["rojo", "verde", "azul", "amarillo"]
RESPUESTAS = [
    "Estoy concentrado en la partida.",
    "Soy un bot, pero juego en serio.",
    "Interesante jugada. Ya veremos quién gana.",
    "¡Suerte con esos dados!",
]


class BotJugador:
    def __init__(self, url: str, nombre: str, clave: str = "bot-clave", pausa: tuple[float, float] = (0.7, 1.5),
                 repetir: bool = False, silencioso: bool = False):
        self.url, self.nombre, self.clave = url, nombre, clave
        self.pausa, self.repetir, self.silencioso = pausa, repetir, silencioso
        self.ws = None
        self._id = 0
        self.activo = True
        self.ultimo_chat = 0.0
        self._reiniciar_estado()

    def _reiniciar_estado(self) -> None:
        self.vetados: set[str] = set()      # colores que el servidor ya nos rechazó
        self.color_pedido: str | None = None
        self.pidio_listo = False
        self.ultimo_lobby: list[dict] = []
        self.opciones: list[dict] = []
        self.esperando_rec = False

    # ---------- utilidades ----------
    def log(self, texto: str) -> None:
        if not self.silencioso:
            print(f"[{self.nombre}] {texto}", flush=True)

    def enviar(self, tipo: str, datos: dict | None = None) -> int:
        self._id += 1
        self.ws.send(json.dumps({"tipo": tipo, "id": self._id, "datos": datos or {}}))
        return self._id

    def pensar(self) -> None:
        """Pausa breve para que los humanos alcancen a seguir la partida."""
        if self.pausa[1] > 0:
            time.sleep(random.uniform(*self.pausa))

    def decir(self, texto: str) -> None:
        if time.time() - self.ultimo_chat < 3:   # evita inundar el chat
            return
        self.ultimo_chat = time.time()
        self.enviar("chat", {"texto": texto[:200]})

    # ---------- conexión ----------
    def conectar(self) -> None:
        self.ws = Client.connect(self.url)
        for tipo in ("registrar", "login"):
            m = self._llamar(tipo, {"nombre": self.nombre, "clave": self.clave})
            if m["tipo"] == "error" and not (tipo == "registrar" and m["datos"]["codigo"] == "USUARIO_EXISTE"):
                raise RuntimeError(m["datos"]["mensaje"])
        self.log("sesión iniciada")

    def _llamar(self, tipo: str, datos: dict) -> dict:
        """Envía y espera la respuesta con el mismo id (solo se usa antes del login)."""
        id_ = self.enviar(tipo, datos)
        while True:
            texto = self.ws.receive(timeout=30)
            if texto is None:
                raise TimeoutError(f"El servidor no respondió a '{tipo}'")
            m = json.loads(texto)
            if m.get("id") == id_:
                return m

    def jugar(self) -> None:
        self.conectar()
        self.enviar("unirse_lobby")
        try:
            while self.activo:
                texto = self.ws.receive(timeout=60)
                if texto is not None:
                    self.atender(json.loads(texto))
        except ConnectionClosed:
            self.log("conexión cerrada por el servidor")
        finally:
            try:
                self.ws.close()
            except Exception:
                pass

    # ---------- reacción a los mensajes ----------
    def atender(self, m: dict) -> None:
        tipo, d = m["tipo"], m.get("datos", {})

        if tipo == "error":
            self._atender_error(d)
        elif tipo == "lobby_estado":
            self.ultimo_lobby = d["jugadores"]
            self._gestionar_lobby()
        elif tipo == "partida_iniciada":
            self.log("la partida comenzó")
            self.decir("¡Hola! Soy un bot. Que gane el mejor.")
        elif tipo == "turno_de" and d["nombre"] == self.nombre:
            self.opciones = []
            self.pensar()
            self.enviar("lanzar_dados")
        elif tipo == "opciones":
            self.opciones = d["lista"]
            self.esperando_rec = True
            self.pensar()
            self.enviar("pedir_recomendacion")    # reutiliza el módulo de recomendación del servidor
        elif tipo == "recomendacion":
            self.esperando_rec = False
            self.log(f"juego la opción {d['opcion_id']}: {d['justificacion']}")
            self._mover(d["opcion_id"])
        elif tipo == "captura":
            self._comentar_captura(d)
        elif tipo == "chat":
            if d["de"] != self.nombre and self.nombre.lower() in d["texto"].lower():
                self.decir(random.choice(RESPUESTAS))
        elif tipo == "sync_solicitud":            # ronda Berkeley: responder con la hora local
            self.enviar("sync_respuesta", {"t_cliente": time.time() * 1000, "t_servidor": d["t_servidor"]})
        elif tipo == "sync_ajuste":
            self.log(f"ajuste de reloj: {d['ajuste_ms']} ms")
        elif tipo == "partida_terminada":
            self._al_terminar(d)

    def _mover(self, opcion_id: int) -> None:
        self.opciones = []
        self.enviar("mover", {"opcion_id": opcion_id})

    def _atender_error(self, d: dict) -> None:
        if d["codigo"] == "COLOR_OCUPADO" and self.color_pedido:
            self.vetados.add(self.color_pedido)
            self.color_pedido = None
            self._gestionar_lobby()
        elif d["codigo"] == "PARTIDA_EN_CURSO":
            self.log("hay una partida en curso; reintento en unos segundos")
            threading.Timer(3.0, lambda: self.activo and self.enviar("unirse_lobby")).start()
        elif self.esperando_rec and self.opciones:
            # Si falla la recomendación, juega la mejor opción con una regla local simple.
            self.esperando_rec = False
            self._mover(self.elegir_local(self.opciones))
        elif d["codigo"] != "ESTADO_INVALIDO":
            self.log(f"aviso del servidor: {d['mensaje']}")

    @staticmethod
    def elegir_local(opciones: list[dict]) -> int:
        return max(opciones, key=lambda o: (o.get("captura", False), o["tipo"] == "SALIR_CARCEL",
                                            o.get("seguro", False)))["opcion_id"]

    def _gestionar_lobby(self) -> None:
        mio = next((j for j in self.ultimo_lobby if j["nombre"] == self.nombre), None)
        if mio is None:
            return
        if mio["color"] is None:
            if self.color_pedido is not None:
                return    # ya pedimos uno y esperamos la confirmación
            ocupados = {j["color"] for j in self.ultimo_lobby if j["color"]} | self.vetados
            libres = [c for c in COLORES if c not in ocupados]
            if libres:
                self.color_pedido = random.choice(libres)
                self.pidio_listo = False
                self.enviar("elegir_color", {"color": self.color_pedido})
        elif not mio["listo"] and not self.pidio_listo:
            self.pidio_listo = True
            self.enviar("listo")
            self.log(f"listo con el color {mio['color']}")

    def _comentar_captura(self, d: dict) -> None:
        victima = d["capturada"]["jugador"]
        if d["captor"] == self.nombre:
            self.decir(f"¡Te atrapé, {victima}!")
        elif victima == self.nombre:
            self.decir(f"Buena jugada, {d['captor']}. Me la cobro después.")

    def _al_terminar(self, d: dict) -> None:
        self.log("ganó " + (d["ganador"] or "nadie"))
        if self.repetir:
            self._reiniciar_estado()
            self.pensar()
            self.enviar("unirse_lobby")
        else:
            self.activo = False


def _correr(bot: BotJugador) -> None:
    try:
        bot.jugar()
    except Exception as e:   # un bot caído no debe tumbar a los demás
        print(f"[{bot.nombre}] terminó: {e}", flush=True)


def main() -> None:
    p = argparse.ArgumentParser(description="Bot jugador de Parqués")
    p.add_argument("--url", default="ws://localhost:5000/ws", help="URL del WebSocket del servidor")
    p.add_argument("--nombre", default="Bot-Parques", help="nombre de usuario (3 a 20 caracteres)")
    p.add_argument("--clave", default="bot-clave")
    p.add_argument("--cantidad", type=int, default=1, help="cuántos bots lanzar (se numeran 1, 2, ...)")
    p.add_argument("--pausa", type=float, default=1.0, help="segundos promedio entre jugadas (0 = sin pausa)")
    p.add_argument("--repetir", action="store_true", help="volver al lobby al terminar cada partida")
    a = p.parse_args()

    bots = [BotJugador(a.url, f"{a.nombre}{i + 1}" if a.cantidad > 1 else a.nombre, a.clave,
                       (0.5 * a.pausa, 1.5 * a.pausa), a.repetir) for i in range(a.cantidad)]
    hilos = [threading.Thread(target=_correr, args=(b,), daemon=True) for b in bots]
    for h in hilos:
        h.start()
    try:
        while any(h.is_alive() for h in hilos):
            time.sleep(0.5)
    except KeyboardInterrupt:
        for b in bots:
            b.activo = False


if __name__ == "__main__":
    main()
