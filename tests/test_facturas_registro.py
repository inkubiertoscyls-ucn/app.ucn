"""Pruebas de la lectura con Gemini y del registro de facturas (sin red ni BD)."""
import json
from datetime import date

import pytest

import data.facturas as facturas
from data.errors import DUPLICADO, VALIDACION, ErrorDatos
from services import lector_facturas
from services.lector_facturas import LectorFacturaError, leer_factura

ADMIN = {"rut_usuario": "12345678-5", "nombre_usuario": "Admin", "rol": "Administrador", "activo": True}
PROVEEDOR = {"rut_proveedor": "760864285", "nombre_proveedor": "Distribuidora Norte"}


# ── Lector con Gemini ─────────────────────────────────────────────────────
class RespuestaFalsa:
    def __init__(self, status_code: int, datos: dict):
        self.status_code = status_code
        self._datos = datos

    def json(self):
        return self._datos


class ClienteFalso:
    """Reemplaza a httpx.Client: guarda lo enviado y devuelve una respuesta fija."""

    def __init__(self, respuesta: RespuestaFalsa):
        self.respuesta = respuesta
        self.enviadas = []

    def post(self, url, headers=None, json=None):
        self.enviadas.append({"url": url, "headers": headers, "json": json})
        return self.respuesta


def _respuesta_gemini(datos: dict) -> RespuestaFalsa:
    return RespuestaFalsa(200, {"candidates": [{"content": {"parts": [{"text": json.dumps(datos)}]}}]})


class TestLector:
    def test_sin_clave_avisa(self, monkeypatch):
        monkeypatch.delenv("GEMINI_API_KEY", raising=False)
        monkeypatch.setattr(lector_facturas, "_secreto", lambda *a: "")
        with pytest.raises(LectorFacturaError, match="no está configurada"):
            leer_factura(b"x", "image/jpeg")

    def test_envia_imagen_y_devuelve_json(self, monkeypatch):
        monkeypatch.setenv("GEMINI_API_KEY", "clave-prueba")
        cliente = ClienteFalso(_respuesta_gemini({"numero_factura": "123", "items": []}))
        datos = leer_factura(b"\xff\xd8foto", "image/jpeg", cliente=cliente)
        assert datos["numero_factura"] == "123"
        cuerpo = cliente.enviadas[0]["json"]
        assert cliente.enviadas[0]["headers"]["x-goog-api-key"] == "clave-prueba"
        assert "gemini" in cliente.enviadas[0]["url"]
        assert cuerpo["generationConfig"]["responseMimeType"] == "application/json"
        assert cuerpo["contents"][0]["parts"][1]["inline_data"]["mime_type"] == "image/jpeg"

    def test_limite_gratuito(self, monkeypatch):
        monkeypatch.setenv("GEMINI_API_KEY", "clave-prueba")
        cliente = ClienteFalso(RespuestaFalsa(429, {}))
        with pytest.raises(LectorFacturaError, match="límite"):
            leer_factura(b"foto", "image/png", cliente=cliente)

    def test_rechaza_tipo_de_archivo(self, monkeypatch):
        monkeypatch.setenv("GEMINI_API_KEY", "clave-prueba")
        with pytest.raises(LectorFacturaError, match="Sube una foto"):
            leer_factura(b"x", "text/plain")

    def test_tipo_archivo_por_extension(self):
        assert lector_facturas.tipo_archivo("factura.PDF", "") == "application/pdf"
        assert lector_facturas.tipo_archivo("foto", "image/jpg") == "image/jpeg"


# ── Registro de la factura ────────────────────────────────────────────────
class RepoFalso:
    def __init__(self, existente=None):
        self.existente = existente
        self.creadas = []
        self.borradas = []

    def buscar(self, *args):
        return self.existente

    def create(self, datos):
        self.creadas.append(datos)
        return dict(datos, id_factura=99)

    def delete(self, columna, valor):
        self.borradas.append(valor)
        return True


@pytest.fixture
def entorno(monkeypatch):
    repo = RepoFalso()
    movimientos = []
    monkeypatch.setattr(facturas, "FacturasRepository", lambda: repo)
    monkeypatch.setattr(facturas, "exigir_sesion", lambda u=None: u)
    monkeypatch.setattr(facturas, "listar_proveedores", lambda: [PROVEEDOR])
    monkeypatch.setattr(facturas, "listar_areas", lambda: [{"id_area": 1, "nombre_area": "Cocina"}])
    monkeypatch.setattr(
        facturas, "listar_tipos_movimiento",
        lambda: [{"id_tipo_movimiento": 1, "tipo_movimiento": "Entrada", "factor_stock": 1}],
    )
    monkeypatch.setattr(facturas, "limpiar_cache", lambda: None)

    def registrar(**kwargs):
        movimientos.append(kwargs)
        return {"producto": f"P{kwargs['id_producto']}"}

    monkeypatch.setattr(facturas, "registrar_movimiento", registrar)
    return repo, movimientos


def _registrar(**cambios):
    datos = dict(
        rut_proveedor="76.086.428-5",
        numero_factura="000123",
        tipo_documento="Factura electrónica",
        fecha_emision=date(2026, 12, 1),
        monto_neto=20000,
        monto_iva=3800,
        monto_total=23800,
        lineas=[
            {"id_producto": 1, "cantidad": 10, "costo_unitario": 1000},
            {"id_producto": 1, "cantidad": 5, "costo_unitario": 1000},
            {"id_producto": 2, "cantidad": 2, "costo_unitario": 2500},
            {"id_producto": None, "cantidad": 1, "costo_unitario": 500},
        ],
        id_area=1,
        usuario=ADMIN,
    )
    datos.update(cambios)
    return facturas.registrar_factura(**datos)


class TestRegistro:
    def test_guarda_factura_y_una_entrada_por_producto(self, entorno):
        repo, movimientos = entorno
        resultado = _registrar()
        assert resultado["numero_factura"] == "123"
        assert repo.creadas[0]["numero_factura"] == "123"
        assert repo.creadas[0]["rut_proveedor"] == "760864285"
        assert [m["id_producto"] for m in movimientos] == [1, 2]
        assert movimientos[0]["cantidad"] == 15
        assert all(m["id_factura"] == 99 for m in movimientos)
        assert all(m["rut_proveedor"] == "760864285" for m in movimientos)

    def test_no_permite_factura_repetida(self, entorno):
        repo, movimientos = entorno
        repo.existente = {"id_factura": 5, "numero_factura": "123"}
        with pytest.raises(ErrorDatos) as error:
            _registrar()
        assert error.value.tipo == DUPLICADO
        assert repo.creadas == [] and movimientos == []

    def test_proveedor_no_registrado(self, entorno):
        with pytest.raises(ErrorDatos, match="no está registrado"):
            _registrar(rut_proveedor="11.111.111-1")

    def test_cantidad_con_decimales(self, entorno):
        with pytest.raises(ErrorDatos) as error:
            _registrar(lineas=[{"id_producto": 1, "cantidad": 1.5, "costo_unitario": 100}])
        assert error.value.tipo == VALIDACION

    def test_sin_productos_para_ingresar(self, entorno):
        with pytest.raises(ErrorDatos, match="al menos un producto"):
            _registrar(lineas=[{"id_producto": None, "cantidad": 1, "costo_unitario": 1}])

    def test_si_falla_la_primera_entrada_se_borra_la_factura(self, entorno, monkeypatch):
        repo, _ = entorno

        def falla(**kwargs):
            raise ErrorDatos("Producto inactivo", tipo=VALIDACION)

        monkeypatch.setattr(facturas, "registrar_movimiento", falla)
        with pytest.raises(ErrorDatos, match="Producto inactivo"):
            _registrar()
        assert repo.borradas == [99]
