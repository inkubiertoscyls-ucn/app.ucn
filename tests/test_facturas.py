"""Pruebas de las reglas de facturas de compra (core/facturas.py)."""
from datetime import date

import pytest

from core.facturas import (
    a_fecha,
    a_numero,
    agrupar_lineas,
    normalizar_folio,
    normalizar_lectura,
    revisar_totales,
    rut_valido,
    sugerir_producto,
)

PRODUCTOS = [
    {"id_producto": 1, "nombre_producto": "Cerveza Kunstmann Torobayo 330 ml"},
    {"id_producto": 2, "nombre_producto": "Papas fritas congeladas"},
    {"id_producto": 3, "nombre_producto": "Agua mineral sin gas 500 ml"},
]


class TestNumeros:
    @pytest.mark.parametrize("texto, esperado", [
        ("$ 1.234.567", 1234567.0),
        ("12.000", 12000.0),
        ("1.234,50", 1234.5),
        ("1234.5", 1234.5),
        (1200, 1200.0),
        ("", None),
        (None, None),
        ("sin dato", None),
    ])
    def test_a_numero(self, texto, esperado):
        assert a_numero(texto) == esperado

    def test_folio_quita_ceros_y_signos(self):
        assert normalizar_folio("N° 000123") == "123"
        assert normalizar_folio(4567) == "4567"

    def test_folio_vacio_es_error(self):
        with pytest.raises(ValueError):
            normalizar_folio("N°")

    @pytest.mark.parametrize("texto", ["2026-12-10", "10-12-2026", "10/12/2026", "10.12.2026"])
    def test_fechas_chilenas(self, texto):
        assert a_fecha(texto) == date(2026, 12, 10)

    def test_rut_valido(self):
        assert rut_valido("76.086.428-5") == "760864285"
        assert rut_valido("76.086.428-0") is None


class TestLectura:
    def _factura(self, **cambios):
        base = {
            "numero_factura": "00045821",
            "tipo_documento": "Factura electrónica",
            "rut_proveedor": "76.086.428-5",
            "razon_social_proveedor": "Distribuidora Norte SpA",
            "fecha_emision": "05-12-2026",
            "monto_neto": 30000,
            "monto_iva": 5700,
            "monto_total": 35700,
            "items": [
                {"descripcion": "CERVEZA TOROBAYO 330CC", "cantidad": 24, "precio_unitario": 1000, "total_linea": 24000},
                {"descripcion": "Agua mineral s/gas 500", "cantidad": "6", "precio_unitario": None, "total_linea": "6.000"},
            ],
        }
        base.update(cambios)
        return base

    def test_factura_correcta_sin_advertencias(self):
        lectura = normalizar_lectura(self._factura())
        assert lectura["numero_factura"] == "45821"
        assert lectura["rut_proveedor"] == "760864285"
        assert lectura["fecha_emision"] == date(2026, 12, 5)
        assert lectura["items"][1]["precio_unitario"] == 1000
        assert lectura["advertencias"] == []

    def test_costos_pagados_desde_precios_netos(self):
        lectura = normalizar_lectura(self._factura())
        assert lectura["items"][0]["costo_unitario_pagado"] == 1190

    def test_boleta_con_iva_incluido_no_vuelve_a_sumarlo(self):
        datos = self._factura(
            tipo_documento="Boleta", monto_neto=12605, monto_iva=2395, monto_total=15000,
            items=[{"descripcion": "Jugo de piña", "cantidad": 6,
                    "precio_unitario": 2500, "total_linea": 15000}],
        )
        lectura = normalizar_lectura(datos)
        assert lectura["items"][0]["costo_unitario_pagado"] == 2500
        assert lectura["advertencias"] == []

    def test_iva_que_no_cuadra(self):
        lectura = normalizar_lectura(self._factura(monto_iva=9000, monto_total=39000))
        assert any("IVA" in a for a in lectura["advertencias"])

    def test_falta_una_linea(self):
        datos = self._factura()
        datos["items"] = datos["items"][:1]
        lectura = normalizar_lectura(datos)
        assert any("suma de los productos" in a for a in lectura["advertencias"])

    def test_datos_ilegibles_no_rompen(self):
        lectura = normalizar_lectura({"numero_factura": None, "rut_proveedor": "123", "items": "x"})
        assert lectura["numero_factura"] == ""
        assert lectura["rut_proveedor"] is None
        assert lectura["items"] == []
        assert len(lectura["advertencias"]) >= 3

    def test_cantidad_con_decimales_avisa(self):
        datos = self._factura()
        datos["items"][0]["cantidad"] = 2.5
        lectura = normalizar_lectura(datos)
        assert any("decimales" in a for a in lectura["advertencias"])

    def test_factura_exenta_no_exige_iva(self):
        avisos = revisar_totales(
            [{"total_linea": 1000}], 1000, 0, 1000, "Factura exenta electrónica"
        )
        assert avisos == []


class TestProductos:
    def test_sugiere_producto_parecido(self):
        assert sugerir_producto("CERVEZA TOROBAYO 330CC", PRODUCTOS)[0] == 1
        assert sugerir_producto("agua mineral sin gas", PRODUCTOS)[0] == 3

    def test_no_sugiere_si_no_se_parece(self):
        assert sugerir_producto("Servilletas de papel", PRODUCTOS)[0] is None

    def test_agrupa_lineas_del_mismo_producto(self):
        lineas = agrupar_lineas([
            {"id_producto": 1, "cantidad": 10, "costo_unitario": 1000},
            {"id_producto": 1, "cantidad": 10, "costo_unitario": 1200},
            {"id_producto": 2, "cantidad": 3, "costo_unitario": 500},
        ])
        assert lineas == [
            {"id_producto": 1, "cantidad": 20.0, "costo_unitario": 1100.0},
            {"id_producto": 2, "cantidad": 3.0, "costo_unitario": 500.0},
        ]
