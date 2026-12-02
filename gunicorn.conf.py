"""Configuración de gunicorn para Render (plan gratuito: una sola instancia y poca CPU)."""
import os

bind = f"0.0.0.0:{os.environ.get('PORT', '5000')}"   # Render define PORT
worker_class = "gthread"
workers = 1        # El estado de las partidas vive en memoria: NO subir este número.
threads = 32       # Un hilo por conexión WebSocket abierta (jugadores, bots y pestañas).
timeout = 120
graceful_timeout = 20
loglevel = os.environ.get("LOG_LEVEL", "info")
# No se usa preload_app: el pool de conexiones y los temporizadores deben crearse DESPUÉS del fork.
