"""Artistas correlacionados sin importar mayúsculas/tildes y productos por área."""
from unittest.mock import MagicMock

from core.eventos import (
    clave_artista,
    limpiar_artista,
    nombres_canonicos_artista,
    resolver_artista,
)
from data.ventas import calcular_rentabilidad_artistas
from services.eventos import EventosService
from views.eventos import agrupar_artistas, artistas_registrados
from views.movimientos import productos_del_area


def test_clave_artista_ignora_mayusculas_tildes_y_espacios():
    assert clave_artista("  Juan   Pérez ") == clave_artista("JUAN PEREZ")
    assert clave_artista("juan perez") == clave_artista("Juan Pérez")
    assert limpiar_artista("  Juan   Pérez ") == "Juan Pérez"


def test_nombre_canonico_es_el_mas_usado():
    mapa = nombres_canonicos_artista(["juan perez", "Juan Pérez", "Juan Pérez", None, ""])
    assert mapa == {clave_artista("Juan Pérez"): "Juan Pérez"}


def test_resolver_artista_reutiliza_el_existente():
    assert resolver_artista("JUAN  perez", ["Juan Pérez"]) == "Juan Pérez"
    assert resolver_artista("Ana", ["Juan Pérez"]) == "Ana"
    assert resolver_artista("   ", ["Juan Pérez"]) == ""


def _servicio(existentes):
    servicio = EventosService.__new__(EventosService)
    servicio.repo = MagicMock()
    servicio.repo.get_all.return_value = existentes
    servicio.repo.create.side_effect = lambda datos: datos
    servicio.repo.update.side_effect = lambda campo, ident, datos: datos
    return servicio


def test_registrar_evento_unifica_artista():
    servicio = _servicio([{"id_evento": 1, "nombre_artista": "Juan Pérez"}])
    creado = servicio.registrar_evento(
        {"nombre_evento": "Jazz", "nombre_artista": "juan perez",
         "tipo_evento": "Música en Vivo", "costo_artista": 0}
    )
    assert creado["nombre_artista"] == "Juan Pérez"


def test_modificar_respeta_correccion_de_escritura():
    evento = {"id_evento": 1, "nombre_evento": "Jazz", "nombre_artista": "juan perez",
              "tipo_evento": "Música en Vivo", "costo_artista": 0, "activo": True}
    servicio = _servicio([evento, {"id_evento": 2, "nombre_artista": "juan perez"}])
    servicio.repo.get_by_id_estricto.return_value = evento
    cambios = servicio.modificar_evento(1, {"nombre_artista": "Juan Pérez"})
    assert cambios["nombre_artista"] == "Juan Pérez"


def test_agrupar_artistas_no_duplica_por_mayusculas():
    eventos = [
        {"id_evento": 1, "nombre_artista": "Juan Pérez", "activo": True},
        {"id_evento": 2, "nombre_artista": "juan perez", "activo": True},
        {"id_evento": 3, "nombre_artista": "JUAN PÉREZ ", "activo": False},
    ]
    grupos = agrupar_artistas(eventos)
    assert len(grupos) == 1
    assert grupos[0]["eventos"] == 3
    assert artistas_registrados(eventos) == ["Juan Pérez"]


def test_rentabilidad_agrupa_mismo_artista():
    eventos = [
        {"id_evento": 1, "nombre_artista": "Juan Pérez", "fecha_evento": "2026-01-01"},
        {"id_evento": 2, "nombre_artista": "juan perez", "fecha_evento": "2026-01-08"},
    ]
    resultado = calcular_rentabilidad_artistas([], [], eventos, hoy="2026-02-01")
    assert len(resultado["por_artista"]) == 1
    assert resultado["por_artista"][0]["visitas"] == 2


def test_productos_del_area():
    productos = [{"id_producto": 1}, {"id_producto": 2}, {"id_producto": 3}]
    por_area = {10: {1}, 20: {2}}
    assert [p["id_producto"] for p in productos_del_area(productos, 10, por_area)] == [1, 3]
    assert [p["id_producto"] for p in productos_del_area(productos, 20, por_area)] == [2, 3]
    assert len(productos_del_area(productos, None, por_area)) == 3
