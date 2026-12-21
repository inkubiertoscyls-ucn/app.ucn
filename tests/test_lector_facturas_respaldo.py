import httpx
import pytest

from services import lector_facturas as lector


def _respuesta_correcta():
    return httpx.Response(
        200, json={"candidates": [{"content": {"parts": [{"text": '{"numero_factura":"124"}'}]}}]}
    )


@pytest.mark.parametrize("fallo", [400, 403, 429, 503, "timeout", "json"])
def test_respaldo_ante_fallo_y_principal_en_siguiente_lectura(monkeypatch, fallo):
    monkeypatch.setattr(lector, "clave_gemini", lambda: "principal")
    monkeypatch.setattr(lector, "clave_gemini_respaldo", lambda: "respaldo")
    intentos = []

    def responder(request):
        intentos.append(request.headers["x-goog-api-key"])
        if len(intentos) == 1:
            if fallo == "timeout":
                raise httpx.ReadTimeout("simulado", request=request)
            if fallo == "json":
                return httpx.Response(200, content=b"invalido")
            return httpx.Response(fallo)
        return _respuesta_correcta()

    with httpx.Client(transport=httpx.MockTransport(responder)) as cliente:
        for _ in range(2):
            assert lector.leer_factura(b"imagen", "image/png", cliente=cliente) == {
                "numero_factura": "124"
            }
    assert intentos == ["principal", "respaldo", "principal"]


def test_archivo_invalido_no_llama_a_gemini(monkeypatch):
    monkeypatch.setattr(lector, "clave_gemini", lambda: "principal")

    def responder(request):
        pytest.fail("El archivo inválido no debe enviarse a Gemini")

    with httpx.Client(transport=httpx.MockTransport(responder)) as cliente:
        with pytest.raises(lector.LectorFacturaError, match="vacío"):
            lector.leer_factura(b"", "image/png", cliente=cliente)


def test_error_del_respaldo_se_muestra_tras_dos_fallos(monkeypatch):
    monkeypatch.setattr(lector, "clave_gemini", lambda: "principal")
    monkeypatch.setattr(lector, "clave_gemini_respaldo", lambda: "respaldo")
    intentos = []

    def responder(request):
        intentos.append(request.headers["x-goog-api-key"])
        return httpx.Response(429 if len(intentos) == 1 else 503)

    with httpx.Client(transport=httpx.MockTransport(responder)) as cliente:
        with pytest.raises(lector.LectorFacturaError) as error:
            lector.leer_factura(b"imagen", "image/png", cliente=cliente)
    assert str(error.value) == (
        "Los servicios de Gemini están temporalmente caídos. "
        "Espere unos minutos o usa «Ingresar a mano»"
    )
    assert intentos == ["principal", "respaldo"]
