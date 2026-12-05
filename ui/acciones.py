"""Barra de acciones superior y panel desplegable de cada acción.

Reemplaza los desplegables apilados al final de las pantallas de
administración: las acciones (registrar, editar, activar/desactivar, importar)
quedan como botones arriba de la página y la acción elegida se abre en un
panel justo debajo de la barra. Volver a pulsar el botón activo, o "Cerrar",
oculta el panel.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from html import escape
from typing import Iterator, Optional, Sequence

import streamlit as st


@dataclass(frozen=True)
class Accion:
    clave: str
    etiqueta: str
    icono: str = ""
    titulo: str = ""
    descripcion: str = ""


def _estado(clave: str) -> str:
    return f"{clave}_accion"


def barra_acciones(
    clave: str,
    acciones: Sequence[Accion],
    *,
    por_defecto: Optional[str] = None,
    minimo_columnas: int = 3,
) -> Optional[Accion]:
    """Dibuja los botones de acción y devuelve la acción abierta (o None).

    `por_defecto` abre una acción la primera vez que se visita la pantalla,
    por ejemplo "registrar" cuando el catálogo está vacío.
    """
    llave = _estado(clave)
    if llave not in st.session_state:
        st.session_state[llave] = por_defecto

    activa = st.session_state.get(llave)
    if activa not in {accion.clave for accion in acciones}:
        activa = None

    with st.container(key=f"ink-acciones-{clave}"):
        # Con pocas acciones los botones no se estiran a todo el ancho.
        columnas = st.columns(max(len(acciones), minimo_columnas), gap="small")
        for columna, accion in zip(columnas, acciones):
            with columna:
                if st.button(
                    accion.etiqueta,
                    key=f"{clave}_btn_{accion.clave}",
                    icon=accion.icono or None,
                    type="primary" if accion.clave == activa else "secondary",
                    width="stretch",
                ):
                    st.session_state[llave] = (
                        None if accion.clave == activa else accion.clave
                    )
                    st.rerun()

    return next((accion for accion in acciones if accion.clave == activa), None)


def cerrar_accion(clave: str) -> None:
    """Oculta el panel de acción abierto de la pantalla `clave`."""
    st.session_state[_estado(clave)] = None


@contextmanager
def panel_accion(clave: str, accion: Accion) -> Iterator[None]:
    """Contenedor con título, descripción y botón para cerrar la acción."""
    with st.container(border=True, key=f"ink-panel-{clave}"):
        col_titulo, col_cerrar = st.columns([6, 1], vertical_alignment="center")
        with col_titulo:
            st.markdown(
                '<div class="ink-panel-head">'
                f'<div class="ink-panel-title">{escape(accion.titulo or accion.etiqueta)}</div>'
                + (
                    f'<div class="ink-panel-desc">{escape(accion.descripcion)}</div>'
                    if accion.descripcion
                    else ""
                )
                + "</div>",
                unsafe_allow_html=True,
            )
        with col_cerrar:
            if st.button(
                "Cerrar",
                key=f"{clave}_cerrar",
                icon=":material/close:",
                type="tertiary",
                width="stretch",
            ):
                cerrar_accion(clave)
                st.rerun()
        yield
