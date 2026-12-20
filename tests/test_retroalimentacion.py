"""Correcciones pedidas en la retroalimentación de la aplicación."""
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from core.eventos import advertencia_fecha_evento
from core.exceptions import ValidationError
from core.proveedores import error_contacto
from core.stock import sin_minimo, supera_maximo
from core.utils import es_rut_empresa
from services.proveedores import ProveedoresService
from services.usuarios import UsuariosService
from ui.graficos import etiqueta_dia

ADMIN = {
    "rut_usuario": "123456785",
    "nombre_usuario": "Admin",
    "rol": "Administrador",
    "area_asignada": "Todas",
    "activo": True,
}


def _app(pagina):
    app = AppTest.from_file(
        str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=30
    )
    app.session_state["logged_in"] = True
    app.session_state["user"] = ADMIN
    app.session_state["page"] = pagina
    app.session_state["rent_todo"] = True
    return app.run()


def _html(app):
    return "\n".join(str(item.value) for item in app.markdown)


# ── Stock ───────────────────────────────────────────────────────────────────
@pytest.mark.parametrize(
    "stock,maximo,esperado",
    [(11, 10, True), (10, 10, False), (500, 0, False), (500, None, False), (None, 10, False)],
)
def test_supera_maximo(stock, maximo, esperado):
    assert supera_maximo(stock, maximo) is esperado


def test_sin_minimo():
    assert sin_minimo(0) and sin_minimo(None)
    assert not sin_minimo(0.5)


def _fila(id_producto, nombre, stock, minimo, maximo):
    return {
        "id_producto": id_producto, "nombre": nombre, "categoria": "Licores",
        "unidad": "ml", "stock_actual": stock, "entradas": stock, "salidas": 0,
        "mermas": 0, "ajustes": 0, "stock_minimo": minimo, "stock_maximo": maximo,
        "costo_base": 1, "estado": "Disponible",
    }


FILAS = [
    _fila(1, "Pisco", 7500, 2, 10),
    _fila(2, "Ron", 5, 2, 10),
    _fila(3, "Gin", 5, 0, 10),
]


def test_alertas_avisa_sobre_maximo_y_sin_minimo(monkeypatch):
    monkeypatch.setattr("data.alertas.inventario_visible", lambda **_: FILAS)
    monkeypatch.setattr(
        "data.alertas.resumen_movimientos_por_producto_area", lambda **_: {}
    )
    monkeypatch.setattr("data.alertas.historial", lambda **_: [])
    monkeypatch.setattr("data.alertas.listar_tipos_movimiento", lambda **_: [])
    monkeypatch.setattr("data.alertas.listar_areas", lambda **_: [])

    app = _app("alertas")

    assert not app.exception
    avisos = " ".join(str(aviso.value) for aviso in app.warning)
    assert "1 de 3 producto(s) superan su stock máximo" in avisos
    assert "1 producto(s) tienen mínimo 0" in avisos
    contenido = _html(app)
    assert "Pisco" in contenido and "750×" in contenido
    assert "Gin" in contenido
    assert "Ron" not in contenido


def test_inventario_filtra_sobre_maximo(monkeypatch):
    monkeypatch.setattr("views.inventario.inventario_visible", lambda **_: FILAS)

    app = _app("inventario")
    assert not app.exception
    app.selectbox(key="inv_revision").select("Sobre el máximo").run()

    assert not app.exception
    contenido = _html(app)
    assert "1 de 3 productos" in contenido
    assert "Pisco" in contenido and "Ron" not in contenido


# ── Inicio ──────────────────────────────────────────────────────────────────
def test_movimientos_recientes_muestran_unidad():
    from views.inicio import _tabla_movimientos

    movimiento = {"id_producto": 1, "id_area": 1, "id_tipo_movimiento": 1, "cantidad": 750}
    html = _tabla_movimientos(
        [movimiento], {1: "Pisco"}, {1: "Barra"},
        {1: {"tipo_movimiento": "Entrada", "factor_stock": 1}}, {1: "ml"},
    )
    assert "+750 ml" in html


# ── Rentabilidad ────────────────────────────────────────────────────────────
def _rentabilidad(monkeypatch, eventos):
    import views.rentabilidad as vista

    def listar(incluir_inactivos=False):
        return [e for e in eventos if incluir_inactivos or e["activo"]]

    monkeypatch.setattr(vista, "listar_eventos", listar)
    monkeypatch.setattr(
        vista, "_ventas_horarias",
        lambda desde, hasta: [
            {"fecha_venta": "2026-12-01", "hora": 22, "total_venta": 1_000_000},
            {"fecha_venta": "2026-12-02", "hora": 22, "total_venta": 400_000},
        ],
    )
    monkeypatch.setattr(
        vista, "_costos_por_jornada",
        lambda desde, hasta: {
            date(2026, 12, dia): {"Consumo": Decimal(50_000), "Merma": Decimal(10_000)}
            for dia in (1, 2)
        },
    )
    app = _app("rentabilidad")
    assert not app.exception
    return app.dataframe[-1].value


def _evento(nombre, fecha, costo, activo=True):
    return {
        "nombre_artista": nombre, "fecha_evento": fecha,
        "costo_artista": costo, "activo": activo,
    }


def test_rentabilidad_descuenta_artista_y_omite_inactivos(monkeypatch):
    tabla = _rentabilidad(
        monkeypatch,
        [
            _evento("Trío Azul", "2026-12-01", 550_000),
            _evento("asdasda", "2026-12-01", 90_000, activo=False),
            _evento("asdasda", "2026-12-02", 90_000, activo=False),
        ],
    )

    assert len(tabla) == 1
    fila = tabla.iloc[0]
    assert fila["Artistas"] == "Trío Azul"
    assert fila["Costo artista ($ CLP)"] == "$550.000"
    assert fila["Costo total ($ CLP)"] == "$610.000"
    assert fila["Ventas menos costos registrados ($ CLP)"] == "$390.000"
    assert fila["Consumos sobre ingresos"] == "5,0%"
    # El 02/12 solo tenía un evento inactivo: cuenta como día normal.
    assert fila["Diferencia frente al promedio sin evento ($ CLP)"] == "$600.000"


def test_rentabilidad_suma_artistas_de_la_misma_jornada(monkeypatch):
    tabla = _rentabilidad(
        monkeypatch,
        [_evento("A", "2026-12-01", 100_000), _evento("B", "2026-12-01", 50_000)],
    )
    assert tabla.iloc[0]["Costo artista ($ CLP)"] == "$150.000"


def test_etiqueta_del_grafico_incluye_mes():
    assert etiqueta_dia(date(2026, 12, 1)) == "mar 01/12"


# ── Eventos ─────────────────────────────────────────────────────────────────
@pytest.mark.parametrize(
    "nombre,fecha,avisa",
    [
        ("Halloween", "2026-12-31", True),
        ("Navidad", "2026-10-14", True),
        ("HALLOWEEN party", "2026-10-31", False),
        ("Cena de Navidad", "2026-12-20", False),
        ("Fiesta de Año Nuevo", "2027-01-01", False),
        ("Año nuevo", "2026-06-01", True),
        ("Navidad y Año Nuevo", "2026-12-31", False),
        ("Noche de jazz", "2026-10-14", False),
        ("Navidad", None, False),
    ],
)
def test_advertencia_fecha_evento(nombre, fecha, avisa):
    assert (advertencia_fecha_evento(nombre, fecha) is not None) is avisa


def test_listado_de_eventos_advierte_fecha_incoherente(monkeypatch):
    evento = {
        "id_evento": 1, "nombre_evento": "Halloween", "nombre_artista": "DJ",
        "tipo_evento": "Otro tipo", "costo_artista": 0,
        "fecha_evento": "2026-12-31", "activo": True,
    }
    inactivo = {**evento, "id_evento": 2, "nombre_evento": "Navidad",
                "fecha_evento": "2026-10-14", "activo": False}
    monkeypatch.setattr(
        "views.eventos.listar_eventos_admin", lambda **_: [evento, inactivo]
    )
    app = _app("eventos")
    assert not app.exception
    avisos = " ".join(str(aviso.value) for aviso in app.warning)
    assert "menciona Halloween" in avisos
    assert "menciona Navidad" not in avisos


# ── Proveedores ─────────────────────────────────────────────────────────────
@pytest.mark.parametrize(
    "contacto,valido",
    [
        ("", True), ("ventas@central.cl", True), ("Juan Soto 987654321", True),
        ("+56 9 8765 4021", True), ("512234871", True), ("+1 415 555 2671", True),
        ("999999999", False), ("+56 9 1234 5678", False), ("12345", False),
    ],
)
def test_contacto_proveedor(contacto, valido):
    assert (error_contacto(contacto) is None) is valido


class _RepoProveedor:
    def __init__(self, fila):
        self.fila = fila

    def get_by_rut_estricto(self, rut):
        return self.fila

    def update(self, columna, valor, cambios):
        return {**self.fila, **cambios}


def _servicio_proveedor():
    servicio = ProveedoresService.__new__(ProveedoresService)
    servicio.repo = _RepoProveedor({
        "rut_proveedor": "123456785", "nombre_proveedor": "ana",
        "contacto_proveedor": "999999999", "tipo_proveedor": "carozzi", "activo": True,
    })
    return servicio


def test_proveedor_antiguo_puede_corregir_solo_el_nombre():
    resultado = _servicio_proveedor().modificar_proveedor(
        "123456785",
        {"nombre_proveedor": "Ana Ltda.", "contacto_proveedor": "999999999",
         "tipo_proveedor": "carozzi"},
    )
    assert resultado["nombre_proveedor"] == "Ana Ltda."


def test_proveedor_guarda_tipo_personalizado():
    resultado = _servicio_proveedor().modificar_proveedor(
        "123456785", {"tipo_proveedor": "  Productos congelados  "}
    )
    assert resultado["tipo_proveedor"] == "Productos congelados"


def test_proveedor_rechaza_telefono_de_relleno():
    with pytest.raises(ValidationError):
        _servicio_proveedor().modificar_proveedor(
            "123456785", {"contacto_proveedor": "111111111"}
        )


# ── Usuarios ────────────────────────────────────────────────────────────────
def test_rut_de_empresa():
    assert es_rut_empresa("76.086.428-5")
    assert not es_rut_empresa("12.345.678-5")
    assert not es_rut_empresa("100.000.000-7")
    assert not es_rut_empresa("")


def test_usuario_no_puede_registrarse_con_rut_de_empresa():
    servicio = UsuariosService.__new__(UsuariosService)
    with pytest.raises(ValidationError, match="empresa"):
        servicio.registrar_usuario(
            {"rut_usuario": "76.086.428-5", "nombre_usuario": "X",
             "rol": "Operario", "area_asignada": "Barra", "password": "clave-segura-1"}
        )
