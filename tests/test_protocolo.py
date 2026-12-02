import json

import pytest

from parques.protocolo import Codigo, ErrorProtocolo, codificar, decodificar


def test_decodificar_mensaje_valido():
    m = decodificar('{"tipo": "login", "id": 3, "datos": {"nombre": "ana"}}')
    assert (m.tipo, m.id, m.datos) == ("login", 3, {"nombre": "ana"})


def test_datos_ausentes_son_un_objeto_vacio():
    assert decodificar('{"tipo": "listo"}').datos == {}


@pytest.mark.parametrize("texto", ["no es json", "[]", '{"datos": {}}', '{"tipo": 5}',
                                   '{"tipo": "x", "datos": []}', '{"tipo": "x", "id": "uno"}'])
def test_mensajes_malformados(texto):
    with pytest.raises(ErrorProtocolo) as e:
        decodificar(texto)
    assert e.value.codigo == Codigo.MENSAJE_MALFORMADO


def test_codificar_incluye_id_solo_si_existe():
    assert json.loads(codificar("ok", id=4)) == {"tipo": "ok", "datos": {}, "id": 4}
    assert "id" not in json.loads(codificar("ok"))
