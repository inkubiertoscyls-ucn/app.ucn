"""Administración del catálogo de proveedores de INKubiertos.

Permite listar, buscar, filtrar, registrar, editar y activar/desactivar
proveedores. El RUT es la clave primaria y se conserva después del alta
para mantener las referencias de inventario.
"""
from __future__ import annotations

import unicodedata
from html import escape
from typing import Any, Dict, List, Optional

import streamlit as st

from core.exceptions import AuthorizationError
from core.proveedores import TIPOS_PROVEEDOR, telefono_normalizado
from core.utils import formatear_rut
from data.errors import ErrorDatos
from data.permisos import ADMINISTRADOR
from data.proveedores import (
    cambiar_estado_proveedor,
    listar_proveedores_admin,
    modificar_proveedor,
    registrar_proveedor_admin,
)
from ui.acciones import Accion, barra_acciones, panel_accion
from ui.feedback import boton_reintentar, cargando, mostrar_error, mostrar_vacio
from ui.layout import metric_grid, page_header, status_badge
from ui.state import aviso_alta_por_foto, flash, render_flash

TODOS = "Todos"
SIN_TIPO = "Sin tipo"
NUEVO_TIPO = "+ Crear nuevo tipo"
ESTADOS = [TODOS, "Activos", "Inactivos"]


def _normalizar(texto: Any) -> str:
    """Minúsculas, sin tildes y sin espacios sobrantes."""
    valor = unicodedata.normalize("NFKD", str(texto or ""))
    return "".join(
        caracter for caracter in valor if not unicodedata.combining(caracter)
    ).strip().casefold()


def _tipo(fila: Dict[str, Any]) -> str:
    return str(fila.get("tipo_proveedor") or "").strip() or SIN_TIPO


def _orden(fila: Dict[str, Any]) -> tuple:
    return (
        0 if fila.get("activo") else 1,
        str(fila.get("nombre_proveedor") or "").casefold(),
    )


def _tipos(proveedores: List[Dict[str, Any]]) -> List[str]:
    return sorted(
        {_tipo(fila) for fila in proveedores},
        key=lambda valor: (valor.casefold(), valor),
    )


def filtrar_proveedores(
    proveedores: List[Dict[str, Any]],
    *,
    texto: str = "",
    tipo: str = TODOS,
    estado: str = TODOS,
) -> List[Dict[str, Any]]:
    """Aplica búsqueda por nombre/RUT/contacto/tipo y filtros de catálogo."""
    termino = _normalizar(texto)
    tipo_normalizado = _normalizar(tipo)
    resultado = []

    for fila in proveedores:
        if tipo != TODOS and _normalizar(_tipo(fila)) != tipo_normalizado:
            continue
        if estado == "Activos" and not fila.get("activo"):
            continue
        if estado == "Inactivos" and fila.get("activo"):
            continue
        if termino:
            campos = (
                _normalizar(fila.get("nombre_proveedor")),
                _normalizar(fila.get("rut_proveedor")),
                _normalizar(formatear_rut(fila.get("rut_proveedor"))),
                _normalizar(fila.get("contacto_proveedor")),
                _normalizar(_tipo(fila)),
            )
            if not any(termino in campo for campo in campos):
                continue
        resultado.append(fila)

    return sorted(resultado, key=_orden)


def _metricas(proveedores: List[Dict[str, Any]]) -> None:
    total = len(proveedores)
    activos = sum(1 for fila in proveedores if fila.get("activo"))
    inactivos = total - activos
    tipos = len({_tipo(fila) for fila in proveedores} - {SIN_TIPO})

    metric_grid(
        [
            {
                "label": "Proveedores",
                "value": total,
                "hint": "Registros del catálogo, activos e inactivos.",
                "tone": "default",
            },
            {
                "label": "Activos",
                "value": activos,
                "hint": "Disponibles en los movimientos de Inventario.",
                "tone": "green",
            },
            {
                "label": "Inactivos",
                "value": inactivos,
                "hint": "Ocultos para nuevas operaciones, con historial intacto.",
                "tone": "amber",
            },
            {
                "label": "Tipos",
                "value": tipos,
                "hint": "Tipos distintos con al menos un proveedor.",
                "tone": "wine",
            },
        ]
    )


def _tabla_proveedores(proveedores: List[Dict[str, Any]]) -> str:
    cuerpo = []
    for fila in proveedores:
        activo = bool(fila.get("activo"))
        estado = status_badge(
            "Activo" if activo else "Inactivo", "green" if activo else "muted"
        )
        rut = str(fila.get("rut_proveedor") or "")
        cuerpo.append(
            "<tr>"
            f'<td><span class="ink-product-name">'
            f'{escape(str(fila.get("nombre_proveedor") or "Sin nombre"))}</span></td>'
            f"<td>{escape(formatear_rut(rut) if rut else '—')}</td>"
            f"<td>{escape(str(fila.get('contacto_proveedor') or '—'))}</td>"
            f"<td>{escape(_tipo(fila))}</td>"
            f"<td>{estado}</td>"
            "</tr>"
        )

    return (
        '<div class="ink-table-wrap">'
        '<table class="ink-table">'
        "<thead><tr>"
        "<th>Proveedor</th><th>RUT</th><th>Contacto</th>"
        "<th>Tipo</th><th>Estado</th>"
        "</tr></thead>"
        f'<tbody>{"".join(cuerpo)}</tbody>'
        "</table>"
        "</div>"
    )


def _telefono_repetido(
    contacto: str, proveedores: List[Dict[str, Any]], rut_actual: str
) -> Optional[str]:
    """Nombre de otro proveedor con el mismo teléfono, si existe."""
    telefono = telefono_normalizado(contacto)
    if not telefono:
        return None
    for fila in proveedores:
        if str(fila.get("rut_proveedor") or "") == rut_actual:
            continue
        if telefono_normalizado(fila.get("contacto_proveedor")) == telefono:
            return str(fila.get("nombre_proveedor") or "Sin nombre")
    return None


def campos_proveedor(
    clave: str,
    *,
    rut: str = "",
    nombre: str = "",
    contacto: str = "",
    tipo_actual: str = "",
    tipos_existentes: Optional[List[str]] = None,
    editar: bool = False,
) -> Dict[str, str]:
    """Campos del proveedor; compartidos entre el catálogo y el alta desde la foto."""
    st.caption("Los campos con * son obligatorios.")
    col_izquierda, col_derecha = st.columns(2, gap="large")
    with col_izquierda:
        rut = st.text_input(
            "RUT del proveedor *",
            placeholder="12.345.678-5",
            value=rut,
            max_chars=12,
            key=f"{clave}_rut",
            help=(
                "El RUT no se puede modificar después del alta."
                if editar
                else "Obligatorio y único, con dígito verificador. "
                "Puedes escribirlo con o sin puntos y guion."
            ),
            disabled=editar,
        )
        nombre = st.text_input(
            "Nombre del proveedor *",
            placeholder="Distribuidora Central Ltda.",
            value=nombre,
            max_chars=150,
            key=f"{clave}_nombre",
            help="Obligatorio, entre 2 y 150 caracteres.",
        )
    with col_derecha:
        contacto = st.text_input(
            "Contacto",
            placeholder="+56 9 8765 4321 o ventas@empresa.cl",
            value=contacto,
            max_chars=150,
            key=f"{clave}_contacto",
            help=(
                "Opcional. Nombre, teléfono o correo de contacto. Si es un "
                "teléfono, debe tener 9 dígitos (+56 es opcional)."
            ),
        )
        tipos = {_normalizar(tipo): tipo for tipo in TIPOS_PROVEEDOR}
        for tipo_existente in tipos_existentes or []:
            tipos.setdefault(_normalizar(tipo_existente), tipo_existente)
        if tipo_actual:
            tipos[_normalizar(tipo_actual)] = tipo_actual
        opciones = list(tipos.values()) + [NUEVO_TIPO]
        tipo = st.selectbox(
            "Tipo de proveedor",
            opciones,
            index=opciones.index(tipo_actual) if tipo_actual else None,
            placeholder="Selecciona o crea un tipo",
            key=f"{clave}_tipo",
            help="Opcional. Puedes seleccionar «Otro» o crear un tipo de proveedor.",
        ) or ""
        if tipo == NUEVO_TIPO:
            nombre_tipo = st.text_input(
                "Nombre del nuevo tipo",
                max_chars=100,
                key=f"{clave}_tipo_nuevo",
            ).strip()
            tipo = tipos.get(_normalizar(nombre_tipo), nombre_tipo)
    return {
        "rut_proveedor": rut,
        "nombre_proveedor": nombre,
        "contacto_proveedor": contacto,
        "tipo_proveedor": tipo,
    }


def tipos_registrados(proveedores: List[Dict[str, Any]]) -> List[str]:
    return sorted({
        str(fila.get("tipo_proveedor") or "").strip()
        for fila in proveedores
        if str(fila.get("tipo_proveedor") or "").strip()
    }, key=_normalizar)


def falta_nombre_tipo(clave: str, datos: Dict[str, str]) -> bool:
    return (
        st.session_state.get(f"{clave}_tipo") == NUEVO_TIPO
        and not datos["tipo_proveedor"]
    )


def aviso_telefono_repetido(
    contacto: str, proveedores: List[Dict[str, Any]], rut_actual: str
) -> str:
    """Advertencia si otro proveedor usa el mismo teléfono, o texto vacío."""
    repetido = _telefono_repetido(contacto, proveedores, rut_actual)
    if not repetido:
        return ""
    return f"Su teléfono es el mismo de «{repetido}»: revisa que sea correcto."


def _formulario_proveedor(
    proveedor: Optional[Dict[str, Any]],
    proveedores: List[Dict[str, Any]],
    usuario: Dict[str, Any],
) -> None:
    editar = proveedor is not None
    proveedor = proveedor or {}
    rut = str(proveedor.get("rut_proveedor") or "")
    clave = f"prov_form_editar_{rut}" if editar else "prov_form_registrar"

    with st.container():
        datos = campos_proveedor(
            clave,
            rut=formatear_rut(rut) if editar else "",
            nombre=str(proveedor.get("nombre_proveedor") or ""),
            contacto=str(proveedor.get("contacto_proveedor") or ""),
            tipo_actual=str(proveedor.get("tipo_proveedor") or "").strip(),
            tipos_existentes=tipos_registrados(proveedores),
            editar=editar,
        )
        if editar:
            st.caption(
                "El RUT identifica al proveedor en los movimientos de Inventario "
                "y no se puede cambiar."
            )
        enviado = st.button(
            "Guardar cambios" if editar else "Registrar proveedor",
            key=f"{clave}_guardar",
            type="primary", width="stretch",
            disabled=falta_nombre_tipo(clave, datos),
        )

    if not enviado:
        return

    try:
        with cargando("Guardando proveedor…"):
            if editar:
                datos.pop("rut_proveedor")
                modificar_proveedor(rut, datos, usuario=usuario)
            else:
                registrar_proveedor_admin(datos, usuario=usuario)
                for campo in ("rut", "nombre", "contacto", "tipo", "tipo_nuevo"):
                    st.session_state.pop(f"{clave}_{campo}", None)
    except (ErrorDatos, AuthorizationError) as exc:
        mostrar_error(exc, prefijo="No se pudo guardar el proveedor.")
        return
    except Exception:
        st.error("No se pudo guardar el proveedor. Intenta nuevamente.")
        return

    estado = "actualizado" if editar else "registrado"
    mensaje = f"El proveedor «{datos['nombre_proveedor'].strip()}» quedó {estado}."
    aviso = aviso_telefono_repetido(datos["contacto_proveedor"], proveedores, rut)
    flash("warning" if aviso else "success", f"{mensaje} {aviso}".strip())
    st.rerun()


def _panel_edicion(
    proveedores: List[Dict[str, Any]], usuario: Dict[str, Any]
) -> None:
    seleccionado = st.selectbox(
        "Proveedor a editar",
        proveedores,
        format_func=lambda fila: (
            f"{fila.get('nombre_proveedor') or 'Sin nombre'} · "
            f"{formatear_rut(str(fila.get('rut_proveedor') or ''))} · "
            f"{'Activo' if fila.get('activo') else 'Inactivo'}"
        ),
        key="prov_editar_proveedor",
    )
    if not seleccionado:
        return
    _formulario_proveedor(seleccionado, proveedores, usuario)


def _panel_estado(
    proveedores: List[Dict[str, Any]], usuario: Dict[str, Any]
) -> None:
    st.caption(
        "Activar o desactivar no elimina el proveedor ni su historial de "
        "movimientos. Un proveedor inactivo deja de aparecer en los selectores "
        "de Inventario."
    )
    seleccionado = st.selectbox(
        "Proveedor",
        proveedores,
        format_func=lambda fila: (
            f"{fila.get('nombre_proveedor') or 'Sin nombre'} · "
            f"{formatear_rut(str(fila.get('rut_proveedor') or ''))} · "
            f"{'Activo' if fila.get('activo') else 'Inactivo'}"
        ),
        key="prov_estado_proveedor",
    )
    if not seleccionado:
        return

    rut = str(seleccionado["rut_proveedor"])
    nombre = str(seleccionado.get("nombre_proveedor") or "el proveedor")
    activo = bool(seleccionado.get("activo"))
    accion = "desactivar" if activo else "activar"

    confirmar = st.checkbox(
        f"Confirmo que quiero {accion} «{nombre}».",
        key=f"prov_confirmar_{accion}_{rut}",
    )
    if st.button(
        "Desactivar proveedor" if activo else "Activar proveedor",
        key=f"prov_boton_{accion}_{rut}",
        type="primary",
        disabled=not confirmar,
        width="stretch",
    ):
        try:
            with cargando(f"Procesando «{nombre}»…"):
                cambiar_estado_proveedor(rut, not activo, usuario=usuario)
        except (ErrorDatos, AuthorizationError) as exc:
            mostrar_error(exc, prefijo=f"No se pudo {accion} el proveedor.")
            return
        except Exception:
            st.error(f"No se pudo {accion} el proveedor. Intenta nuevamente.")
            return

        flash(
            "success",
            f"El proveedor «{nombre}» quedó {'activo' if not activo else 'inactivo'}.",
        )
        st.rerun()


def render_proveedores() -> None:
    """Renderiza la administración de proveedores para un administrador."""
    usuario = st.session_state.get("user") or {}
    if usuario.get("rol") != ADMINISTRADOR:
        st.error("No tienes permisos para acceder a esta sección.")
        st.stop()

    page_header(
        "Proveedores",
        "El RUT identifica al proveedor y no se modifica; desactivar conserva su historial.",
        scope="Administración",
    )
    render_flash()

    try:
        with cargando("Cargando proveedores…"):
            proveedores = listar_proveedores_admin(usuario=usuario)
    except (ErrorDatos, AuthorizationError) as exc:
        mostrar_error(exc, prefijo="No se pudieron cargar los proveedores.")
        boton_reintentar("proveedores")
        return

    proveedores = sorted(proveedores, key=_orden)

    aviso_alta_por_foto("proveedores", "prov")

    acciones = [
        Accion("registrar", "Registrar proveedor", ":material/add_circle:",
               "Registrar proveedor", "El RUT identifica al proveedor en el historial."),
    ]
    if proveedores:
        acciones += [
            Accion("editar", "Editar proveedor", ":material/edit:",
                   "Editar proveedor", "Selecciona un proveedor y actualiza sus datos."),
            Accion("estado", "Activar / desactivar", ":material/toggle_on:",
                   "Activar o desactivar proveedor",
                   "Desactivar conserva el historial de inventario."),
        ]
    abierta = barra_acciones(
        "prov", acciones, por_defecto=None if proveedores else "registrar"
    )
    if abierta is not None:
        with panel_accion("prov", abierta):
            if abierta.clave == "registrar":
                _formulario_proveedor(None, proveedores, usuario)
            elif abierta.clave == "editar":
                _panel_edicion(proveedores, usuario)
            else:
                _panel_estado(proveedores, usuario)

    if proveedores:
        _metricas(proveedores)

        col_buscar, col_tipo, col_estado = st.columns(
            [2.2, 1.3, 1.2], gap="medium"
        )
        with col_buscar:
            texto = st.text_input(
                "Buscar proveedor",
                placeholder="Nombre, RUT, contacto o tipo",
                key="prov_buscar",
            )
        with col_tipo:
            tipo = st.selectbox(
                "Tipo de proveedor",
                [TODOS] + _tipos(proveedores),
                key="prov_tipo",
            )
        with col_estado:
            estado = st.selectbox("Estado", ESTADOS, key="prov_estado")

        filtrados = filtrar_proveedores(
            proveedores,
            texto=texto,
            tipo=tipo,
            estado=estado,
        )

        st.markdown(
            '<div class="ink-table-meta">'
            f"<span>{len(filtrados)} de {len(proveedores)} proveedores</span>"
            "<span>El RUT no se puede editar</span>"
            "</div>",
            unsafe_allow_html=True,
        )

        if filtrados:
            st.markdown(_tabla_proveedores(filtrados), unsafe_allow_html=True)
        else:
            mostrar_vacio(
                "No hay proveedores que coincidan con la búsqueda o los filtros "
                "seleccionados. Prueba con otro término o restablece los filtros."
            )
            if st.button("Limpiar filtros", key="prov_limpiar", type="secondary"):
                for clave in ("prov_buscar", "prov_tipo", "prov_estado"):
                    st.session_state.pop(clave, None)
                st.rerun()
    else:
        mostrar_vacio(
            "Aún no hay proveedores registrados. Usa «Registrar proveedor» para crear el primero."
        )
