"""Administración de usuarios de INKubiertos.

Permite al administrador consultar las cuentas registradas, buscar y filtrar,
y activar o desactivar operarios sin borrar su historial. La contraseña y su
hash nunca se incluyen en las filas que llegan a esta pantalla.
"""
from __future__ import annotations

import unicodedata
from html import escape
from typing import Any, Dict, List, Optional

import streamlit as st

from core.exceptions import AuthorizationError
from core.utils import formatear_rut
from data.catalogos import listar_areas
from data.errors import ErrorDatos
from data.permisos import ADMINISTRADOR
from data.usuarios import (
    activar_usuario,
    desactivar_usuario,
    editar_cuenta,
    eliminar_cuenta,
    listar_solicitudes_pendientes,
    listar_usuarios,
    rechazar_solicitud,
)
from ui.acciones import Accion, barra_acciones, panel_accion
from ui.feedback import boton_reintentar, cargando, mostrar_error, mostrar_vacio
from ui.format import fmt_fecha, resolver_area
from ui.layout import metric_grid, page_header, status_badge
from ui.state import flash, render_flash

TODOS = "Todos"
TODAS_LAS_AREAS = "Todas las áreas"
ROLES = [TODOS, "Administrador", "Operario"]
ESTADOS = [TODOS, "Activos", "Inactivos"]


def _normalizar(texto: Any) -> str:
    """Minúsculas, sin acentos y con espacios simples."""
    sin_acentos = "".join(
        caracter
        for caracter in unicodedata.normalize("NFKD", str(texto or ""))
        if not unicodedata.combining(caracter)
    )
    return " ".join(sin_acentos.casefold().split())


def _clave_busqueda(texto: Any) -> str:
    """Clave para buscar nombres y RUT sin puntos, guiones ni espacios."""
    return "".join(
        caracter for caracter in _normalizar(texto) if caracter.isalnum()
    )


def _area_texto(valor: Any) -> str:
    """Nombre de área legible para la tabla."""
    nombre = resolver_area(valor)
    if not nombre:
        return "Sin área"
    if nombre.casefold() == "todas":
        return "Todas"
    return nombre


def _orden(fila: Dict[str, Any]) -> tuple:
    """Activos primero, luego administradores, y después por nombre."""
    return (
        0 if fila.get("activo") else 1,
        0 if fila.get("rol") == ADMINISTRADOR else 1,
        _normalizar(fila.get("nombre_usuario")),
        str(fila.get("rut_usuario") or ""),
    )


def filtrar_usuarios(
    filas: List[Dict[str, Any]],
    *,
    texto: str = "",
    rol: Optional[str] = None,
    estado: Optional[str] = None,
    area: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Aplica búsqueda y filtros sobre las filas ya autorizadas.

    Se ejecuta en memoria después de que la capa de datos validó el rol, de
    modo que ningún filtro pueda ampliar el acceso del usuario.
    """
    termino = _clave_busqueda(texto)
    rol_filtro = _normalizar(rol)
    estado_filtro = _normalizar(estado)
    area_filtro = _normalizar(area)
    sin_rol = rol_filtro in {"", "todos", "todas"}
    sin_area = area_filtro in {"", "todas las areas"}

    resultado: List[Dict[str, Any]] = []
    for fila in filas:
        nombre = str(fila.get("nombre_usuario") or "")
        rut = str(fila.get("rut_usuario") or "")

        if termino and (
            termino not in _clave_busqueda(nombre)
            and termino not in _clave_busqueda(rut)
        ):
            continue
        if not sin_rol and _normalizar(fila.get("rol")) != rol_filtro:
            continue

        activo = bool(fila.get("activo"))
        if estado_filtro in {"activos", "activo"} and not activo:
            continue
        if estado_filtro in {"inactivos", "inactivo"} and activo:
            continue

        if (
            not sin_area
            and _normalizar(_area_texto(fila.get("area_asignada"))) != area_filtro
        ):
            continue

        resultado.append(fila)

    resultado.sort(key=_orden)
    return resultado


def _tabla_usuarios(
    filas: List[Dict[str, Any]],
    *,
    actual_rut: str = "",
    pendientes: Optional[set] = None,
) -> str:
    """Tabla HTML sin datos sensibles."""
    pendientes = pendientes or set()
    cuerpo = []
    for fila in filas:
        rut = str(fila.get("rut_usuario") or "")
        nombre = escape(str(fila.get("nombre_usuario") or "Sin nombre"))
        if rut and rut == actual_rut:
            nombre += ' <span class="ink-muted">(tú)</span>'

        activo = bool(fila.get("activo"))
        if activo:
            estado = status_badge("Activo", "green")
        elif rut in pendientes:
            estado = status_badge("Pendiente", "amber")
        else:
            estado = status_badge("Inactivo", "muted")
        rol = escape(str(fila.get("rol") or "—"))

        cuerpo.append(
            "<tr>"
            f'<td><span class="ink-product-name">{nombre}</span></td>'
            f'<td class="is-num">{escape(formatear_rut(rut) if rut else "—")}</td>'
            f"<td>{rol}</td>"
            f"<td>{escape(_area_texto(fila.get('area_asignada')))}</td>"
            f"<td>{estado}</td>"
            f'<td class="is-date">{escape(fmt_fecha(fila.get("fecha_creacion")))}</td>'
            "</tr>"
        )

    return (
        '<div class="ink-table-wrap">'
        '<table class="ink-table">'
        "<thead><tr><th>Usuario</th><th class='is-num'>RUT</th>"
        "<th>Rol</th><th>Área asignada</th><th>Estado</th>"
        "<th>Fecha de creación</th></tr></thead>"
        f'<tbody>{"".join(cuerpo)}</tbody>'
        "</table>"
        "</div>"
    )


def _metricas(usuarios: List[Dict[str, Any]]) -> None:
    total = len(usuarios)
    activos = sum(1 for usuario in usuarios if usuario.get("activo"))
    inactivos = total - activos
    administradores = sum(
        1 for usuario in usuarios if usuario.get("rol") == ADMINISTRADOR
    )
    metric_grid(
        [
            {
                "label": "Usuarios",
                "value": total,
                "hint": "Cuentas registradas en el sistema.",
                "tone": "default",
            },
            {
                "label": "Activos",
                "value": activos,
                "hint": "Pueden iniciar sesión.",
                "tone": "green",
            },
            {
                "label": "Inactivos",
                "value": inactivos,
                "hint": "Pendientes de activación o deshabilitados.",
                "tone": "amber",
            },
            {
                "label": "Administradores",
                "value": administradores,
                "hint": "Incluye cuentas activas e inactivas.",
                "tone": "wine",
            },
        ]
    )


def _ejecutar_cambio(
    *,
    activar: bool,
    rut: str,
    nombre: str,
    usuario: Dict[str, Any],
) -> None:
    """Ejecuta la activación o desactivación y deja un mensaje para el rerun."""
    accion = "activar" if activar else "desactivar"
    try:
        with cargando(f"Procesando la cuenta de {nombre}…"):
            if activar:
                activar_usuario(rut, usuario=usuario)
            else:
                desactivar_usuario(rut, usuario=usuario)
    except (ErrorDatos, AuthorizationError) as exc:
        mostrar_error(exc, prefijo=f"No se pudo {accion} la cuenta.")
        return
    except Exception:
        st.error(
            f"No se pudo {accion} la cuenta. Intenta nuevamente en unos minutos."
        )
        return

    flash(
        "success",
        f"La cuenta de {nombre} quedó {'activa' if activar else 'inactiva'}.",
    )
    st.rerun()


def _panel_estado(
    usuarios: List[Dict[str, Any]],
    usuario: Dict[str, Any],
) -> None:
    """Panel para activar o desactivar una cuenta con confirmación."""
    st.caption(
        "El cambio solo modifica el estado de la cuenta. No elimina al usuario, "
        "su área ni los movimientos o registros asociados a su historial."
    )

    if not usuarios:
        return

    actual_rut = str(usuario.get("rut_usuario") or "")
    indice_inicial = next(
        (
            indice
            for indice, fila in enumerate(usuarios)
            if not fila.get("activo")
        ),
        0,
    )
    seleccionado = st.selectbox(
        "Usuario",
        usuarios,
        index=indice_inicial,
        format_func=lambda fila: (
            f"{fila.get('nombre_usuario') or 'Sin nombre'} · "
            f"{formatear_rut(fila.get('rut_usuario')) if fila.get('rut_usuario') else '—'} · "
            f"{'Activo' if fila.get('activo') else 'Inactivo'}"
        ),
        key="usr_estado_usuario",
    )
    if not seleccionado:
        return

    rut = str(seleccionado.get("rut_usuario") or "")
    nombre = str(seleccionado.get("nombre_usuario") or "la cuenta")
    activo = bool(seleccionado.get("activo"))

    if activo:
        if rut == actual_rut:
            st.info(
                "No puedes desactivar tu propia cuenta. Si necesitas dejar de "
                "usar el sistema, otro administrador debe desactivarla."
            )
            return

        if seleccionado.get("rol") == ADMINISTRADOR:
            administradores_activos = [
                fila
                for fila in usuarios
                if fila.get("rol") == ADMINISTRADOR and fila.get("activo")
            ]
            if len(administradores_activos) <= 1:
                st.warning(
                    "Esta es la única cuenta de administrador activa. El sistema "
                    "debe conservar al menos una para poder administrarse."
                )
                return

        confirmar = st.checkbox(
            f"Confirmo que quiero desactivar la cuenta de {nombre}.",
            key=f"usr_confirmar_desactivar_{rut}",
        )
        if st.button(
            "Desactivar cuenta",
            key="usr_desactivar",
            type="primary",
            disabled=not confirmar,
            width="stretch",
        ):
            _ejecutar_cambio(
                activar=False,
                rut=rut,
                nombre=nombre,
                usuario=usuario,
            )
        return

    confirmar = st.checkbox(
        f"Confirmo que quiero activar la cuenta de {nombre}.",
        key=f"usr_confirmar_activar_{rut}",
    )
    if st.button(
        "Activar cuenta",
        key="usr_activar",
        type="primary",
        disabled=not confirmar,
        width="stretch",
    ):
        _ejecutar_cambio(
            activar=True,
            rut=rut,
            nombre=nombre,
            usuario=usuario,
        )


def _seleccionar_cuenta(usuarios: List[Dict[str, Any]], clave: str):
    return st.selectbox(
        "Cuenta", usuarios, index=None, placeholder="Selecciona una cuenta",
        format_func=lambda fila: (
            f"{fila.get('nombre_usuario') or 'Sin nombre'} · "
            f"{formatear_rut(fila.get('rut_usuario'))}"
        ),
        key=clave,
    )


def _panel_editar(usuarios: List[Dict[str, Any]], usuario: Dict[str, Any]) -> None:
    cuenta = _seleccionar_cuenta(usuarios, "usr_editar_cuenta")
    if not cuenta:
        return
    rut = str(cuenta["rut_usuario"])
    rol_actual = cuenta["rol"]
    propia = rut == str(usuario.get("rut_usuario") or "")
    roles = [rol_actual] if propia or not cuenta.get("activo") else ROLES[1:]
    nuevo_rol = st.selectbox(
        "Rol", roles, index=roles.index(rol_actual), disabled=len(roles) == 1,
        key=f"usr_editar_rol_{rut}",
        help="Activa primero una cuenta inactiva. Tu propio rol no se puede cambiar aquí.",
    )
    es_admin = nuevo_rol == ADMINISTRADOR
    try:
        areas = ["Todas"] if es_admin else [
            fila["nombre_area"] for fila in listar_areas()
            if fila.get("nombre_area") and fila["nombre_area"].strip().casefold() != "todas"
        ]
    except ErrorDatos as exc:
        mostrar_error(exc, prefijo="No se pudieron cargar las áreas.")
        return
    actual = _area_texto(cuenta.get("area_asignada"))
    indice = next((i for i, nombre in enumerate(areas) if _normalizar(nombre) == _normalizar(actual)), None)

    with st.form(f"usr_editar_form_{rut}", clear_on_submit=True):
        izquierda, derecha = st.columns(2)
        with izquierda:
            nuevo_rut = st.text_input("RUT", value=formatear_rut(rut), max_chars=14)
            area = st.selectbox(
                "Área asignada", areas, index=0 if es_admin else indice, disabled=es_admin,
                key=f"usr_editar_area_{rut}_{nuevo_rol}",
                placeholder="Selecciona un área activa",
            )
        with derecha:
            password = st.text_input("Nueva contraseña", type="password", help="Déjala vacía para conservar la actual.")
            confirmacion = st.text_input("Confirmar nueva contraseña", type="password")
        cambia_rol = nuevo_rol != rol_actual
        confirmar_rol = (
            st.checkbox(f"Confirmo el cambio de rol a {nuevo_rol}.", key=f"usr_rol_confirmar_{rut}_{nuevo_rol}")
            if cambia_rol else True
        )
        guardar = st.form_submit_button("Guardar cambios", type="primary")

    if not guardar:
        return
    if not confirmar_rol:
        st.error("Confirma el cambio de rol antes de guardar.")
        return
    if password != confirmacion:
        st.error("Las contraseñas no coinciden.")
        return
    try:
        resultado = editar_cuenta(
            rut, nuevo_rut=nuevo_rut, area_asignada=area or "",
            password=password or None, nuevo_rol=nuevo_rol, usuario=usuario,
        )
    except (ErrorDatos, AuthorizationError) as exc:
        mostrar_error(exc, prefijo="No se pudo actualizar la cuenta.")
        return
    if rut == str(usuario.get("rut_usuario")):
        st.session_state.user = {**usuario, **resultado}
    flash("success", f"Cuenta actualizada: {cuenta['nombre_usuario']}.")
    st.rerun()


def _panel_eliminar(usuarios: List[Dict[str, Any]], usuario: Dict[str, Any]) -> None:
    candidatos = [fila for fila in usuarios if fila.get("rut_usuario") != usuario.get("rut_usuario")]
    if not candidatos:
        mostrar_vacio("No hay otras cuentas para eliminar.")
        return
    cuenta = _seleccionar_cuenta(candidatos, "usr_eliminar_cuenta")
    if not cuenta:
        return
    rut = str(cuenta["rut_usuario"])
    nombre = str(cuenta["nombre_usuario"])
    st.warning("La eliminación es permanente. Si la cuenta tiene historial, debes desactivarla.")
    confirmado = st.checkbox(f"Confirmo que quiero eliminar la cuenta de {nombre}.", key=f"usr_confirmar_eliminar_{rut}")
    if st.button("Eliminar cuenta", type="primary", disabled=not confirmado, key="usr_eliminar"):
        try:
            eliminar_cuenta(rut, usuario=usuario)
        except (ErrorDatos, AuthorizationError) as exc:
            mostrar_error(exc, prefijo="No se pudo eliminar la cuenta.")
            return
        flash("success", f"Cuenta eliminada: {nombre}.")
        st.rerun()


def _rechazar(rut: str, nombre: str, usuario: Dict[str, Any]) -> None:
    try:
        with cargando(f"Rechazando la solicitud de {nombre}…"):
            rechazar_solicitud(rut, usuario=usuario)
    except (ErrorDatos, AuthorizationError) as exc:
        mostrar_error(exc, prefijo="No se pudo rechazar la solicitud.")
        return
    except Exception:
        st.error("No se pudo rechazar la solicitud. Intenta nuevamente.")
        return
    st.session_state.pop("usr_rechazar", None)
    flash("success", f"Se rechazó la solicitud de {nombre}. La cuenta pendiente fue eliminada.")
    st.rerun()


def _solicitudes_pendientes(
    pendientes: List[Dict[str, Any]],
    usuario: Dict[str, Any],
) -> None:
    """Tabla de operarios nuevos con botones para aceptar o rechazar su ingreso."""
    with st.container(key="ink-pendientes"):
        st.markdown(
            '<div class="ink-panel-head">'
            '<div class="ink-panel-title">Solicitudes de ingreso pendientes '
            f"· {len(pendientes)}</div>"
            '<div class="ink-panel-desc">Operarios que se registraron desde el '
            "inicio de sesión y esperan aprobación. Aceptar activa la cuenta; "
            "rechazar elimina la solicitud (la persona puede volver a registrarse)."
            "</div></div>",
            unsafe_allow_html=True,
        )

        anchos = [2.2, 1.4, 1.4, 1.2, 2.2]
        # La cabecera se oculta en el celular, donde las columnas se apilan.
        with st.container(key="ink-pend-cabecera"):
            cabecera = st.columns(anchos, vertical_alignment="bottom")
            for columna, titulo in zip(
                cabecera, ["Operario", "RUT", "Área solicitada", "Solicitud", "Acción"]
            ):
                columna.markdown(
                    f'<div class="ink-pend-head">{titulo}</div>', unsafe_allow_html=True
                )

        por_rechazar = st.session_state.get("usr_rechazar")
        for fila in pendientes:
            rut = str(fila.get("rut_usuario") or "")
            nombre = str(fila.get("nombre_usuario") or "Sin nombre")
            st.markdown(
                '<hr style="margin:0.35rem 0;border:none;'
                'border-top:1px solid var(--ink-border-soft)">',
                unsafe_allow_html=True,
            )
            c_nombre, c_rut, c_area, c_fecha, c_accion = st.columns(
                anchos, vertical_alignment="center"
            )
            c_nombre.markdown(
                f'<div class="ink-pend-cell"><strong>{escape(nombre)}</strong></div>',
                unsafe_allow_html=True,
            )
            c_rut.markdown(
                f'<div class="ink-pend-cell">{escape(formatear_rut(rut) if rut else "—")}</div>',
                unsafe_allow_html=True,
            )
            c_area.markdown(
                f'<div class="ink-pend-cell">{escape(_area_texto(fila.get("area_asignada")))}</div>',
                unsafe_allow_html=True,
            )
            c_fecha.markdown(
                f'<div class="ink-pend-cell">{escape(fmt_fecha(fila.get("fecha_creacion")))}</div>',
                unsafe_allow_html=True,
            )
            with c_accion:
                if por_rechazar == rut:
                    st.markdown(
                        f'<div class="ink-pend-cell"><small>¿Rechazar a {escape(nombre)}?</small></div>',
                        unsafe_allow_html=True,
                    )
                    b_si, b_no = st.columns(2, gap="small")
                    if b_si.button(
                        "Sí, rechazar", key=f"usr_rechazo_ok_{rut}",
                        type="primary", width="stretch",
                    ):
                        _rechazar(rut, nombre, usuario)
                    if b_no.button(
                        "Cancelar", key=f"usr_rechazo_no_{rut}",
                        type="tertiary", width="stretch",
                    ):
                        st.session_state.pop("usr_rechazar", None)
                        st.rerun()
                else:
                    b_ok, b_no = st.columns(2, gap="small")
                    if b_ok.button(
                        "Aceptar", key=f"usr_aceptar_{rut}",
                        icon=":material/check:", type="primary", width="stretch",
                    ):
                        _ejecutar_cambio(
                            activar=True, rut=rut, nombre=nombre, usuario=usuario
                        )
                    if b_no.button(
                        "Rechazar", key=f"usr_rechazar_{rut}",
                        icon=":material/close:", type="secondary", width="stretch",
                    ):
                        st.session_state["usr_rechazar"] = rut
                        st.rerun()


def render_usuarios() -> None:
    """Renderiza la administración de usuarios para un administrador."""
    usuario = st.session_state.get("user") or {}
    if usuario.get("rol") != ADMINISTRADOR:
        st.error("No tienes permisos para acceder a esta sección.")
        st.stop()

    page_header(
        "Usuarios",
        "Los operarios nuevos quedan pendientes hasta que aceptes su ingreso.",
        scope="Administración",
    )
    render_flash()

    try:
        with cargando("Cargando usuarios…"):
            usuarios = listar_usuarios(usuario=usuario)
    except (ErrorDatos, AuthorizationError) as exc:
        mostrar_error(exc, prefijo="No se pudieron cargar los usuarios.")
        boton_reintentar("usuarios")
        return

    if not usuarios:
        mostrar_vacio(
            "Aún no hay usuarios registrados. Las cuentas de operario aparecerán "
            "aquí después de registrarse desde el inicio de sesión."
        )
        return

    usuarios = sorted(usuarios, key=_orden)

    try:
        pendientes = listar_solicitudes_pendientes(usuario=usuario)
    except (ErrorDatos, AuthorizationError) as exc:
        pendientes = []
        mostrar_error(exc, prefijo="No se pudieron cargar las solicitudes pendientes.")
    ruts_pendientes = {str(fila.get("rut_usuario") or "") for fila in pendientes}

    abierta = barra_acciones(
        "usr",
        [
            Accion(
                "estado", "Activar / desactivar cuenta", ":material/toggle_on:",
                "Activar o desactivar una cuenta",
                "Conserva la cuenta y su historial.",
            ),
            Accion("editar", "Editar cuenta", ":material/edit:", "Editar una cuenta",
                   "Cambia su RUT, rol, área asignada o contraseña."),
            Accion("eliminar", "Eliminar cuenta", ":material/delete:", "Eliminar una cuenta",
                   "Disponible para cuentas ajenas sin historial."),
        ],
    )
    if abierta is not None:
        with panel_accion("usr", abierta):
            paneles = {"estado": _panel_estado, "editar": _panel_editar, "eliminar": _panel_eliminar}
            paneles[abierta.clave](usuarios, usuario)

    if pendientes:
        _solicitudes_pendientes(pendientes, usuario)

    # Se dibuja fuera del try de datos: un fallo de renderizado no debe
    # presentarse como un error de conexión a Supabase.
    _metricas(usuarios)

    col_buscar, col_rol, col_estado, col_area = st.columns(
        [2.2, 1.1, 1.1, 1.3], gap="medium"
    )
    with col_buscar:
        texto = st.text_input(
            "Buscar usuario",
            placeholder="Nombre o RUT",
            key="usr_buscar",
        )
    with col_rol:
        rol = st.selectbox("Rol", ROLES, key="usr_rol")
    with col_estado:
        estado = st.selectbox("Estado", ESTADOS, key="usr_estado")
    with col_area:
        areas = sorted(
            {_area_texto(fila.get("area_asignada")) for fila in usuarios},
            key=lambda valor: (valor.casefold(), valor),
        )
        opciones_area = [TODAS_LAS_AREAS] + [
            nombre for nombre in areas if nombre != TODAS_LAS_AREAS
        ]
        area = st.selectbox("Área", opciones_area, key="usr_area")

    filtradas = filtrar_usuarios(
        usuarios,
        texto=texto,
        rol=rol,
        estado=estado,
        area=area,
    )

    st.markdown(
        '<div class="ink-table-meta">'
        f"<span>{len(filtradas)} de {len(usuarios)} usuarios</span>"
        "<span>Sin contraseñas ni datos sensibles</span>"
        "</div>",
        unsafe_allow_html=True,
    )

    if not filtradas:
        mostrar_vacio(
            "No hay usuarios que coincidan con la búsqueda o los filtros "
            "seleccionados. Prueba con otro término o restablece los filtros."
        )
        if st.button("Limpiar filtros", key="usr_limpiar", type="secondary"):
            for clave in ("usr_buscar", "usr_rol", "usr_estado", "usr_area"):
                st.session_state.pop(clave, None)
            st.rerun()
        return

    st.markdown(
        _tabla_usuarios(
            filtradas,
            actual_rut=str(usuario.get("rut_usuario") or ""),
            pendientes=ruts_pendientes,
        ),
        unsafe_allow_html=True,
    )
