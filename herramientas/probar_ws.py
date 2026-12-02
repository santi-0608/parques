"""Prueba de humo contra un servidor en marcha: dos jugadores entran, eligen color y empiezan.

Uso:  python herramientas/probar_ws.py [ws://localhost:5000/ws]
Este script es también el punto de partida para el bot (mismo protocolo, cliente WebSocket).
"""
import json
import sys

from simple_websocket import Client

URL = sys.argv[1] if len(sys.argv) > 1 else "ws://localhost:5000/ws"


def enviar(ws, tipo, datos=None, id=1):
    ws.send(json.dumps({"tipo": tipo, "id": id, "datos": datos or {}}))


def leer_hasta(ws, tipo, intentos=20):
    for _ in range(intentos):
        msg = json.loads(ws.receive(timeout=5))
        print("  ←", msg["tipo"], json.dumps(msg["datos"], ensure_ascii=False)[:110])
        if msg["tipo"] == tipo:
            return msg
    raise RuntimeError(f"No llegó '{tipo}'")


def entrar(nombre, color):
    ws = Client.connect(URL)
    enviar(ws, "registrar", {"nombre": nombre, "clave": "1234"})
    leer_hasta(ws, "ok")
    enviar(ws, "login", {"nombre": nombre, "clave": "1234"})
    leer_hasta(ws, "ok")
    enviar(ws, "unirse_lobby")
    leer_hasta(ws, "ok")
    enviar(ws, "elegir_color", {"color": color})
    leer_hasta(ws, "ok")
    return ws


if __name__ == "__main__":
    import random
    sufijo = random.randint(1000, 9999)
    print("Jugador 1"); a = entrar(f"ana{sufijo}", "rojo")
    print("Jugador 2"); b = entrar(f"beto{sufijo}", "verde")
    enviar(a, "listo"); enviar(b, "listo")
    print("Esperando inicio de partida...")
    leer_hasta(a, "partida_iniciada")
    leer_hasta(a, "turno_de")
    print("OK: la partida arrancó.")
