"""Pantalla unificada de movimientos de inventario.

La importación desde Excel es la vía principal: permite cargar varios
movimientos con vista previa y confirmación. El registro manual queda como
alternativa para movimientos puntuales. Ambos usan las mismas validaciones y
el mismo stock calculado desde el historial. Un operario solo opera y consulta
su área; el administrador puede elegir cualquier área.
"""
from __future__ import annotations

from datetime import timedelta, datetime
from html import escape
from typing import Any, Dict, List, Optional, Set

import streamlit as st

from core.tiempo import hoy_chile, ahora_chile
from core.utils import formatear_rut
from core.exceptions import AuthorizationError
from data.catalogos import area_id, listar_areas, listar_tipos_movimiento, listar_proveedores
from data.errors import ErrorDatos
from data.inventario import productos_por_area, stock_actual
from data.movimientos import historial_movimientos, registrar_movimiento
from data.permisos import ADMINISTRADOR
from data.productos import listar_productos
from ui.feedback import boton_reintentar, cargando, mostrar_error, mostrar_vacio
from ui.format import (
    area_visible,
    fmt_cantidad,
    fmt_clp,
    fmt_fecha_hora,
    fmt_fecha_larga,
)
from ui.layout import page_header, status_badge
from views.importacion_inventario import render_importacion_inventario
from ui.state import VISTA_FACTURA
from views.factura import render_factura

TONOS_TIPO = {
    "entrada": "green",
    "salida": "red",
    "merma": "amber",
    "ajuste positivo": "green",
    "ajuste negativo": "red",
}


def _nombre_producto(producto: Dict[str, Any]) -> str:
    nombre = str(producto.get("nombre_producto") or "Sin nombre").strip()
    categoria = str(producto.get("categoria") or "").strip()
    return f"{nombre} · {categoria}" if categoria else nombre


def productos_del_area(
    productos: List[Dict[str, Any]],
    id_area: Optional[int],
    por_area: Dict[int, Set[int]],
) -> List[Dict[str, Any]]:
    """Productos que corresponden a un área.

    Incluye los que ya tienen movimientos en esa área y los que aún no tienen
    movimientos en ninguna (productos nuevos), para poder darles su primera
    entrada. Sin área elegida devuelve todos.
    """
    if id_area is None:
        return list(productos)
    del_area = por_area.get(int(id_area), set())
    con_area = set().union(*por_area.values()) if por_area else set()
    resultado = []
    for producto in productos:
        try:
            id_producto = int(producto.get("id_producto"))
        except (TypeError, ValueError):
            continue
        if id_producto in del_area or id_producto not in con_area:
            resultado.append(producto)
    return resultado


def _costo_inicial(producto: Dict[str, Any]) -> float:
    """Costo base del producto como valor inicial del formulario."""
    try:
        costo = float(producto.get("costo_base") or 0)
    except (TypeError, ValueError):
        return 0.0
    return costo if costo >= 0 else 0.0


def _tono_tipo(tipo: str, factor: int) -> str:
    return TONOS_TIPO.get(tipo.strip().casefold(), "green" if factor > 0 else "red")


def _consumir_confirmacion() -> None:
    confirmacion = st.session_state.pop("mov_confirmacion", None)
    if confirmacion:
        st.success(str(confirmacion))


def _reset_formulario() -> None:
    if st.session_state.pop("mov_reset", False):
        st.session_state.pop("mov_cantidad", None)
        st.session_state.pop("mov_observacion", None)


def _preview_stock(
    stock: float,
    cantidad: int,
    factor: int,
    unidad: str,
    nombre_area: str,
) -> None:
    resultante = stock + (factor * cantidad)
    signo = "+" if factor > 0 else "−"
    clase = "ink-stock-preview-value--danger" if resultante < 0 else "ink-stock-preview-value--ok"
    unidad_texto = f" {unidad}" if unidad else ""

    st.markdown(
        '<div class="ink-stock-preview">'
        "<div>"
        '<div class="ink-stock-preview-label">Stock actual en '
        f"{escape(nombre_area)}</div>"
        f'<div class="ink-stock-preview-value">{escape(fmt_cantidad(stock))}'
        f"{escape(unidad_texto)}</div>"
        "</div>"
        "<div>"
        '<div class="ink-stock-preview-label">Después del movimiento</div>'
        f'<div class="ink-stock-preview-value {clase}">'
        f"{escape(fmt_cantidad(resultante))}{escape(unidad_texto)}</div>"
        f'<div class="ink-stock-preview-detail">{escape(signo)}'
        f"{escape(fmt_cantidad(cantidad))}{escape(unidad_texto)}</div>"
        "</div>"
        "</div>",
        unsafe_allow_html=True,
    )
    if resultante < 0:
        st.warning(
            "La cantidad supera el stock disponible en el área. "
            "El movimiento será rechazado hasta ajustar la cantidad."
        )


def _render_registro(
    user: Dict[str, Any],
    productos: List[Dict[str, Any]],
    tipos: List[Dict[str, Any]],
    areas: List[Dict[str, Any]],
    es_admin: bool,
) -> None:
    if not productos:
        mostrar_vacio(
            "No hay productos activos para registrar movimientos. "
            "Cuando existan productos en Administración, podrás registrar "
            "entradas, salidas, mermas y ajustes."
        )
        return
    if not tipos:
        mostrar_vacio(
            "No hay tipos de movimiento activos en el catálogo. "
            "Contacta al administrador para habilitarlos."
        )
        return

    area_fija = area_visible(user.get("area_asignada"))

    try:
        proveedores = listar_proveedores()
    except ErrorDatos as exc:
        proveedores = []
        mostrar_error(exc, prefijo="No se pudieron consultar los proveedores.")

    with st.container(border=True, key="ink-panel-mov-registro"):
        st.markdown(
            '<div class="ink-panel-head">'
            '<div class="ink-panel-title">Registrar movimiento manual</div>'
            '<div class="ink-panel-desc">Para cargas masivas usa «Importar desde Excel».</div>'
            "</div>",
            unsafe_allow_html=True,
        )

        # ── Fila 1: dónde, qué y cuál producto ─────────────────────────────
        col_area, col_tipo, col_producto = st.columns([1.1, 1.1, 1.8], gap="medium")
        with col_area:
            if es_admin:
                area_elegida = st.selectbox(
                    "Área del movimiento",
                    areas,
                    index=None,
                    placeholder="Selecciona un área",
                    format_func=lambda area: str(area.get("nombre_area") or "Sin nombre"),
                    key="mov_area",
                )
                if area_elegida is None:
                    id_area = None
                    nombre_area = ""
                else:
                    id_area = int(area_elegida.get("id_area"))
                    nombre_area = str(area_elegida.get("nombre_area") or "Sin área")
            else:
                id_area = area_id(area_fija, areas)
                nombre_area = area_fija or "Área no asignada"
                st.selectbox(
                    "Área del movimiento",
                    [nombre_area],
                    disabled=True,
                    key="mov_area_fija",
                    help="Registras siempre en tu área asignada.",
                )
        with col_tipo:
            tipo_elegido = st.selectbox(
                "Tipo de movimiento",
                tipos,
                format_func=lambda tipo: str(tipo.get("tipo_movimiento") or "Sin tipo"),
                key="mov_tipo",
            )
        with col_producto:
            ver_todos = st.session_state.get("mov_ver_todos", False)
            opciones_producto = productos
            if id_area is not None and not ver_todos:
                try:
                    por_area = productos_por_area(usuario=user)
                except (ErrorDatos, AuthorizationError):
                    por_area = {}
                opciones_producto = productos_del_area(productos, id_area, por_area)
                if not opciones_producto:
                    opciones_producto = productos
            producto = st.selectbox(
                "Producto",
                opciones_producto,
                format_func=_nombre_producto,
                key=f"mov_producto_{id_area if not ver_todos else 'todos'}",
                help=(
                    "Muestra los productos que ya se mueven en el área elegida "
                    "y los productos nuevos sin movimientos. Marca «Ver todos "
                    "los productos» para elegir uno de otra área."
                ),
            )
            st.checkbox(
                "Ver todos los productos",
                key="mov_ver_todos",
                disabled=id_area is None,
            )

        id_tipo = int(tipo_elegido.get("id_tipo_movimiento"))
        nombre_tipo = str(tipo_elegido.get("tipo_movimiento") or "Movimiento")
        try:
            factor = int(tipo_elegido.get("factor_stock"))
        except (TypeError, ValueError):
            factor = 0
        id_producto = int(producto.get("id_producto"))
        unidad = str(producto.get("unidad_medida") or "").strip()

        # ── Fila 2: cantidades y proveedor ─────────────────────────────────
        col_cantidad, col_costo, col_proveedor = st.columns([1, 1, 2], gap="medium")
        with col_cantidad:
            cantidad = st.number_input(
                f"Cantidad{f' ({unidad})' if unidad else ''}",
                min_value=0,
                step=1,
                value=0,
                format="%d",
                key="mov_cantidad",
                help="La cantidad debe ser un entero mayor que cero.",
            )
        with col_costo:
            costo_unitario = st.number_input(
                "Costo unitario (CLP)",
                min_value=0.0,
                step=100.0,
                format="%.2f",
                value=_costo_inicial(producto),
                key=f"mov_costo_{id_producto}",
                help=(
                    "Costo por unidad. Se inicia con el costo base del producto y "
                    "queda guardado en el movimiento."
                ),
            )
        with col_proveedor:
            proveedor = st.selectbox(
                "Proveedor (opcional)", [None] + proveedores,
                format_func=lambda p: "Sin proveedor" if p is None else str(p.get("nombre_proveedor") or p.get("rut_proveedor") or ""),
                key="mov_proveedor",
            )

        # ── Fila 3: fecha, hora y observaciones ────────────────────────────
        col_fecha, col_hora, col_obs = st.columns([1, 1, 2], gap="medium")
        with col_fecha:
            fecha_movimiento = st.date_input(
                "Fecha real del movimiento", value=hoy_chile(),
                format="DD/MM/YYYY", key="mov_fecha_real",
                help="Sugerida: hoy. Puedes cambiarla.",
            )
        with col_hora:
            hora_movimiento = st.time_input(
                "Hora real del movimiento", value=ahora_chile().time().replace(second=0, microsecond=0),
                step=60, key="mov_hora_real",
            )
        with col_obs:
            observacion = st.text_area(
                "Observaciones",
                placeholder="Opcional: motivo, proveedor, evento o detalle del ajuste.",
                key="mov_observacion",
                height=68,
            )
        clasificacion = nombre_tipo.strip().casefold()
        if clasificacion == "salida":
            efecto = "Cuenta como consumo de insumos en la jornada."
        elif clasificacion == "merma":
            efecto = "Cuenta como pérdida (merma) en el costo de la jornada."
        elif clasificacion.startswith("ajuste"):
            efecto = "Corrige existencias; no es gasto de jornada."
        elif clasificacion == "entrada":
            efecto = "Aumenta el inventario; no es gasto de jornada."
        else:
            efecto = ""

        # ── Resumen y registro ─────────────────────────────────────────────
        if id_area is None:
            st.info(
                "Selecciona el área del movimiento para ver el stock resultante "
                "y habilitar el registro."
            )
        else:
            with cargando("Calculando stock del área…"):
                try:
                    stock = stock_actual(id_producto, id_area, usuario=user)
                except (ErrorDatos, AuthorizationError) as exc:
                    mostrar_error(exc, prefijo="No se pudo consultar el stock del área.")
                    return
            _preview_stock(stock, int(cantidad), factor, unidad, nombre_area)

        rut = formatear_rut(user.get("rut_usuario")) if user.get("rut_usuario") else ""
        nombre_usuario = str(user.get("nombre_usuario") or "Usuario").strip()
        st.caption(
            " · ".join(
                parte
                for parte in (
                    f"{nombre_tipo}: {efecto}" if efecto else "",
                    "La jornada comienza a las 06:00",
                    f"Responsable: {nombre_usuario} ({rut or 'sin RUT'})",
                )
                if parte
            )
        )

        registrar = st.button(
            f"Registrar {nombre_tipo.lower()}",
            key="mov_registrar",
            type="primary",
            width="stretch",
            disabled=id_area is None,
        )

    if registrar and id_area is not None:
        try:
            with st.spinner("Registrando movimiento…"):
                resultado = registrar_movimiento(
                    id_producto=id_producto,
                    id_tipo_movimiento=id_tipo,
                    cantidad=cantidad,
                    id_area=id_area,
                    costo_unitario=costo_unitario,
                    observacion=observacion,
                    fecha_hora_movimiento=datetime.combine(fecha_movimiento, hora_movimiento).isoformat(timespec="seconds"),
                    rut_proveedor=str(proveedor["rut_proveedor"]) if proveedor else None,
                    usuario=user,
                )
        except (ErrorDatos, AuthorizationError) as exc:
            mostrar_error(exc, prefijo="No se pudo registrar el movimiento.")
            return

        signo = "+" if resultado["factor"] > 0 else "−"
        unidad_texto = f" {resultado['unidad']}" if resultado["unidad"] else ""
        st.session_state["mov_confirmacion"] = (
            f"Movimiento registrado · {resultado['tipo']}: {signo}"
            f"{fmt_cantidad(resultado['cantidad'])}{unidad_texto} de "
            f"{resultado['producto']} en {resultado['area']}. "
            f"Stock actualizado: {fmt_cantidad(resultado['stock_nuevo'])}"
            f"{unidad_texto}. "
            f"Costo unitario: {fmt_clp(resultado.get('costo_unitario'))}."
        )
        st.session_state["mov_reset"] = True
        st.rerun()


def _tabla_historial(filas: List[Dict[str, Any]]) -> str:
    cuerpo = []
    for fila in filas:
        factor = int(fila.get("factor") or 0)
        cantidad = float(fila.get("cantidad") or 0)
        signo = "+" if factor > 0 else "−" if factor < 0 else ""
        clase = "is-pos" if factor > 0 else "is-neg" if factor < 0 else ""
        unidad = str(fila.get("unidad") or "")
        unidad_texto = f" {unidad}" if unidad else ""
        observacion = str(fila.get("observacion") or "").strip() or "—"
        usuario = str(fila.get("usuario") or "Sin usuario")
        rut = formatear_rut(fila.get("rut_usuario")) if fila.get("rut_usuario") else ""
        rut_html = (
            f'<div class="ink-muted">{escape(rut)}</div>' if rut else ""
        )
        costo_unitario = fila.get("costo_unitario")
        fecha_real = fila.get("fecha_hora_movimiento")

        cuerpo.append(
            "<tr>"
            f'<td class="is-date">{escape(fmt_fecha_hora(fecha_real) if fecha_real else "Sin hora declarada")}</td>'
            f'<td><span class="ink-product-name">'
            f'{escape(str(fila.get("producto") or "—"))}</span></td>'
            f"<td>{status_badge(fila.get('tipo'), _tono_tipo(str(fila.get('tipo') or ''), factor))}</td>"
            f'<td class="is-num"><span class="ink-delta {clase}">{escape(signo)}'
            f'{escape(fmt_cantidad(cantidad))}{escape(unidad_texto)}</span></td>'
            f'<td class="is-num">'
            f'{escape(fmt_clp(costo_unitario) if costo_unitario is not None else "—")}'
            "</td>"
            f"<td>{escape(str(fila.get('area') or 'Sin área'))}</td>"
            f'<td><span class="ink-product-name">{escape(usuario)}</span>'
            f"{rut_html}</td>"
            f'<td class="ink-muted">{escape(observacion)}</td>'
            "</tr>"
        )

    return (
        '<div class="ink-table-wrap">'
        '<table class="ink-table">'
        "<thead><tr>"
        "<th>Fecha y hora del movimiento</th><th>Producto</th><th>Tipo</th>"
        "<th class='is-num'>Cantidad</th><th class='is-num'>Costo unit.</th>"
        "<th>Área</th><th>Responsable</th><th>Observación</th>"
        "</tr></thead>"
        f'<tbody>{"".join(cuerpo)}</tbody>'
        "</table>"
        "</div>"
    )


def _render_historial(
    user: Dict[str, Any],
    productos: List[Dict[str, Any]],
    tipos: List[Dict[str, Any]],
    areas: List[Dict[str, Any]],
    es_admin: bool,
) -> None:
    hoy = hoy_chile()
    with st.container(key="ink-filtros-hist"):
        col_texto, col_desde, col_hasta, col_todo = st.columns(
            [2.4, 1, 1, 1], vertical_alignment="bottom"
        )
        with col_texto:
            texto = st.text_input(
                "Buscar",
                placeholder="Producto, área, tipo, responsable u observación",
                key="hist_texto",
            )
        with col_todo:
            todo = st.toggle(
                "Todo el historial",
                key="hist_todo",
                help="Ignora el rango de fechas y muestra los últimos movimientos.",
            )
        with col_desde:
            desde = st.date_input(
                "Desde",
                value=hoy - timedelta(days=30),
                format="DD/MM/YYYY",
                key="hist_desde",
                disabled=todo,
            )
        with col_hasta:
            hasta = st.date_input(
                "Hasta", value=hoy, format="DD/MM/YYYY", key="hist_hasta",
                disabled=todo,
            )

        col_producto, col_tipo, col_area = st.columns([2.4, 1, 2])
        with col_producto:
            producto_filtro = st.selectbox(
                "Producto",
                [None] + productos,
                format_func=lambda producto: (
                    "Todos los productos"
                    if producto is None
                    else _nombre_producto(producto)
                ),
                key="hist_producto",
            )
        with col_tipo:
            tipo_filtro = st.selectbox(
                "Tipo",
                [None] + tipos,
                format_func=lambda tipo: (
                    "Todos los tipos"
                    if tipo is None
                    else str(tipo.get("tipo_movimiento") or "Sin tipo")
                ),
                key="hist_tipo",
            )

        area_filtro = None
        if es_admin:
            with col_area:
                area_sel = st.selectbox(
                    "Área",
                    [None] + areas,
                    format_func=lambda area: (
                        "Todas las áreas"
                        if area is None
                        else str(area.get("nombre_area") or "Sin área")
                    ),
                    key="hist_area",
                )
                if area_sel is not None:
                    area_filtro = int(area_sel.get("id_area"))

    id_producto = (
        int(producto_filtro.get("id_producto"))
        if producto_filtro is not None
        else None
    )
    id_tipo = (
        int(tipo_filtro.get("id_tipo_movimiento"))
        if tipo_filtro is not None
        else None
    )

    try:
        with cargando("Cargando historial…"):
            filas = historial_movimientos(
                desde=None if todo else desde,
                hasta=None if todo else hasta,
                id_producto=id_producto,
                id_tipo_movimiento=id_tipo,
                id_area=area_filtro,
                texto=texto,
                limite=300,
                usuario=user,
            )
    except (ErrorDatos, AuthorizationError) as exc:
        mostrar_error(exc, prefijo="No se pudo cargar el historial.")
        boton_reintentar("historial")
        return

    if not filas:
        rango_por_defecto = (
            not todo
            and desde == hoy - timedelta(days=30)
            and hasta == hoy
        )
        hay_filtros = bool(
            (texto or "").strip()
            or producto_filtro is not None
            or tipo_filtro is not None
            or area_filtro is not None
            or not rango_por_defecto
        )
        if hay_filtros:
            mostrar_vacio(
                "No hay movimientos que coincidan con los filtros. "
                "Prueba con otro rango de fechas, producto o término de búsqueda."
            )
        else:
            mostrar_vacio(
                "Aún no hay movimientos registrados. Cuando se registren "
                "entradas, salidas, mermas o ajustes, aparecerán aquí con su "
                "fecha, responsable y observaciones."
            )
        return

    st.markdown(
        '<div class="ink-table-meta">'
        f"<span>{len(filas)} movimiento(s)</span>"
        "<span>+ suma al stock · − resta</span>"
        "</div>",
        unsafe_allow_html=True,
    )
    st.markdown(_tabla_historial(filas), unsafe_allow_html=True)
    if len(filas) >= 300:
        st.caption(
            "Se muestran los 300 movimientos más recientes. Acota el rango de "
            "fechas para ver otros resultados."
        )


VISTA_IMPORTAR = "Importar movimientos (Excel)"
VISTA_REGISTRAR = "Registrar movimiento manual"
VISTA_HISTORIAL = "Historial"
VISTAS = {
    VISTA_IMPORTAR: ":material/upload_file: Importar desde Excel",
    VISTA_FACTURA: ":material/photo_camera: Foto de boleta o factura",
    VISTA_REGISTRAR: ":material/edit_note: Registrar manual",
    VISTA_HISTORIAL: ":material/history: Historial",
}


def render_movimientos() -> None:
    """Renderiza el registro y el historial de movimientos."""
    user = st.session_state.get("user") or {}
    es_admin = user.get("rol") == ADMINISTRADOR
    area = area_visible(user.get("area_asignada"))

    if es_admin:
        alcance = "Todas las áreas"
    else:
        alcance = f"Tu área · {area}" if area else "Área no asignada"

    page_header(
        "Movimientos",
        "Importa desde Excel, ingresa facturas o registra entradas, salidas, mermas y ajustes.",
        scope=alcance,
    )
    _consumir_confirmacion()
    _reset_formulario()

    if not es_admin and not area:
        mostrar_error(
            AuthorizationError(
                "Tu cuenta no tiene un área válida asignada. Contacta al administrador."
            )
        )
        return

    try:
        with cargando("Cargando catálogos…"):
            productos = listar_productos(solo_activos=True)
            tipos = listar_tipos_movimiento()
            areas = listar_areas()
    except (ErrorDatos, AuthorizationError) as exc:
        mostrar_error(exc, prefijo="No se pudieron cargar los catálogos.")
        boton_reintentar("movimientos")
        return

    with st.container(key="ink-acciones-mov"):
        vista = st.segmented_control(
            "Vista",
            list(VISTAS),
            default=VISTA_IMPORTAR,
            format_func=lambda opcion: VISTAS[opcion],
            label_visibility="collapsed",
            key="mov_vista",
            width="stretch",
        ) or VISTA_IMPORTAR

    if vista == VISTA_IMPORTAR:
        render_importacion_inventario(user)
    elif vista == VISTA_FACTURA:
        render_factura(user, productos, areas, es_admin)
    elif vista == VISTA_REGISTRAR:
        if es_admin and not areas:
            mostrar_vacio(
                "No hay áreas activas para registrar movimientos. "
                "Contacta al administrador."
            )
            return
        _render_registro(user, productos, tipos, areas, es_admin)
    else:
        _render_historial(user, productos, tipos, areas, es_admin)
