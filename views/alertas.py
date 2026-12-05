"""Pantalla de alertas de stock.

Muestra sin stock, críticos, bajos y los productos recuperados hoy según la
definición D4-A. Todo se calcula desde el inventario visible y el historial.
"""
from __future__ import annotations

from html import escape
from typing import Any, Dict, List

import pandas as pd
import streamlit as st

from core.exceptions import AuthorizationError
from data.alertas import resumen_alertas
from data.errors import ErrorDatos
from data.permisos import ADMINISTRADOR
from ui.feedback import boton_reintentar, cargando, mostrar_error, mostrar_vacio
from ui.graficos import grafico_alertas
from ui.format import area_visible, fmt_cantidad, fmt_fecha_hora, fmt_fecha_larga
from ui.layout import metric_grid, page_header, status_badge


ORDEN_ESTADO = {"Sin stock": 0, "Crítico": 1, "Bajo": 2}
TODAS_LAS_AREAS = "Todas las áreas"


def _pct_minimo(fila: Dict[str, Any]) -> float:
    try:
        stock = float(fila.get("stock_actual") or 0)
        minimo = float(fila.get("stock_minimo") or 0)
    except (TypeError, ValueError):
        return 0.0
    if minimo <= 0:
        return 0.0
    return max(0.0, stock / minimo * 100)


def _area_texto(fila: Dict[str, Any]) -> str:
    if fila.get("areas"):
        return ", ".join(str(a) for a in fila["areas"])
    return str(fila.get("area") or "Sin área")


def _con_unidad(valor: Any, unidad: str) -> str:
    unidad = "" if unidad in ("", "—") else unidad
    texto = fmt_cantidad(valor)
    return f"{texto} {unidad}" if unidad else texto


def _tabla_alertas(filas: List[Dict[str, Any]], con_recuperacion: bool = False) -> str:
    cuerpo = []
    for fila in filas:
        unidad = str(fila.get("unidad") or "")
        if con_recuperacion:
            detalle = (
                f'<td class="is-date">'
                f'{escape(fmt_fecha_hora(fila.get("recuperado_a")))}</td>'
                f'<td class="is-num">'
                f'{escape(_con_unidad(fila.get("stock_despues"), unidad))}</td>'
                f"<td>{escape(str(fila.get('area') or 'Sin área'))}</td>"
            )
        else:
            detalle = (
                f"<td>{escape(_area_texto(fila))}</td>"
                f'<td class="is-num">{escape(f"{_pct_minimo(fila):.0f}%")}</td>'
            )

        cuerpo.append(
            "<tr>"
            f'<td><span class="ink-product-name">'
            f'{escape(str(fila.get("producto") or fila.get("nombre") or "Sin nombre"))}</span></td>'
            f"<td>{escape(str(fila.get('categoria') or 'Sin categoría'))}</td>"
            f'<td class="is-num"><strong>'
            f'{escape(_con_unidad(fila.get("stock_actual"), unidad))}'
            "</strong></td>"
            f'<td class="is-num">{escape(_con_unidad(fila.get("stock_minimo"), unidad))}</td>'
            f"{detalle}"
            f"<td>{status_badge(fila.get('estado'))}</td>"
            "</tr>"
        )

    if con_recuperacion:
        cabecera = (
            "<th>Producto</th><th>Categoría</th>"
            "<th class='is-num'>Stock actual</th>"
            "<th class='is-num'>Mínimo</th>"
            "<th>Recuperado a</th>"
            "<th class='is-num'>Stock al recuperar</th>"
            "<th>Área de la entrada</th><th>Estado actual</th>"
        )
    else:
        cabecera = (
            "<th>Producto</th><th>Categoría</th>"
            "<th class='is-num'>Stock actual</th>"
            "<th class='is-num'>Mínimo</th><th>Área</th>"
            "<th class='is-num'>% del mínimo</th><th>Estado</th>"
        )

    return (
        '<div class="ink-table-wrap">'
        '<table class="ink-table">'
        f"<thead><tr>{cabecera}</tr></thead>"
        f'<tbody>{"".join(cuerpo)}</tbody>'
        "</table>"
        "</div>"
    )


def _datos_grafico(filas: List[Dict[str, Any]], por_area: bool) -> pd.DataFrame:
    registros = []
    nombres = [str(f.get("nombre") or "Sin nombre") for f in filas]
    repetidos = {n for n in nombres if nombres.count(n) > 1}
    for fila, nombre in zip(filas, nombres):
        unidad = str(fila.get("unidad") or "")
        area = _area_texto(fila)
        # Si un producto aparece en varias áreas, la etiqueta lleva el área.
        etiqueta = f"{nombre} · {area}" if (por_area and nombre in repetidos) else nombre
        registros.append(
            {
                "etiqueta": etiqueta,
                "producto": nombre,
                "area": area,
                "estado": fila.get("estado"),
                "pct_minimo": round(_pct_minimo(fila), 1),
                "stock_txt": _con_unidad(fila.get("stock_actual"), unidad),
                "minimo_txt": _con_unidad(fila.get("stock_minimo"), unidad),
            }
        )
    return pd.DataFrame(registros)


def _ordenar(filas: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return sorted(
        filas,
        key=lambda f: (
            ORDEN_ESTADO.get(str(f.get("estado")), 9),
            _pct_minimo(f),
            str(f.get("nombre") or "").casefold(),
        ),
    )


def render_alertas() -> None:
    """Renderiza las alertas de stock del alcance del usuario."""
    user = st.session_state.get("user") or {}
    es_admin = user.get("rol") == ADMINISTRADOR
    area = area_visible(user.get("area_asignada"))

    if es_admin:
        page_header(
            "Alertas de stock",
            "Productos que requieren atención en todas las áreas.",
        )
        alcance = "Vista global · todas las áreas"
        sin_datos = (
            "Aún no hay productos registrados. Cuando agregues productos, "
            "aquí verás los que estén sin stock, críticos o bajos."
        )
    else:
        subtitulo = (
            f"Productos que requieren atención en tu área · {area}"
            if area
            else "Productos que requieren atención en tu área"
        )
        page_header("Alertas de stock", subtitulo)
        alcance = f"Tu área · {area}" if area else "Área no asignada"
        sin_datos = (
            "Aún no hay movimientos en tu área. Cuando se registren entradas, "
            "aquí verás los productos sin stock, críticos o bajos."
        )

    st.markdown(
        f'<div class="ink-scope">{escape(alcance)}</div>',
        unsafe_allow_html=True,
    )

    if not es_admin and not area:
        mostrar_error(
            AuthorizationError(
                "Tu cuenta no tiene un área válida asignada. Contacta al administrador."
            )
        )
        return

    try:
        with cargando("Calculando alertas de stock…"):
            resumen = resumen_alertas(usuario=user)
    except (ErrorDatos, AuthorizationError) as exc:
        mostrar_error(exc, prefijo="No se pudieron calcular las alertas.")
        boton_reintentar("alertas")
        return

    # ── Filtros ────────────────────────────────────────────────────────────
    col_estado, col_area = st.columns([3, 2])
    with col_estado:
        estados = st.multiselect(
            "Estado de stock",
            list(ORDEN_ESTADO),
            default=list(ORDEN_ESTADO),
            key="alertas_filtro_estado",
            placeholder="Elige uno o más estados",
        )
    with col_area:
        if es_admin:
            opciones_area = [TODAS_LAS_AREAS] + list(resumen.get("areas") or [])
            if any(f.get("area") == "Sin área" for f in resumen["alertas_por_area"]):
                opciones_area.append("Sin área")
            area_sel = st.selectbox(
                "Área", opciones_area, key="alertas_filtro_area"
            )
        else:
            area_sel = st.selectbox(
                "Área", [area], disabled=True, key="alertas_filtro_area_operario"
            )

    if es_admin and area_sel == TODAS_LAS_AREAS:
        # Vista global: estado según el stock total del producto.
        base = list(resumen["alertas"])
        por_area = False
        recuperados = list(resumen["recuperados"])
    elif es_admin:
        # Un área: estado según el stock de esa área contra el mínimo.
        base = [f for f in resumen["alertas_por_area"] if f.get("area") == area_sel]
        por_area = True
        recuperados = [f for f in resumen["recuperados"] if f.get("area") == area_sel]
    else:
        base = list(resumen["alertas"])
        por_area = False
        recuperados = list(resumen["recuperados"])

    filas = _ordenar([f for f in base if f.get("estado") in estados])

    def _cuenta(estado: str) -> int:
        return sum(1 for f in base if f.get("estado") == estado)

    metric_grid(
        [
            {
                "label": "Sin stock",
                "value": fmt_cantidad(_cuenta("Sin stock")),
                "hint": "Sin existencias registradas.",
                "tone": "muted",
            },
            {
                "label": "Críticos",
                "value": fmt_cantidad(_cuenta("Crítico")),
                "hint": "Bajo el 70% del mínimo.",
                "tone": "red",
            },
            {
                "label": "Bajos",
                "value": fmt_cantidad(_cuenta("Bajo")),
                "hint": "Entre 70% y menos del mínimo.",
                "tone": "amber",
            },
            {
                "label": "Recuperados hoy",
                "value": fmt_cantidad(len(recuperados)),
                "hint": "Entradas de hoy que dejaron el producto sobre el mínimo.",
                "tone": "green",
            },
        ]
    )

    nota_area = (
        f" En «{escape(area_sel)}» el estado se calcula con el stock de esa área."
        if por_area
        else ""
    )
    st.markdown(
        '<div class="ink-data-note">'
        f"Alertas calculadas al {escape(fmt_fecha_larga(resumen.get('fecha')))}. "
        "El gráfico muestra el stock de cada producto como porcentaje de su "
        "mínimo, para comparar productos con unidades distintas."
        f"{nota_area}"
        "</div>",
        unsafe_allow_html=True,
    )

    # ── Gráfico + tabla unificados ─────────────────────────────────────────
    if resumen["total_productos"] == 0:
        mostrar_vacio(sin_datos)
    elif not estados:
        mostrar_vacio("Elige al menos un estado de stock para ver las alertas.")
    elif not filas:
        mostrar_vacio(
            "No hay productos con los filtros elegidos. "
            "Todos están en o sobre su mínimo."
        )
    else:
        grafico_alertas(
            _datos_grafico(filas, por_area),
            titulo=f"Productos en alerta ({len(filas)})",
        )
        st.markdown(
            f'<div class="ink-table-meta"><span>{len(filas)} producto(s)</span></div>',
            unsafe_allow_html=True,
        )
        st.markdown(_tabla_alertas(filas), unsafe_allow_html=True)

    with st.expander(f"Recuperados hoy ({len(recuperados)})"):
        st.caption(
            "Entradas del día que dejaron un producto en o sobre su mínimo, "
            "partiendo de una situación bajo el mínimo. Es un cálculo del día "
            "y no un estado almacenado."
        )
        if recuperados:
            st.markdown(_tabla_alertas(recuperados, True), unsafe_allow_html=True)
        else:
            mostrar_vacio(
                "Hoy no se han registrado entradas que recuperen un producto "
                "desde bajo su mínimo."
            )
