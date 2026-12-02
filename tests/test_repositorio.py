"""Pruebas de contrato: el repositorio en memoria y el de Postgres deben comportarse igual.

Las de Postgres solo corren si defines TEST_DATABASE_URL (usa una base DE PRUEBA, por ejemplo una rama
de Neon; cada prueba trabaja en un esquema propio que se borra al terminar):

    TEST_DATABASE_URL="postgresql://usuario:clave@host/db?sslmode=require" pytest tests/test_repositorio.py
"""
import os
import uuid

import pytest

from parques.servicios.repositorio import RepositorioMemoria, RepositorioPostgres

URL_PRUEBA = os.environ.get("TEST_DATABASE_URL")


@pytest.fixture(params=["memoria", "postgres"])
def repo(request):
    if request.param == "memoria":
        yield RepositorioMemoria()
        return
    if not URL_PRUEBA:
        pytest.skip("Define TEST_DATABASE_URL para probar Postgres")
    esquema = "prueba_" + uuid.uuid4().hex[:10]
    r = RepositorioPostgres(URL_PRUEBA, esquema=esquema)
    yield r
    r._ejecutar(lambda conn: conn.execute(f'DROP SCHEMA "{esquema}" CASCADE'))
    r.cerrar()


def registrar(repo, *nombres):
    for n in nombres:
        assert repo.crear_usuario(n, "hash-" + n)


def test_usuarios(repo):
    assert repo.obtener_hash("ana") is None
    assert repo.crear_usuario("ana", "h1") is True
    assert repo.crear_usuario("ana", "h2") is False      # nombre repetido
    assert repo.obtener_hash("ana") == "h1"


def test_estadisticas_de_un_jugador(repo):
    registrar(repo, "ana", "beto")
    assert repo.estadisticas_jugador("ana") == {"partidas": 0, "victorias": 0}
    repo.guardar_partida({"ganador": "ana", "jugadores": ["ana", "beto"], "motivo": "meta"})
    repo.guardar_partida({"ganador": "beto", "jugadores": ["ana", "beto"], "motivo": "meta"})
    repo.guardar_partida({"ganador": "ana", "jugadores": ["ana", "beto"], "motivo": "meta"})
    assert repo.estadisticas_jugador("ana") == {"partidas": 3, "victorias": 2}
    assert repo.estadisticas_jugador("beto") == {"partidas": 3, "victorias": 1}


def test_ranking_ordena_por_victorias_y_limita(repo):
    registrar(repo, "ana", "beto", "carla")
    for ganador in ["ana", "beto", "beto", "beto"]:
        repo.guardar_partida({"ganador": ganador, "jugadores": ["ana", "beto"], "motivo": "meta"})
    repo.guardar_partida({"ganador": "carla", "jugadores": ["carla", "ana"], "motivo": "meta"})
    ranking = repo.ranking(10)
    assert [r["nombre"] for r in ranking] == ["beto", "carla", "ana"]   # carla y ana: 1 victoria, carla jugó menos
    assert ranking[0] == {"nombre": "beto", "victorias": 3, "partidas": 4}
    assert len(repo.ranking(2)) == 2


def test_partida_sin_ganador_cuenta_como_jugada(repo):
    registrar(repo, "ana", "beto")
    repo.guardar_partida({"ganador": None, "jugadores": ["ana", "beto"], "motivo": "abandono"})
    assert repo.estadisticas_jugador("ana") == {"partidas": 1, "victorias": 0}


def test_historial_del_mas_reciente_al_mas_antiguo(repo):
    registrar(repo, "ana", "beto", "carla")
    repo.guardar_partida({"ganador": "ana", "jugadores": ["ana", "beto"], "motivo": "meta"})
    repo.guardar_partida({"ganador": "carla", "jugadores": ["ana", "carla"], "motivo": "abandono"})
    historial = repo.historial("ana", 10)
    assert [h["ganador"] for h in historial] == ["carla", "ana"]
    assert sorted(historial[0]["jugadores"]) == ["ana", "carla"]
    assert historial[0]["motivo"] == "abandono"
    assert isinstance(historial[0]["fecha"], str)         # debe poder viajar en JSON
    assert len(repo.historial("ana", 1)) == 1
    assert repo.historial("beto", 10)[0]["ganador"] == "ana"
