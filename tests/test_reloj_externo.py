"""RelojExterno contra un servidor HTTP local que imita distintas APIs de hora."""
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from parques.servicios.reloj_externo import RelojExterno


@pytest.fixture
def api():
    """Servidor falso: la respuesta a /hora se cambia con api.respuesta; api.url es su dirección."""
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            if srv.estado == 500:
                self.send_response(500); self.end_headers(); return
            cuerpo = json.dumps(srv.respuesta).encode()
            self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers()
            self.wfile.write(cuerpo)

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    srv.respuesta, srv.estado = {}, 200
    srv.url = f"http://127.0.0.1:{srv.server_port}/hora"
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.shutdown()


def test_unixtime_en_segundos(api):
    api.respuesta = {"unixtime": 1_700_000_000}
    assert RelojExterno(api.url).hora_referencia_ms() == 1_700_000_000_000


def test_fecha_iso_con_zona(api):
    api.respuesta = {"datetime": "2023-11-14T17:13:20.000000-05:00"}       # 22:13:20 UTC
    assert RelojExterno(api.url).hora_referencia_ms() == 1_700_000_000_000


def test_fecha_iso_sin_zona_se_toma_como_utc(api):
    api.respuesta = {"dateTime": "2023-11-14T22:13:20.1234567"}            # formato tipo timeapi.io
    assert abs(RelojExterno(api.url).hora_referencia_ms() - 1_700_000_000_123) < 2


def test_si_la_api_falla_usa_el_reloj_local(api):
    for fallo in ({"otra": "cosa"}, None):
        if fallo is None:
            api.estado = 500
        else:
            api.respuesta = fallo
        antes = time.time() * 1000
        assert antes <= RelojExterno(api.url).hora_referencia_ms() <= time.time() * 1000 + 5


def test_sin_url_usa_el_reloj_local():
    assert abs(RelojExterno(url="").hora_referencia_ms() - time.time() * 1000) < 50
