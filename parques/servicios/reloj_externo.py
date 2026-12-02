"""Hora de referencia para la ronda Berkeley. Usa una API pública si hay URL; si falla, el reloj local."""
from __future__ import annotations

import json
import logging
import time
import urllib.request
from datetime import datetime, timezone

from .. import config

log = logging.getLogger(__name__)


class RelojExterno:
    def __init__(self, url: str | None = None, timeout: float = 2.0):
        self.url = url if url is not None else config.URL_API_HORA
        self.timeout = timeout

    def hora_referencia_ms(self) -> float:
        """Milisegundos desde la época Unix."""
        if self.url:
            try:
                with urllib.request.urlopen(self.url, timeout=self.timeout) as respuesta:
                    datos = json.load(respuesta)
                return self._extraer_ms(datos)
            except Exception as e:
                log.warning("No se pudo leer la API de hora (%s); se usa el reloj del servidor", e)
        return time.time() * 1000

    def _extraer_ms(self, datos: dict) -> float:
        """Entiende los formatos habituales de las APIs de hora: `unixtime` (segundos) o una fecha ISO 8601 en
        `datetime`, `dateTime`, `utc_datetime` o `currentDateTime`. Una fecha sin zona horaria se toma como UTC,
        así que conviene pedir la hora en UTC (p. ej. https://timeapi.io/api/time/current/zone?timeZone=UTC)."""
        if isinstance(datos.get("unixtime"), (int, float)):
            return float(datos["unixtime"]) * 1000
        for clave in ("datetime", "dateTime", "utc_datetime", "currentDateTime"):
            if isinstance(datos.get(clave), str):
                fecha = datetime.fromisoformat(datos[clave].replace("Z", "+00:00"))
                if fecha.tzinfo is None:
                    fecha = fecha.replace(tzinfo=timezone.utc)
                return fecha.timestamp() * 1000
        raise ValueError("La respuesta de la API de hora no tiene un campo de fecha conocido")
