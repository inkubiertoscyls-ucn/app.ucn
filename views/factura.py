"""Ingreso de facturas de compra, con lectura automática de la foto.

Flujo: 1) tomar o subir la foto (o PDF) de la factura; 2) la IA rellena folio,
proveedor, fecha, montos y productos; 3) el usuario revisa, asocia cada línea
a un producto del inventario (o lo registra, si es nuevo) y guarda. Al guardar se crea la factura y una
entrada de inventario por producto, ligada a ella. También se puede ingresar
todo a mano, sin IA.

Es el único lugar donde se registran productos y proveedores nuevos, y solo
cuando los datos vienen de leer la foto o el PDF (no al ingresar a mano).
"""
from __future__ import annotations

from typing import Any, Dict, List

import pandas as pd
import streamlit as st

from core.exceptions import AuthorizationError
from core.facturas import (
    TIPOS_DOCUMENTO,
    normalizar_lectura,
    rut_valido,
    sugerir_producto,
)
from core.tiempo import hoy_chile
from core.utils import formatear_rut
from data.catalogos import area_id, listar_proveedores
from data.errors import DUPLICADO, ESQUEMA, ErrorDatos
from data.facturas import factura_existente, registrar_factura
from data.productos import listar_productos, registrar_producto
from data.proveedores import registrar_proveedor
from services.lector_facturas import (
    LectorFacturaError,
    leer_factura,
    lectura_disponible,
    tipo_archivo,
)
from ui.camara import camara_documento
from ui.feedback import mostrar_error, mostrar_vacio
from ui.format import area_visible, fmt_clp
from views.productos import _categorias, _unidades
from views.proveedores import aviso_telefono_repetido, campos_proveedor

NO_INGRESAR = "— No ingresar esta línea —"
COL_TEXTO = "Texto en la factura"
COL_PRODUCTO = "Producto del inventario"
COL_CANTIDAD = "Cantidad"
COL_COSTO = "Costo unitario neto"

LECTURA_VACIA: Dict[str, Any] = {
    "numero_factura": "",
    "tipo_documento": TIPOS_DOCUMENTO[0],
    "rut_proveedor": None,
    "rut_proveedor_leido": "",
    "razon_social": "",
    "fecha_emision": None,
    "monto_neto": None,
    "monto_iva": None,
    "monto_total": None,
    "items": [],
    "advertencias": [],
}


# ── Estado ────────────────────────────────────────────────────────────────
def _limpiar() -> None:
    for clave in list(st.session_state.keys()):
        if str(clave).startswith("fac_") and clave not in {"fac_upload_id", "fac_confirmacion"}:
            st.session_state.pop(clave, None)
    st.session_state["fac_upload_id"] = int(st.session_state.get("fac_upload_id", 0)) + 1


def _etiquetas_productos(productos: List[Dict[str, Any]]) -> Dict[str, int]:
    """Etiqueta visible → id_producto (sin nombres repetidos)."""
    etiquetas: Dict[str, int] = {}
    for producto in productos:
        try:
            id_producto = int(producto.get("id_producto"))
        except (TypeError, ValueError):
            continue
        nombre = str(producto.get("nombre_producto") or "Producto").strip()
        unidad = str(producto.get("unidad_medida") or "").strip()
        etiqueta = f"{nombre} ({unidad})" if unidad else nombre
        if etiqueta in etiquetas:
            etiqueta = f"{etiqueta} · #{id_producto}"
        etiquetas[etiqueta] = id_producto
    return etiquetas


def _tabla_inicial(lectura: Dict[str, Any], productos: List[Dict[str, Any]], etiquetas: Dict[str, int]) -> pd.DataFrame:
    por_id = {v: k for k, v in etiquetas.items()}
    filas = []
    for item in lectura.get("items") or []:
        id_sugerido, _ = sugerir_producto(item.get("descripcion") or "", productos)
        cantidad = item.get("cantidad")
        filas.append({
            COL_TEXTO: item.get("descripcion") or "",
            COL_PRODUCTO: por_id.get(id_sugerido, NO_INGRESAR),
            COL_CANTIDAD: int(round(cantidad)) if cantidad else 1,
            COL_COSTO: float(item.get("precio_unitario") or 0.0),
        })
    if not filas:
        filas.append({COL_TEXTO: "", COL_PRODUCTO: NO_INGRESAR, COL_CANTIDAD: 1, COL_COSTO: 0.0})
    return pd.DataFrame(filas, columns=[COL_TEXTO, COL_PRODUCTO, COL_CANTIDAD, COL_COSTO])


# ── Paso 1: foto ──────────────────────────────────────────────────────────
def _paso_foto() -> None:
    with st.container(border=True, key="ink-panel-fac-foto"):
        st.markdown(
            '<div class="ink-panel-head">'
            '<div class="ink-panel-title">1 · Foto de la boleta o factura</div>'
            '<div class="ink-panel-desc">Toma una foto o sube la imagen o el PDF. '
            "La IA completa los datos y tú los revisas antes de guardar. Aquí "
            "también se registran los productos y proveedores nuevos.</div>"
            "</div>",
            unsafe_allow_html=True,
        )
        ia = lectura_disponible()
        if not ia:
            st.info(
                "La lectura con IA no está configurada (falta GEMINI_API_KEY en el .env). "
                "Puedes ingresar la factura a mano."
            )

        clave = st.session_state.get("fac_upload_id", 0)
        origen = st.segmented_control(
            "Origen",
            ["Subir archivo", "Usar la cámara"],
            default="Subir archivo",
            label_visibility="collapsed",
            key=f"fac_origen_{clave}",
        ) or "Subir archivo"
        if origen == "Usar la cámara":
            archivo = camara_documento(
                "Foto de la boleta o factura", key=f"fac_camara_{clave}"
            )
        else:
            archivo = st.file_uploader(
                "Imagen o PDF de la factura",
                type=["jpg", "jpeg", "png", "webp", "heic", "pdf"],
                key=f"fac_archivo_{clave}",
                help="Que se vea completa, derecha y con buena luz.",
            )

        col_leer, col_manual = st.columns(2, gap="medium")
        with col_leer:
            leer = st.button(
                "Leer factura con IA",
                type="primary",
                width="stretch",
                disabled=archivo is None or not ia,
                key="fac_leer",
            )
        with col_manual:
            if st.button("Ingresar a mano", width="stretch", key="fac_manual"):
                st.session_state["fac_lectura"] = dict(LECTURA_VACIA, fecha_emision=hoy_chile())
                st.session_state["fac_raw"] = None
                st.rerun()

    if leer and archivo is not None:
        mime = tipo_archivo(getattr(archivo, "name", ""), getattr(archivo, "type", ""))
        try:
            with st.spinner("Leyendo la factura… puede tardar unos segundos"):
                crudo = leer_factura(archivo.getvalue(), mime)
        except LectorFacturaError as exc:
            st.error(str(exc))
            return
        st.session_state["fac_raw"] = crudo
        st.session_state["fac_lectura"] = normalizar_lectura(crudo)
        st.rerun()


# ── Altas desde la foto ───────────────────────────────────────────────────
def _error_alta(exc: Exception, que: str) -> None:
    mostrar_error(exc, prefijo=f"No se pudo registrar el {que}.")
    if getattr(exc, "tipo", None) == DUPLICADO:
        seccion = "Productos" if que == "producto" else "Proveedores"
        st.caption(
            "Si no aparece en la lista puede estar inactivo. Un administrador "
            f"puede activarlo en Administración › {seccion}."
        )


def _alta_proveedor(
    lectura: Dict[str, Any], proveedores: List[Dict[str, Any]], user: Dict[str, Any]
) -> None:
    """Registra el proveedor leído y lo deja elegido en la factura."""
    with st.expander("Registrar este proveedor", expanded=True, icon=":material/person_add:"):
        with st.form(key="fac_form_proveedor"):
            datos = campos_proveedor(
                "fac_prov_nuevo",
                # El campo admite 12 caracteres: un RUT mal leído se recorta.
                rut=(
                    formatear_rut(lectura["rut_proveedor"])
                    if lectura.get("rut_proveedor")
                    else str(lectura.get("rut_proveedor_leido") or "")
                )[:12],
                nombre=str(lectura.get("razon_social") or "")[:150],
            )
            enviado = st.form_submit_button(
                "Registrar proveedor", type="primary", width="stretch"
            )
    if not enviado:
        return
    try:
        creado = registrar_proveedor(
            datos, lectura=st.session_state.get("fac_raw"), usuario=user
        )
    except (ErrorDatos, AuthorizationError) as exc:
        _error_alta(exc, "proveedor")
        return
    rut = rut_valido(creado.get("rut_proveedor") or datos["rut_proveedor"])
    st.session_state["fac_lectura"] = {**lectura, "rut_proveedor": rut}
    # Clave nueva: el selector vuelve a tomar su valor inicial, ya con el alta.
    st.session_state["fac_version_prov"] = st.session_state.get("fac_version_prov", 0) + 1
    aviso = aviso_telefono_repetido(datos["contacto_proveedor"], proveedores, str(rut))
    st.session_state["fac_aviso"] = (
        f"Proveedor «{datos['nombre_proveedor'].strip()}» registrado. {aviso}".strip()
    )
    st.rerun()


def _alta_producto(tabla: pd.DataFrame, user: Dict[str, Any]) -> None:
    """Registra como producto una línea sin asociar y la deja asociada."""
    tabla = tabla.reset_index(drop=True)
    pendientes = [
        i for i, fila in tabla.iterrows()
        if fila.get(COL_PRODUCTO) == NO_INGRESAR
        and pd.notna(fila.get(COL_TEXTO))
        and str(fila.get(COL_TEXTO)).strip()
    ]
    if not pendientes:
        return
    try:
        catalogo = listar_productos(solo_activos=False)
    except (ErrorDatos, AuthorizationError) as exc:
        mostrar_error(exc, prefijo="No se pudo cargar el catálogo.")
        return

    with st.expander(
        f"Registrar productos nuevos ({len(pendientes)} línea(s) sin asociar)",
        expanded=True,
        icon=":material/add_circle:",
    ):
        st.caption(
            "Antes de registrar, revisa en la tabla que el producto no exista ya "
            "con otro nombre."
        )
        version = st.session_state.get("fac_version_tabla", 0)
        indice = st.selectbox(
            "Línea de la boleta",
            pendientes,
            format_func=lambda i: f"{i + 1} · {tabla.at[i, COL_TEXTO]}",
            key=f"fac_linea_nueva_{version}",
        )
        fila = tabla.loc[indice]
        clave = f"fac_prod_nuevo_{version}_{indice}"
        costo_linea = fila.get(COL_COSTO)
        with st.form(key=f"{clave}_form"):
            st.caption("Los campos con * son obligatorios.")
            col_izquierda, col_derecha = st.columns(2, gap="large")
            with col_izquierda:
                nombre = st.text_input(
                    "Nombre del producto *",
                    value=str(fila[COL_TEXTO]).strip()[:150],
                    max_chars=150,
                    key=f"{clave}_nombre",
                )
                categoria = st.selectbox(
                    "Categoría *",
                    _categorias(catalogo),
                    index=None,
                    accept_new_options=True,
                    placeholder="Elige o escribe una categoría",
                    key=f"{clave}_categoria",
                )
                unidad = st.selectbox(
                    "Unidad de medida *",
                    _unidades(catalogo),
                    index=None,
                    accept_new_options=True,
                    placeholder="Elige o escribe una unidad",
                    key=f"{clave}_unidad",
                )
            with col_derecha:
                costo = st.number_input(
                    "Costo base por unidad (CLP)", min_value=0.0, step=100.0, format="%.2f",
                    value=0.0 if pd.isna(costo_linea) else float(costo_linea),
                    key=f"{clave}_costo",
                )
                minimo = st.number_input(
                    "Stock mínimo", min_value=0.0, step=1.0, format="%.2f",
                    key=f"{clave}_minimo",
                    help="Con 0 el producto solo avisará cuando se agote.",
                )
                maximo = st.number_input(
                    "Stock máximo", min_value=0.0, step=1.0, format="%.2f",
                    key=f"{clave}_maximo",
                    help="0 significa sin máximo configurado.",
                )
            st.caption(
                "El costo, el mínimo, el máximo y la cantidad de la tabla van en la "
                "unidad que elijas. Si es ml o gr, convierte también la cantidad y "
                "el costo de la línea: 2 botellas de 750 ml son 1.500 ml."
            )
            enviado = st.form_submit_button(
                "Registrar producto", type="primary", width="stretch"
            )
    if not enviado:
        return
    try:
        creado = registrar_producto(
            {
                "nombre_producto": nombre,
                "categoria": categoria or "",
                "unidad_medida": unidad or "",
                "costo_base": costo,
                "stock_minimo": minimo,
                "stock_maximo": maximo,
            },
            lectura=st.session_state.get("fac_raw"),
            usuario=user,
        )
    except (ErrorDatos, AuthorizationError) as exc:
        _error_alta(exc, "producto")
        return
    # La etiqueta del producto se conoce recién al recargar el catálogo.
    st.session_state["fac_tabla"] = tabla
    st.session_state["fac_asociar"] = (int(indice), int(creado["id_producto"]))
    st.session_state["fac_version_tabla"] = version + 1
    st.session_state["fac_aviso"] = (
        f"Producto «{nombre.strip()}» registrado y asociado a la línea {indice + 1}."
    )
    st.rerun()


def _asociar_producto_nuevo(etiquetas: Dict[str, int]) -> None:
    """Deja el producto recién creado elegido en su línea de la tabla."""
    pendiente = st.session_state.pop("fac_asociar", None)
    if pendiente is None:
        return
    indice, id_producto = pendiente
    etiqueta = next((e for e, i in etiquetas.items() if i == id_producto), None)
    if etiqueta is not None:
        tabla = st.session_state["fac_tabla"].copy()
        tabla.at[indice, COL_PRODUCTO] = etiqueta
        st.session_state["fac_tabla"] = tabla


# ── Paso 2: revisión ──────────────────────────────────────────────────────
def _paso_revision(
    user: Dict[str, Any],
    productos: List[Dict[str, Any]],
    areas: List[Dict[str, Any]],
    es_admin: bool,
) -> None:
    lectura: Dict[str, Any] = st.session_state["fac_lectura"]
    leida_con_ia = st.session_state.get("fac_raw") is not None

    try:
        proveedores = listar_proveedores()
    except ErrorDatos as exc:
        mostrar_error(exc, prefijo="No se pudieron consultar los proveedores.")
        return

    etiquetas = _etiquetas_productos(productos)

    with st.container(border=True, key="ink-panel-fac-revision"):
        st.markdown(
            '<div class="ink-panel-head">'
            '<div class="ink-panel-title">2 · Revisa los datos</div>'
            '<div class="ink-panel-desc">'
            + ("Leído con IA: confirma cada dato con la factura en la mano." if leida_con_ia
               else "Completa los datos de la factura.")
            + "</div></div>",
            unsafe_allow_html=True,
        )
        aviso_alta = st.session_state.pop("fac_aviso", None)
        if aviso_alta:
            st.success(aviso_alta)
        for aviso in lectura.get("advertencias") or []:
            st.warning(aviso)

        # ── Encabezado de la factura ───────────────────────────────────────
        rut_leido = lectura.get("rut_proveedor")
        indice = next(
            (i for i, p in enumerate(proveedores) if rut_valido(p.get("rut_proveedor")) == rut_leido),
            None,
        )
        col_prov, col_folio, col_tipo = st.columns([2, 1, 1.2], gap="medium")
        with col_prov:
            proveedor = st.selectbox(
                "Proveedor",
                proveedores,
                index=indice,
                placeholder="Selecciona el proveedor",
                format_func=lambda p: f"{p.get('nombre_proveedor') or 'Sin nombre'} · {formatear_rut(p.get('rut_proveedor'))}",
                key=f"fac_proveedor_{st.session_state.get('fac_version_prov', 0)}",
            )
        with col_folio:
            numero = st.text_input("N° de factura (folio)", value=lectura.get("numero_factura") or "", key="fac_folio")
        with col_tipo:
            tipo_doc = st.selectbox(
                "Tipo de documento",
                list(TIPOS_DOCUMENTO),
                index=list(TIPOS_DOCUMENTO).index(lectura.get("tipo_documento") or TIPOS_DOCUMENTO[0]),
                key="fac_tipo",
            )
        if leida_con_ia and proveedor is None:
            st.info(
                "El proveedor de la boleta no está registrado. Elígelo de la lista "
                "o regístralo aquí."
            )
            _alta_proveedor(lectura, proveedores, user)
        elif indice is None and proveedor is None and (
            lectura.get("rut_proveedor_leido") or lectura.get("razon_social")
        ):
            st.info(
                "El proveedor de la factura "
                f"({lectura.get('razon_social') or 'sin nombre'}, {lectura.get('rut_proveedor_leido') or 'sin RUT'}) "
                "no está registrado. Elígelo de la lista o regístralo "
                "leyendo la foto de la boleta."
            )

        col_fecha, col_area = st.columns([1, 2], gap="medium")
        with col_fecha:
            fecha = st.date_input(
                "Fecha de emisión",
                value=min(lectura.get("fecha_emision") or hoy_chile(), hoy_chile()),
                max_value=hoy_chile(),
                format="DD/MM/YYYY",
                key="fac_fecha",
            )
        with col_area:
            if es_admin:
                area_elegida = st.selectbox(
                    "Área donde ingresan los productos",
                    areas,
                    index=None,
                    placeholder="Selecciona un área",
                    format_func=lambda a: str(a.get("nombre_area") or "Sin nombre"),
                    key="fac_area",
                )
                id_area = int(area_elegida["id_area"]) if area_elegida else None
            else:
                nombre_area = area_visible(user.get("area_asignada")) or "Área no asignada"
                id_area = area_id(nombre_area, areas)
                st.selectbox("Área donde ingresan los productos", [nombre_area], disabled=True, key="fac_area_fija")

        # ── Productos ──────────────────────────────────────────────────────
        st.markdown("**Productos de la factura**")
        st.caption(
            "Asocia cada línea a un producto del inventario. El costo unitario es el valor "
            "neto (sin IVA). Las líneas marcadas «No ingresar» no suman stock."
        )
        if "fac_tabla" not in st.session_state:
            st.session_state["fac_tabla"] = _tabla_inicial(lectura, productos, etiquetas)
        _asociar_producto_nuevo(etiquetas)
        tabla = st.data_editor(
            st.session_state["fac_tabla"],
            num_rows="dynamic",
            width="stretch",
            hide_index=True,
            key=f"fac_editor_{st.session_state.get('fac_version_tabla', 0)}",
            column_config={
                COL_TEXTO: st.column_config.TextColumn(COL_TEXTO, width="medium"),
                COL_PRODUCTO: st.column_config.SelectboxColumn(
                    COL_PRODUCTO, options=[NO_INGRESAR] + list(etiquetas), required=True, width="large",
                ),
                COL_CANTIDAD: st.column_config.NumberColumn(COL_CANTIDAD, min_value=1, step=1, format="%d", required=True),
                COL_COSTO: st.column_config.NumberColumn(COL_COSTO, min_value=0.0, step=10.0, format="$ %.0f", required=True),
            },
        )

        if leida_con_ia:
            _alta_producto(tabla, user)
        else:
            st.caption(
                "Para registrar productos o proveedores nuevos, descarta este "
                "ingreso y lee la foto de la boleta."
            )

        lineas = []
        suma = 0.0
        for _, fila in tabla.iterrows():
            etiqueta = fila.get(COL_PRODUCTO)
            cantidad = fila.get(COL_CANTIDAD)
            costo = fila.get(COL_COSTO)
            if pd.isna(cantidad) or pd.isna(costo):
                continue
            suma += float(cantidad) * float(costo)
            lineas.append({
                "id_producto": etiquetas.get(etiqueta) if etiqueta != NO_INGRESAR else None,
                "cantidad": float(cantidad),
                "costo_unitario": float(costo),
            })

        # ── Montos ─────────────────────────────────────────────────────────
        col_neto, col_iva, col_total = st.columns(3, gap="medium")
        with col_neto:
            neto = st.number_input("Monto neto (CLP)", min_value=0.0, step=100.0, format="%.0f",
                                   value=float(lectura.get("monto_neto") or round(suma)), key="fac_neto")
        with col_iva:
            iva = st.number_input("IVA (CLP)", min_value=0.0, step=100.0, format="%.0f",
                                  value=float(lectura.get("monto_iva") or 0.0), key="fac_iva")
        with col_total:
            total = st.number_input("Monto total (CLP)", min_value=0.0, step=100.0, format="%.0f",
                                    value=float(lectura.get("monto_total") or 0.0), key="fac_total")
        a_ingresar = sum(1 for l in lineas if l["id_producto"] is not None)
        st.caption(
            f"Suma de las líneas: {fmt_clp(suma)} · Neto de la factura: {fmt_clp(neto)} · "
            f"{a_ingresar} producto(s) a ingresar al inventario"
        )

        # ── Duplicado ──────────────────────────────────────────────────────
        bloqueado = False
        if proveedor and numero.strip():
            try:
                existente = factura_existente(proveedor.get("rut_proveedor"), tipo_doc, numero)
            except ErrorDatos as exc:
                existente = None
                if exc.tipo == ESQUEMA:
                    st.error(exc.mensaje)
                    bloqueado = True
            if existente:
                st.error(f"Esta factura ya fue registrada (N° {existente.get('numero_factura')}). No se puede ingresar dos veces.")
                bloqueado = True

        col_guardar, col_cancelar = st.columns([3, 1], gap="medium")
        with col_guardar:
            guardar = st.button(
                "Guardar factura e ingresar productos",
                type="primary",
                width="stretch",
                disabled=bloqueado or proveedor is None or (es_admin and id_area is None),
                key="fac_guardar",
            )
        with col_cancelar:
            if st.button("Descartar", width="stretch", key="fac_descartar"):
                _limpiar()
                st.rerun()

    if not guardar:
        return
    try:
        with st.spinner("Guardando la factura y registrando las entradas…"):
            resultado = registrar_factura(
                rut_proveedor=proveedor.get("rut_proveedor"),
                numero_factura=numero,
                tipo_documento=tipo_doc,
                fecha_emision=fecha,
                monto_neto=neto,
                monto_iva=iva,
                monto_total=total,
                lineas=lineas,
                id_area=id_area,
                leida_con_ia=leida_con_ia,
                datos_lectura=st.session_state.get("fac_raw"),
                usuario=user,
            )
    except (ErrorDatos, AuthorizationError) as exc:
        mostrar_error(exc, prefijo="No se pudo guardar la factura.")
        return

    st.session_state["fac_confirmacion"] = (
        f"{resultado['tipo_documento']} N° {resultado['numero_factura']} de {resultado['proveedor']} "
        f"guardada · {len(resultado['movimientos'])} producto(s) ingresado(s) en {resultado['area']} · "
        f"Total {fmt_clp(resultado['monto_total'])}."
    )
    _limpiar()
    st.rerun()


def render_factura(
    user: Dict[str, Any],
    productos: List[Dict[str, Any]],
    areas: List[Dict[str, Any]],
    es_admin: bool,
) -> None:
    """Vista «Ingresar factura» de la pantalla de Movimientos."""
    confirmacion = st.session_state.pop("fac_confirmacion", None)
    if confirmacion:
        st.success(confirmacion)
    if es_admin and not areas:
        mostrar_vacio("No hay áreas activas para ingresar productos. Contacta al administrador.")
        return

    if "fac_lectura" not in st.session_state:
        _paso_foto()
    else:
        _paso_revision(user, productos, areas, es_admin)
