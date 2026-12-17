"""Productos y proveedores nuevos se registran solo desde la foto de la boleta."""
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

import views.factura as vista
from core.exceptions import AuthorizationError
from core.facturas import normalizar_lectura
from data.errors import DUPLICADO, ErrorDatos
from data.productos import registrar_producto
from data.proveedores import registrar_proveedor

ADMIN = {"rut_usuario": "123456785", "nombre_usuario": "Admin",
         "rol": "Administrador", "area_asignada": "Todas", "activo": True}
OPERARIO = {**ADMIN, "rut_usuario": "111111111", "rol": "Operario", "area_asignada": "Barra"}
AREAS = [{"id_area": 1, "nombre_area": "Barra"}]
LEIDO = {
    "tipo_documento": "Boleta", "numero_factura": "55",
    "rut_proveedor": "76.086.428-5", "razon_social_proveedor": "Distribuidora Norte",
    "fecha_emision": "2026-12-01", "monto_total": 11900,
    "items": [
        {"descripcion": "Harina", "cantidad": 2, "precio_unitario": 1000},
        {"descripcion": "Pisco Reservado", "cantidad": 3, "precio_unitario": 5000},
    ],
}


@pytest.mark.parametrize("registrar", [registrar_producto, registrar_proveedor])
@pytest.mark.parametrize("lectura", [None, {}])
def test_sin_lectura_no_hay_alta(registrar, lectura):
    with pytest.raises(AuthorizationError, match="foto"):
        registrar({}, lectura=lectura, usuario=ADMIN)


@pytest.mark.parametrize("registrar", [registrar_producto, registrar_proveedor])
@pytest.mark.parametrize(
    "usuario,lectura", [(OPERARIO, None), ({**OPERARIO, "activo": False}, LEIDO)]
)
def test_operario_sin_lectura_o_inactivo_no_registra(registrar, usuario, lectura):
    with pytest.raises(AuthorizationError):
        registrar({}, lectura=lectura, usuario=usuario)


@pytest.mark.parametrize(
    "registrar,servicio,metodo",
    [
        (registrar_producto, "data.productos.ProductosService", "registrar_producto"),
        (registrar_proveedor, "data.proveedores.ProveedoresService", "registrar_proveedor"),
    ],
)
def test_operario_registra_con_lectura(monkeypatch, registrar, servicio, metodo):
    doble = type("Servicio", (), {metodo: lambda self, data: {**data, "creado": True}})
    monkeypatch.setattr(servicio, doble)
    assert registrar({"a": 1}, lectura=LEIDO, usuario=OPERARIO)["creado"]


@pytest.fixture
def entorno(monkeypatch):
    productos = [{"id_producto": 1, "nombre_producto": "Harina", "categoria": "Abarrotes",
                  "unidad_medida": "kg", "activo": True}]
    proveedores = []
    llamadas = {"facturas": [], "lecturas": []}

    def alta_producto(datos, *, lectura, usuario):
        llamadas["lecturas"].append(lectura)
        if datos["nombre_producto"] == "Repetido":
            raise ErrorDatos("Ya existe", tipo=DUPLICADO)
        fila = {"id_producto": len(productos) + 1, "activo": True, **datos}
        productos.append(fila)
        return fila

    def alta_proveedor(datos, *, lectura, usuario):
        llamadas["lecturas"].append(lectura)
        fila = {**datos, "rut_proveedor": "760864285", "activo": True}
        proveedores.append(fila)
        return fila

    def guardar(**kwargs):
        llamadas["facturas"].append(kwargs)
        return {"tipo_documento": "Boleta", "numero_factura": "55", "proveedor": "x",
                "movimientos": kwargs["lineas"], "area": "Barra", "monto_total": 1}

    monkeypatch.setattr("views.movimientos.listar_productos", lambda **_: list(productos))
    monkeypatch.setattr("views.movimientos.listar_tipos_movimiento", lambda **_: [])
    monkeypatch.setattr("views.movimientos.listar_areas", lambda **_: AREAS)
    monkeypatch.setattr(vista, "listar_productos", lambda **_: list(productos))
    monkeypatch.setattr(vista, "listar_proveedores", lambda: list(proveedores))
    monkeypatch.setattr(vista, "factura_existente", lambda *a: None)
    monkeypatch.setattr(vista, "registrar_producto", alta_producto)
    monkeypatch.setattr(vista, "registrar_proveedor", alta_proveedor)
    monkeypatch.setattr(vista, "registrar_factura", guardar)
    return productos, proveedores, llamadas


def _app(usuario=ADMIN, crudo=LEIDO, paso="revision"):
    app = AppTest.from_file(
        str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=30
    )
    app.session_state["logged_in"] = True
    app.session_state["user"] = usuario
    app.session_state["page"] = "movimientos"
    app.session_state["mov_vista"] = "Ingresar factura"
    if paso == "revision":
        app.session_state["fac_raw"] = crudo
        app.session_state["fac_lectura"] = normalizar_lectura(crudo or LEIDO)
    app.run()
    assert not app.exception
    return app


def _boton(app, etiqueta):
    return next((b for b in app.button if b.label == etiqueta), None)


def _campo(lista, etiqueta):
    return next(c for c in lista if c.label == etiqueta)


@pytest.mark.parametrize("usuario", [ADMIN, OPERARIO])
def test_flujo_completo_registra_y_asocia(entorno, usuario):
    productos, proveedores, llamadas = entorno
    app = _app(usuario=usuario)

    assert _campo(app.text_input, "RUT del proveedor *").value == "76.086.428-5"
    assert _campo(app.text_input, "Nombre del proveedor *").value == "Distribuidora Norte"
    _boton(app, "Registrar proveedor").click().run()
    assert not app.exception
    assert len(proveedores) == 1
    assert _boton(app, "Registrar proveedor") is None
    assert _campo(app.selectbox, "Proveedor").value["rut_proveedor"] == "760864285"

    # Harina ya existe y quedó asociada; solo se ofrece la línea nueva.
    assert _campo(app.text_input, "Nombre del producto *").value == "Pisco Reservado"
    assert _campo(app.number_input, "Costo base por unidad (CLP)").value == 5000
    _campo(app.selectbox, "Categoría *").select("Abarrotes")
    _campo(app.selectbox, "Unidad de medida *").select("Unidad")
    _boton(app, "Registrar producto").click().run()
    assert not app.exception
    assert productos[-1]["nombre_producto"] == "Pisco Reservado"
    assert _boton(app, "Registrar producto") is None
    assert llamadas["lecturas"] == [LEIDO, LEIDO]

    if usuario is ADMIN:
        _campo(app.selectbox, "Área donde ingresan los productos").select_index(0).run()
    _boton(app, "Guardar factura e ingresar productos").click().run()
    assert not app.exception
    factura = llamadas["facturas"][0]
    assert factura["rut_proveedor"] == "760864285"
    assert [linea["id_producto"] for linea in factura["lineas"]] == [1, 2]


def test_producto_repetido_muestra_error_y_no_pierde_la_boleta(entorno):
    app = _app()
    _campo(app.text_input, "Nombre del producto *").input("Repetido")
    _boton(app, "Registrar producto").click().run()
    assert not app.exception
    assert app.error
    assert "fac_lectura" in app.session_state


def test_ingreso_a_mano_no_ofrece_altas(entorno):
    app = _app(crudo=None)
    assert _boton(app, "Registrar proveedor") is None
    assert _boton(app, "Registrar producto") is None


@pytest.mark.parametrize("usuario", [ADMIN, OPERARIO])
def test_catalogo_vacio_permite_fotografiar(entorno, usuario):
    entorno[0].clear()
    assert _boton(_app(usuario=usuario, paso="foto"), "Leer factura con IA") is not None


def test_boton_de_productos_lleva_a_la_foto(entorno, monkeypatch):
    monkeypatch.setattr("views.productos.listar_productos_admin", lambda **_: [])
    app = AppTest.from_file(
        str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=30
    )
    app.session_state["logged_in"] = True
    app.session_state["user"] = ADMIN
    app.session_state["page"] = "productos"
    app.run()
    _boton(app, "Fotografiar boleta").click().run()
    assert not app.exception
    assert _boton(app, "Leer factura con IA") is not None


def test_camara_se_abre_sin_errores(entorno):
    app = _app(paso="foto")
    origen = next(g for g in app.get("button_group") if g.label == "Origen")
    origen.set_value("Usar la cámara").run()
    assert not app.exception
    assert any("Dar vuelta cámara" in str(c.value) for c in app.caption)
