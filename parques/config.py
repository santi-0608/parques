"""Configuración del servidor. Todo se puede sobrescribir con variables de entorno."""
import os

MIN_JUGADORES = 2
MAX_JUGADORES = 4

# Cadena de conexión de Neon (Postgres). Si no existe, se usa memoria (se pierde al reiniciar).
DATABASE_URL = os.environ.get("DATABASE_URL")

# API pública de hora para la ronda Berkeley. Si no existe, se usa el reloj del servidor.
URL_API_HORA = os.environ.get("URL_API_HORA")

# Segundos que espera el servidor las respuestas de sincronización de los clientes.
TIMEOUT_SINCRONIZACION_S = float(os.environ.get("TIMEOUT_SINCRONIZACION_S", "5"))

# Segundos que se espera a un jugador desconectado antes de sacarlo de la partida.
GRACIA_DESCONEXION_S = float(os.environ.get("GRACIA_DESCONEXION_S", "60"))

# Si es "1", llegar a la meta exige la tirada exacta. Por defecto basta con alcanzarla o superarla.
META_EXACTA = os.environ.get("META_EXACTA", "0") == "1"
