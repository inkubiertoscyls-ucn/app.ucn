import httpx
import pytest

from services import lector_facturas as lector


def _respuesta_correcta():
    return httpx.Response(
        200, json={"candidates": [{"content": {"parts": [{"text": '{"numero_factura":"124"}'}]}}]}
    )


def test_respaldo_tras_429_y_principal_en_siguiente_lectura(monkeypatch):
    monkeypatch.setattr(lector, "clave_gemini", lambda: "principal")
    monkeypatch.setattr(lector, "clave_gemini_respaldo", lambda: "respaldo")
    intentos = []

    def responder(request):
        intentos.append(request.headers["x-goog-api-key"])
        return httpx.Response(429) if len(intentos) == 1 else _respuesta_correcta()

    with httpx.Client(transport=httpx.MockTransport(responder)) as cliente:
        for _ in range(2):
            assert lector.leer_factura(b"imagen", "image/png", cliente=cliente) == {
                "numero_factura": "124"
            }
    assert intentos == ["principal", "respaldo", "principal"]


@pytest.mark.parametrize("fallo", [400, 401, 403, 404, 500, 503, "timeout", "conexion", "json"])
def test_otros_fallos_no_usan_respaldo(monkeypatch, fallo):
    monkeypatch.setattr(lector, "clave_gemini", lambda: "principal")
    monkeypatch.setattr(lector, "clave_gemini_respaldo", lambda: "respaldo")
    intentos = []

    def responder(request):
        intentos.append(request.headers["x-goog-api-key"])
        if fallo == "timeout":
            raise httpx.ReadTimeout("simulado", request=request)
        if fallo == "conexion":
            raise httpx.ConnectError("simulado", request=request)
        if fallo == "json":
            return httpx.Response(200, content=b"invalido")
        return httpx.Response(fallo)

    with httpx.Client(transport=httpx.MockTransport(responder)) as cliente:
        with pytest.raises(lector.LectorFacturaError):
            lector.leer_factura(b"imagen", "image/png", cliente=cliente)
    assert intentos == ["principal"]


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
        "Gemini no puede atender la solicitud en este momento. "
        "Espere unos minutos o seleccione Ingresar a mano"
    )
    assert intentos == ["principal", "respaldo"]
