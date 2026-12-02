"""Recomendación de la mejor jugada con heurísticas simples y una justificación en texto."""
from __future__ import annotations

import logging
from dataclasses import dataclass

from .proveedor_ia import ProveedorIA

log = logging.getLogger(__name__)


@dataclass
class Recomendacion:
    opcion_id: int
    justificacion: str


class Recomendador:
    PUNTAJE_BASE = {
        "LLEGAR_META": 100,
        "RETIRAR_FICHA": 90,
        "ENTRAR_PASILLO": 70,
        "SALIR_CARCEL": 60,
        "AVANZAR": 30,
    }

    def __init__(self, proveedor_ia: ProveedorIA | None = None):
        self.proveedor_ia = proveedor_ia or ProveedorIA()

    def _puntaje(self, opcion: dict) -> int:
        puntaje = self.PUNTAJE_BASE.get(opcion["tipo"], 0)
        if opcion.get("captura"):
            puntaje += 50
        if opcion.get("seguro"):
            puntaje += 10
        # TODO: considerar el riesgo (fichas rivales detrás), qué ficha va más adelantada, etc.
        return puntaje

    def mejor_jugada(self, estado: dict, opciones: list[dict]) -> Recomendacion:
        if not opciones:
            raise ValueError("No hay opciones para recomendar")
        mejor = max(opciones, key=self._puntaje)
        texto = None
        try:
            texto = self.proveedor_ia.explicar(mejor, estado)
        except Exception:
            log.exception("Falló el proveedor de IA; se usa la plantilla")
        return Recomendacion(mejor["opcion_id"], texto or self._plantilla(mejor))

    @staticmethod
    def _plantilla(o: dict) -> str:
        if o.get("captura"):
            return f"Mueve la ficha {o['ficha']}: captura una ficha rival y la envía a la cárcel."
        textos = {
            "LLEGAR_META": f"Mueve la ficha {o['ficha']}: llega a la meta.",
            "RETIRAR_FICHA": f"Retira la ficha {o['ficha']}: es el premio de los tres pares y la deja a salvo.",
            "ENTRAR_PASILLO": f"Mueve la ficha {o['ficha']}: entra a tu pasillo, donde no pueden capturarla.",
            "SALIR_CARCEL": f"Saca la ficha {o['ficha']} de la cárcel: tener más fichas en juego da más opciones.",
            "AVANZAR": f"Avanza la ficha {o['ficha']}: es la mejor opción disponible con estos dados.",
        }
        texto = textos.get(o["tipo"], f"Elige la opción {o['opcion_id']}.")
        if o.get("seguro") and o["tipo"] == "AVANZAR":
            texto += " Además cae en una casilla segura."
        return texto
