"""Persistencia de usuarios y partidas.

Si existe DATABASE_URL (Neon) se usa RepositorioPostgres; si no, memoria (se pierde al reiniciar).
Ambos tienen la misma interfaz y se prueban con las mismas pruebas (tests/test_repositorio.py).
"""
from __future__ import annotations

import logging
import threading
from datetime import datetime, timezone

from .. import config

log = logging.getLogger(__name__)


class RepositorioMemoria:
    def __init__(self):
        self._lock = threading.Lock()
        self._usuarios: dict[str, str] = {}   # nombre -> hash de la clave
        self._partidas: list[dict] = []

    def crear_usuario(self, nombre: str, hash_clave: str) -> bool:
        """Devuelve False si el nombre ya existe."""
        with self._lock:
            if nombre in self._usuarios:
                return False
            self._usuarios[nombre] = hash_clave
            return True

    def obtener_hash(self, nombre: str) -> str | None:
        with self._lock:
            return self._usuarios.get(nombre)

    def guardar_partida(self, resultado: dict) -> None:
        """resultado: {'ganador': str|None, 'jugadores': [str], 'motivo': str}"""
        with self._lock:
            self._partidas.append({**resultado, "fecha": datetime.now(timezone.utc).isoformat()})

    def estadisticas_jugador(self, nombre: str) -> dict:
        with self._lock:
            jugadas = [p for p in self._partidas if nombre in p["jugadores"]]
        return {"partidas": len(jugadas), "victorias": sum(1 for p in jugadas if p["ganador"] == nombre)}

    def ranking(self, limite: int) -> list[dict]:
        with self._lock:
            partidas = list(self._partidas)
        conteo: dict[str, dict] = {}
        for p in partidas:
            for nombre in p["jugadores"]:
                c = conteo.setdefault(nombre, {"nombre": nombre, "victorias": 0, "partidas": 0})
                c["partidas"] += 1
                if p["ganador"] == nombre:
                    c["victorias"] += 1
        ordenado = sorted(conteo.values(), key=lambda c: (-c["victorias"], c["partidas"], c["nombre"]))
        return ordenado[:limite]

    def historial(self, nombre: str, limite: int = 10) -> list[dict]:
        with self._lock:
            propias = [p for p in self._partidas if nombre in p["jugadores"]]
        return list(reversed(propias))[:limite]


class RepositorioPostgres:
    """Persistencia en Postgres (Neon). Crea las tablas la primera vez que arranca.

    Misma interfaz que RepositorioMemoria. `esquema` solo se usa en las pruebas, para aislar los
    datos en un esquema propio (no funciona con el endpoint con pooler de Neon; en producción déjalo en None).
    """

    DDL = """
    CREATE TABLE IF NOT EXISTS usuarios (
        nombre     TEXT PRIMARY KEY,
        hash_clave TEXT NOT NULL,
        creado     TIMESTAMPTZ NOT NULL DEFAULT now()
    );
    CREATE TABLE IF NOT EXISTS partidas (
        id      BIGSERIAL PRIMARY KEY,
        fecha   TIMESTAMPTZ NOT NULL DEFAULT now(),
        ganador TEXT,
        motivo  TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS participantes (
        partida_id BIGINT NOT NULL REFERENCES partidas(id) ON DELETE CASCADE,
        nombre     TEXT   NOT NULL REFERENCES usuarios(nombre),
        PRIMARY KEY (partida_id, nombre)
    );
    CREATE INDEX IF NOT EXISTS participantes_nombre_idx ON participantes (nombre);
    """

    def __init__(self, url: str, esquema: str | None = None, max_conexiones: int = 8):
        # Se importa aquí para que quien solo use el repositorio en memoria no necesite psycopg.
        import psycopg
        from psycopg import sql
        from psycopg_pool import ConnectionPool

        self._psycopg = psycopg
        configurar = None
        if esquema:
            with psycopg.connect(url, connect_timeout=45) as conn:
                conn.execute(sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(sql.Identifier(esquema)))

            def configurar(conn):
                conn.execute(sql.SQL("SET search_path TO {}").format(sql.Identifier(esquema)))
                conn.commit()

        # Neon suspende el servidor tras 5 minutos sin uso y cierra las conexiones: el pool descarta
        # las conexiones viejas (max_idle) y comprueba cada una antes de prestarla (check).
        self._pool = ConnectionPool(
            url, min_size=1, max_size=max_conexiones, open=False, configure=configurar,
            check=ConnectionPool.check_connection, max_idle=120, kwargs={"connect_timeout": 15, "prepare_threshold": None},   # sin sentencias preparadas: compatible con el pooler de Neon
        )
        self._pool.open(wait=True, timeout=60)   # la primera conexión puede tardar si Neon estaba dormido
        self._ejecutar(lambda conn: conn.execute(self.DDL))

    def cerrar(self) -> None:
        self._pool.close()

    def _ejecutar(self, funcion):
        """Corre `funcion(conn)` en una transacción; si la conexión se cayó, reintenta una vez."""
        for intento in (1, 2):
            try:
                with self._pool.connection() as conn:
                    return funcion(conn)
            except self._psycopg.OperationalError:
                if intento == 2:
                    raise
                log.warning("Se perdió la conexión con la base de datos; reintentando")

    def crear_usuario(self, nombre: str, hash_clave: str) -> bool:
        def q(conn):
            cur = conn.execute(
                "INSERT INTO usuarios (nombre, hash_clave) VALUES (%s, %s) ON CONFLICT (nombre) DO NOTHING",
                (nombre, hash_clave))
            return cur.rowcount == 1
        return self._ejecutar(q)

    def obtener_hash(self, nombre: str) -> str | None:
        def q(conn):
            fila = conn.execute("SELECT hash_clave FROM usuarios WHERE nombre = %s", (nombre,)).fetchone()
            return fila[0] if fila else None
        return self._ejecutar(q)

    def guardar_partida(self, resultado: dict) -> None:
        def q(conn):
            partida_id = conn.execute(
                "INSERT INTO partidas (ganador, motivo) VALUES (%s, %s) RETURNING id",
                (resultado["ganador"], resultado.get("motivo", "meta"))).fetchone()[0]
            with conn.cursor() as cur:
                cur.executemany("INSERT INTO participantes (partida_id, nombre) VALUES (%s, %s)",
                                [(partida_id, n) for n in resultado["jugadores"]])
        self._ejecutar(q)

    def estadisticas_jugador(self, nombre: str) -> dict:
        def q(conn):
            return conn.execute(
                "SELECT (SELECT count(*) FROM participantes WHERE nombre = %(n)s),"
                "       (SELECT count(*) FROM partidas WHERE ganador = %(n)s)", {"n": nombre}).fetchone()
        partidas, victorias = self._ejecutar(q)
        return {"partidas": partidas, "victorias": victorias}

    def ranking(self, limite: int) -> list[dict]:
        def q(conn):
            return conn.execute(
                "SELECT p.nombre, count(*) AS partidas, count(*) FILTER (WHERE pa.ganador = p.nombre) AS victorias "
                "FROM participantes p JOIN partidas pa ON pa.id = p.partida_id "
                "GROUP BY p.nombre ORDER BY victorias DESC, partidas ASC, p.nombre ASC LIMIT %s",
                (limite,)).fetchall()
        return [{"nombre": n, "victorias": v, "partidas": p} for n, p, v in self._ejecutar(q)]

    def historial(self, nombre: str, limite: int = 10) -> list[dict]:
        def q(conn):
            return conn.execute(
                "SELECT pa.fecha, pa.ganador, pa.motivo, array_agg(p2.nombre ORDER BY p2.nombre) "
                "FROM participantes p "
                "JOIN partidas pa ON pa.id = p.partida_id "
                "JOIN participantes p2 ON p2.partida_id = pa.id "
                "WHERE p.nombre = %s GROUP BY pa.id ORDER BY pa.fecha DESC, pa.id DESC LIMIT %s",
                (nombre, limite)).fetchall()
        return [{"ganador": g, "jugadores": js, "motivo": m, "fecha": f.isoformat()}
                for f, g, m, js in self._ejecutar(q)]


def crear_repositorio():
    if config.DATABASE_URL:
        log.info("Usando Postgres (DATABASE_URL definida)")
        return RepositorioPostgres(config.DATABASE_URL)
    log.warning("DATABASE_URL no definida: usando repositorio en memoria (los datos se pierden al reiniciar)")
    return RepositorioMemoria()
