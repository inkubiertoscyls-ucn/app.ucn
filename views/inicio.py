"""Dashboard de inicio de INKubiertos.

Muestra indicadores reales del inventario visible para el usuario, el valor
estimado y los movimientos recientes. No crea ni modifica datos.
"""
from __future__ import annotations

from html import escape
from typing import Any, Dict, List, Optional

import streamlit as st

from core.tiempo import ahora_chile, hoy_chile
from core.utils import formatear_rut
from core.exceptions import AuthorizationError
from data.catalogos import listar_areas, listar_tipos_movimiento
from data.errors import ErrorDatos
from data.inventario import inventario_visible, resumen_inventario, ultimos_movimientos
from data.productos import listar_productos
from ui.feedback import boton_reintentar, cargando, mostrar_error, mostrar_vacio
from ui.format import (
    area_visible,
    fmt_cantidad,
    fmt_clp,
    fmt_fecha_hora,
    fmt_fecha_larga,
)
from ui.layout import hero_header, metric_grid, status_badge

ADMINISTRADOR = "Administrador"


def _numero(value: Any) -> Optional[float]:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _id_int(value: Any) -> Optional[int]:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _panel_valor(resumen: Dict[str, Any]) -> str:
    total = int(resumen.get("total_productos") or 0)
    valor = resumen.get("valor_estimado")
    con_costo = int(resumen.get("productos_con_costo") or 0)
    valorizados = int(resumen.get("productos_valorizados") or 0)

    if valor is not None:
        valor_html = f'<div class="ink-panel-value">{escape(fmt_clp(valor))}</div>'
        pista = (
            f"Calculado con {valorizados} de {total} productos con costo base "
            "y stock positivo. Los productos sin costo se excluyen."
        )
    else:
        valor_html = (
            '<div class="ink-panel-value ink-panel-value--muted">—</div>'
        )
        if total == 0:
            pista = "Aún no hay productos registrados para valorizar."
        elif con_costo == 0:
            pista = (
                "Ningún producto tiene costo base registrado. El valor aparecerá "
                "cuando existan costos y existencias válidas."
            )
        else:
            pista = (
                "Los productos con costo registrado no tienen existencias "
                "positivas para valorizar."
            )

    return (
        '<div class="ink-panel ink-panel--value">'
        '<div class="ink-panel-label">Valor estimado del inventario</div>'
        f"{valor_html}"
        f'<div class="ink-panel-hint">{escape(pista)}</div>'
        "</div>"
    )


def _panel_actualizacion(ultimo: Optional[Dict[str, Any]]) -> str:
    ahora = ahora_chile()
    sello = ahora.strftime("%d/%m/%Y · %H:%M")

    if ultimo:
        fecha_movimiento = fmt_fecha_hora(ultimo.get("fecha_hora_registro"))
        detalle = (
            f"Último movimiento: {fecha_movimiento}"
            if fecha_movimiento != "—"
            else "Último movimiento sin fecha registrada."
        )
    else:
        detalle = "Sin movimientos registrados."

    return (
        '<div class="ink-panel">'
        '<div class="ink-panel-label">Última actualización</div>'
        f'<div class="ink-panel-stamp">{escape(sello)}</div>'
        '<div class="ink-panel-hint">Datos de Supabase, se actualizan cada minuto.</div>'
        f'<div class="ink-panel-hint">{escape(detalle)}</div>'
        "</div>"
    )


def _mapas_movimientos(
    productos: List[Dict[str, Any]],
    areas: List[Dict[str, Any]],
    tipos: List[Dict[str, Any]],
) -> tuple[Dict[int, str], Dict[int, str], Dict[int, Dict[str, Any]]]:
    mapa_productos = {
        id_producto: str(producto.get("nombre_producto") or "Sin nombre")
        for producto in productos
        if (id_producto := _id_int(producto.get("id_producto"))) is not None
    }
    mapa_areas = {
        id_area: str(area.get("nombre_area") or "Sin área")
        for area in areas
        if (id_area := _id_int(area.get("id_area"))) is not None
    }
    mapa_tipos = {
        id_tipo: tipo
        for tipo in tipos
        if (id_tipo := _id_int(tipo.get("id_tipo_movimiento"))) is not None
    }
    return mapa_productos, mapa_areas, mapa_tipos


def _tabla_movimientos(
    movimientos: List[Dict[str, Any]],
    mapa_productos: Dict[int, str],
    mapa_areas: Dict[int, str],
    mapa_tipos: Dict[int, Dict[str, Any]],
    mapa_unidades: Optional[Dict[int, str]] = None,
) -> str:
    filas = []
    for movimiento in movimientos:
        id_producto = _id_int(movimiento.get("id_producto"))
        id_area = _id_int(movimiento.get("id_area"))
        id_tipo = _id_int(movimiento.get("id_tipo_movimiento"))

        producto = mapa_productos.get(id_producto) if id_producto is not None else None
        area = mapa_areas.get(id_area) if id_area is not None else None
        tipo = mapa_tipos.get(id_tipo) if id_tipo is not None else None
        tipo = tipo or {}
        producto = producto or "Producto sin identificar"
        area = area or "Sin área"
        nombre_tipo = str(tipo.get("tipo_movimiento") or "Sin tipo")

        factor = _numero(tipo.get("factor_stock"))
        tono = "green" if factor == 1 else "red" if factor == -1 else "muted"
        cantidad = _numero(movimiento.get("cantidad"))
        if cantidad is None:
            cantidad_texto = "—"
        elif factor == 1:
            cantidad_texto = f"+{fmt_cantidad(abs(cantidad))}"
        elif factor == -1:
            cantidad_texto = f"−{fmt_cantidad(abs(cantidad))}"
        else:
            cantidad_texto = fmt_cantidad(cantidad)
        unidad = (mapa_unidades or {}).get(id_producto, "")
        if cantidad is not None and unidad:
            cantidad_texto = f"{cantidad_texto} {unidad}"

        fecha = fmt_fecha_hora(movimiento.get("fecha_hora_registro"))
        rut_crudo = movimiento.get("rut_usuario")
        rut = formatear_rut(rut_crudo) if rut_crudo else "—"

        filas.append(
            "<tr>"
            f'<td class="is-date">{escape(fecha)}</td>'
            f'<td><span class="ink-product-name">{escape(producto)}</span></td>'
            f"<td>{status_badge(nombre_tipo, tono)}</td>"
            f'<td class="is-num">{escape(cantidad_texto)}</td>'
            f"<td>{escape(area)}</td>"
            f'<td class="is-date">{escape(rut)}</td>'
            "</tr>"
        )

    return (
        '<div class="ink-table-wrap">'
        '<table class="ink-table">'
        "<thead><tr>"
        "<th>Fecha</th><th>Producto</th><th>Tipo</th>"
        "<th class='is-num'>Cantidad</th><th>Área</th><th>Usuario</th>"
        "</tr></thead>"
        f'<tbody>{"".join(filas)}</tbody>'
        "</table>"
        "</div>"
    )


DIAS_SEMANA = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
ESTADOS_ATENCION = {"Sin stock": "muted", "Crítico": "red", "Bajo": "amber"}
ORDEN_ATENCION = {"Sin stock": 0, "Crítico": 1, "Bajo": 2}
MAX_FICHAS = 12


def _saludo(hora: int) -> str:
    if 6 <= hora < 12:
        return "Buenos días"
    if 12 <= hora < 20:
        return "Buenas tardes"
    return "Buenas noches"


def _pct_minimo(fila: Dict[str, Any]) -> Optional[float]:
    stock = _numero(fila.get("stock_actual")) or 0.0
    minimo = _numero(fila.get("stock_minimo")) or 0.0
    if minimo <= 0:
        return None
    return max(0.0, stock / minimo * 100)


def _ficha_producto(fila: Dict[str, Any]) -> str:
    estado = str(fila.get("estado") or "")
    tono = ESTADOS_ATENCION.get(estado, "muted")
    pct = _pct_minimo(fila)
    pct_texto = f"{pct:.0f}%" if pct is not None else "—"
    barra = min(100.0, pct or 0.0)
    unidad = str(fila.get("unidad") or "").strip()
    unidad = "" if unidad == "—" else unidad
    sufijo = f" {unidad}" if unidad else ""
    return (
        f'<div class="ink-ficha ink-ficha--{tono}">'
        '<div class="ink-ficha-top">'
        f'<span class="ink-ficha-nombre">{escape(str(fila.get("nombre") or "Sin nombre"))}</span>'
        f"{status_badge(estado, tono)}"
        "</div>"
        f'<div class="ink-ficha-pct">{escape(pct_texto)}</div>'
        '<div class="ink-ficha-label">de su stock mínimo</div>'
        f'<div class="ink-ficha-barra"><span style="width:{barra:.0f}%"></span></div>'
        '<div class="ink-ficha-detalle">'
        f"Stock {escape(fmt_cantidad(fila.get('stock_actual')))}{escape(sufijo)} · "
        f"Mínimo {escape(fmt_cantidad(fila.get('stock_minimo')))}{escape(sufijo)}"
        "</div>"
        "</div>"
    )


def _render_inicio_operario(user: Dict[str, Any], area: str) -> None:
    """Inicio simple del operario: bienvenida y productos a atender."""
    ahora = ahora_chile()
    hoy = hoy_chile()
    nombre = str(user.get("nombre_usuario") or "").strip().split(" ")[0] or "Hola"
    fecha = f"{DIAS_SEMANA[hoy.weekday()]} {fmt_fecha_larga(hoy)}"
    area_html = (
        f'<div class="ink-bienvenida-area">Tu área · {escape(area)}</div>' if area else ""
    )
    st.markdown(
        '<div class="ink-bienvenida">'
        f'<div class="ink-bienvenida-saludo">{escape(_saludo(ahora.hour))}, '
        f"{escape(nombre)} 👋</div>"
        f'<div class="ink-bienvenida-fecha">Hoy es {escape(fecha)}</div>'
        f"{area_html}"
        "</div>",
        unsafe_allow_html=True,
    )

    if not area:
        mostrar_error(
            AuthorizationError(
                "Tu cuenta no tiene un área válida asignada. Contacta al administrador."
            )
        )
        return

    try:
        with cargando("Revisando los productos de tu área…"):
            filas = inventario_visible(usuario=user)
    except (ErrorDatos, AuthorizationError) as exc:
        mostrar_error(exc, prefijo="No se pudieron cargar los productos de tu área.")
        boton_reintentar("inicio")
        return

    atender = sorted(
        (f for f in filas if f.get("estado") in ESTADOS_ATENCION),
        key=lambda f: (
            ORDEN_ATENCION[f.get("estado")],
            _pct_minimo(f) if _pct_minimo(f) is not None else 0.0,
            str(f.get("nombre") or "").casefold(),
        ),
    )

    st.markdown("## Productos a atender")
    if not filas:
        mostrar_vacio(
            "Aún no hay productos con movimientos en tu área. Cuando se "
            "registren entradas, aquí verás los que necesitan reposición."
        )
        return
    if not atender:
        st.success("Todo en orden: todos los productos de tu área están en o sobre su mínimo.")
        return

    st.caption(
        f"{len(atender)} de {len(filas)} productos de tu área están bajo su "
        "mínimo. Se ordenan del más urgente al menos urgente; el porcentaje "
        "indica cuánto stock queda respecto del mínimo."
    )
    st.markdown(
        '<div class="ink-fichas">'
        + "".join(_ficha_producto(f) for f in atender[:MAX_FICHAS])
        + "</div>",
        unsafe_allow_html=True,
    )
    if len(atender) > MAX_FICHAS:
        st.caption(
            f"Se muestran los {MAX_FICHAS} más urgentes. Revisa la lista "
            "completa en Alertas."
        )


def render_inicio() -> None:
    """Renderiza el dashboard según el rol y el área del usuario."""
    user = st.session_state.get("user") or {}
    es_admin = user.get("rol") == ADMINISTRADOR
    area = area_visible(user.get("area_asignada"))

    if not es_admin:
        _render_inicio_operario(user, area)
        return

    hero_header("Inicio", "Panel general de gestión · todas las áreas")

    try:
        with cargando("Cargando resumen del inventario…"):
            resumen = resumen_inventario(usuario=user)
            movimientos = ultimos_movimientos(8, usuario=user)
            if movimientos:
                # Incluye inactivos: un movimiento reciente puede ser de un
                # producto que se desactivó después.
                productos = listar_productos(solo_activos=False)
                areas = listar_areas()
                tipos = listar_tipos_movimiento()
            else:
                productos, areas, tipos = [], [], []
    except (ErrorDatos, AuthorizationError) as exc:
        mostrar_error(exc, prefijo="No se pudo cargar el inicio.")
        boton_reintentar("inicio")
        return

    metric_grid(
        [
            {
                "label": "Total de productos" if es_admin else "Productos en tu área",
                "value": fmt_cantidad(resumen.get("total_productos")),
                "hint": "Productos activos con stock visible.",
                "tone": "wine",
            },
            {
                "label": "Disponibles",
                "value": fmt_cantidad(resumen.get("disponibles")),
                "hint": "Stock en o sobre el mínimo.",
                "tone": "green",
            },
            {
                "label": "Stock bajo",
                "value": fmt_cantidad(resumen.get("bajos")),
                "hint": "Entre 70% y menos del mínimo.",
                "tone": "amber",
            },
            {
                "label": "Críticos",
                "value": fmt_cantidad(resumen.get("criticos")),
                "hint": "Bajo el 70% del mínimo.",
                "tone": "red",
            },
            {
                "label": "Sin stock",
                "value": fmt_cantidad(resumen.get("sin_stock")),
                "hint": "Sin existencias registradas.",
                "tone": "muted",
            },
        ]
    )

    col_valor, col_actualizacion = st.columns([2, 1], gap="large")
    with col_valor:
        st.markdown(_panel_valor(resumen), unsafe_allow_html=True)
    with col_actualizacion:
        st.markdown(
            _panel_actualizacion(movimientos[0] if movimientos else None),
            unsafe_allow_html=True,
        )

    if int(resumen.get("total_productos") or 0) == 0:
        if es_admin:
            mostrar_vacio(
                "Aún no hay productos registrados. Cuando agregues productos, "
                "verás aquí el total, los estados de stock y el valor estimado "
                "del inventario."
            )
        else:
            mostrar_vacio(
                f"Aún no hay movimientos registrados en tu área ({area}). "
                "Cuando se registren entradas o salidas, verás aquí el resumen "
                "de existencias de tu área."
            )

    st.markdown("## Movimientos recientes")
    if movimientos:
        st.caption(
            "Últimos movimientos de todas las áreas."
            if es_admin
            else "Últimos movimientos de tu área."
        )
        mapa_productos, mapa_areas, mapa_tipos = _mapas_movimientos(
            productos, areas, tipos
        )
        mapa_unidades = {
            id_producto: str(producto.get("unidad_medida") or "").strip()
            for producto in productos
            if (id_producto := _id_int(producto.get("id_producto"))) is not None
        }
        st.markdown(
            _tabla_movimientos(
                movimientos,
                mapa_productos,
                mapa_areas,
                mapa_tipos,
                mapa_unidades,
            ),
            unsafe_allow_html=True,
        )
    else:
        mostrar_vacio(
            "Aún no hay movimientos registrados. Cuando se registren entradas, "
            "salidas o ajustes, aparecerán aquí los últimos movimientos."
        )
