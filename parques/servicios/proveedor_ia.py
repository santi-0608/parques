"""Proveedor de IA para redactar la justificación de las jugadas (opcional).

TODO: si se conecta una API de IA, hay que REFERENCIARLO en la documentación del proyecto
(Nota 4 del enunciado). Mientras devuelva None, el Recomendador usa plantillas de texto.
"""
from __future__ import annotations


class ProveedorIA:
    def explicar(self, opcion: dict, estado: dict) -> str | None:
        return None
