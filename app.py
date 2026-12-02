"""Punto de entrada: Flask sirve el cliente web y el WebSocket del juego en la ruta /ws."""
import logging

from flask import Flask, send_from_directory
from flask_sock import Sock

from parques.cliente_handler import ClienteHandler
from parques.contexto import crear_contexto

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

app = Flask(__name__, static_folder="static")
# Un ping cada 25 s mantiene viva la conexión a través del proxy de la nube y permite detectar clientes caídos
# (necesario para que el plazo de reconexión de 1 minuto empiece a contar cuando alguien pierde la conexión).
app.config["SOCK_SERVER_OPTIONS"] = {"ping_interval": 25}
sock = Sock(app)
ctx = crear_contexto()  # el estado vive en memoria: ejecutar con UN solo proceso (worker)


@app.route("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


@app.route("/salud")
def salud():
    """Para comprobar que el servidor está despierto (útil antes de la sustentación)."""
    return {"estado": "ok"}


@sock.route("/ws")
def ruta_ws(ws):
    ClienteHandler(ws, ctx).run()  # corre en el hilo de esta conexión


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, threaded=True)
