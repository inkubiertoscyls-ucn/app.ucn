from datetime import datetime

import httpx
import pytest

from services import lector_facturas as lector


def _cuota(*ids):
    return httpx.Response(429, json={"error": {"details": [{
        "@type": "type.googleapis.com/google.rpc.QuotaFailure",
        "violations": [{"quotaId": cuota} for cuota in ids],
    }]}})


@pytest.mark.parametrize(("cuotas", "mensaje"), [
    (["GenerateRequestsPerMinutePerProjectPerModel-FreeTier"], "lecturas por minuto"),
    (["GenerateContentInputTokensPerModelPerMinute-FreeTier"], "procesamiento por minuto"),
    ([], "límite de uso"),
])
def test_distingue_limite(cuotas, mensaje):
    assert mensaje in lector._aviso_limite(_cuota(*cuotas))


@pytest.mark.parametrize(("mes", "hora"), [(12, "05:00"), (7, "03:00")])
def test_limite_diario_prevalece_y_muestra_hora_de_chile(monkeypatch, mes, hora):
    monkeypatch.setattr(
        lector, "ahora_chile", lambda: datetime(2026, mes, 19, 20, tzinfo=lector.ZONA_CHILE)
    )
    respuesta = _cuota("GenerateRequestsPerMinute", "GenerateRequestsPerDay")
    aviso = lector._aviso_limite(respuesta)
    assert "límite diario" in aviso
    assert hora in aviso


def test_aviso_usa_el_detalle_del_respaldo(monkeypatch):
    monkeypatch.setattr(lector, "clave_gemini", lambda: "principal")
    monkeypatch.setattr(lector, "clave_gemini_respaldo", lambda: "respaldo")

    def responder(request):
        if request.headers["x-goog-api-key"] == "principal":
            return _cuota("GenerateRequestsPerMinute")
        return _cuota("GenerateRequestsPerDay")

    with httpx.Client(transport=httpx.MockTransport(responder)) as cliente:
        with pytest.raises(lector.LectorFacturaError, match="límite diario"):
            lector.leer_factura(b"imagen", "image/png", cliente=cliente)


def test_429_sin_json_tiene_aviso_generico():
    assert "límite de uso" in lector._aviso_limite(httpx.Response(429, text="Too Many Requests"))
