"""Piezas visuales para las pantallas de carga de archivos.

Antes de subir un archivo la pantalla quedaba casi vacía (un párrafo y el
selector). Estas piezas dan estructura: una guía de pasos, la zona de carga
destacada (estilos en `ui/theme.py`) y una tarjeta que reserva el lugar de la
vista previa hasta que llega el archivo.
"""
from __future__ import annotations

from html import escape
from typing import Optional, Sequence, Tuple

import streamlit as st

_ICONO_HOJA = (
    '<svg viewBox="0 0 48 48" width="44" height="44" aria-hidden="true">'
    '<rect x="9" y="5" width="30" height="38" rx="5" fill="var(--ink-wine-soft)" '
    'stroke="var(--ink-wine)" stroke-width="2"/>'
    '<path d="M15 16h18M15 23h18M15 30h11" stroke="var(--ink-wine)" '
    'stroke-width="2.4" stroke-linecap="round"/>'
    "</svg>"
)


def guia_pasos(pasos: Sequence[Tuple[str, str]]) -> None:
    """Fila de pasos numerados: [(título, detalle), ...]."""
    tarjetas = "".join(
        '<div class="ink-paso">'
        f'<span class="ink-paso-num">{numero}</span>'
        "<div>"
        f'<div class="ink-paso-titulo">{escape(titulo)}</div>'
        f'<div class="ink-paso-detalle">{escape(detalle)}</div>'
        "</div>"
        "</div>"
        for numero, (titulo, detalle) in enumerate(pasos, start=1)
    )
    st.markdown(f'<div class="ink-pasos">{tarjetas}</div>', unsafe_allow_html=True)


def espera_archivo(
    titulo: str = "La vista previa aparecerá aquí",
    detalle: Optional[str] = None,
    chips: Sequence[str] = (),
) -> None:
    """Tarjeta que ocupa el lugar de la vista previa mientras no hay archivo."""
    chips_html = "".join(f'<span class="ink-espera-chip">{escape(c)}</span>' for c in chips)
    st.markdown(
        '<div class="ink-espera">'
        f"{_ICONO_HOJA}"
        f'<div class="ink-espera-titulo">{escape(titulo)}</div>'
        + (f'<div class="ink-espera-detalle">{escape(detalle)}</div>' if detalle else "")
        + (f'<div class="ink-espera-chips">{chips_html}</div>' if chips_html else "")
        + "</div>",
        unsafe_allow_html=True,
    )
