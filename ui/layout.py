"""Componentes visuales reutilizables."""
from __future__ import annotations

from html import escape
from typing import Any, Dict, Iterable, Optional

import streamlit as st

from ui.format import area_visible

TONOS_METRICA = {"default", "wine", "green", "amber", "red", "muted"}
TONOS_ESTADO = {
    "Disponible": "green",
    "Bajo": "amber",
    "Crítico": "red",
    "Sin stock": "muted",
    "Entrada": "green",
    "Salida": "red",
    "Merma": "amber",
    "Ajuste positivo": "green",
    "Ajuste negativo": "red",
}


def page_header(
    title: str,
    subtitle: Optional[str] = None,
    scope: Optional[str] = None,
) -> None:
    """Encabezado único de una pantalla: título, alcance y una sola bajada.

    Reúne en un bloque lo que antes eran tres piezas separadas (título,
    subtítulo y etiqueta de alcance) para no apilar textos.
    """
    # El HTML se arma sin líneas en blanco ni sangría: en markdown, una línea
    # vacía seguida de texto sangrado se muestra como bloque de código.
    scope_html = (
        f'<span class="ink-scope ink-scope--inline">{escape(str(scope))}</span>'
        if scope
        else ""
    )
    subtitle_html = (
        f'<p class="ink-page-subtitle">{escape(str(subtitle))}</p>'
        if subtitle
        else ""
    )
    st.markdown(
        '<div class="ink-page-head">'
        '<div class="ink-page-title-row">'
        f'<h1 class="ink-page-title">{escape(str(title))}</h1>'
        f"{scope_html}"
        "</div>"
        f"{subtitle_html}"
        "</div>",
        unsafe_allow_html=True,
    )


def section_title(title: str, hint: Optional[str] = None) -> None:
    """Título de sección con una nota corta en la misma línea."""
    hint_html = (
        f'<span class="ink-section-hint">{escape(str(hint))}</span>' if hint else ""
    )
    st.markdown(
        '<div class="ink-section">'
        f'<h3 class="ink-section-title">{escape(str(title))}</h3>'
        f"{hint_html}"
        "</div>",
        unsafe_allow_html=True,
    )


def hero_header(title: str, subtitle: Optional[str] = None) -> None:
    """Encabezado de portada con la fotografía del local."""
    subtitle_html = (
        f'<p class="ink-hero-subtitle">{escape(str(subtitle))}</p>'
        if subtitle
        else ""
    )
    st.markdown(
        '<div class="ink-hero"><div>'
        f'<h1 class="ink-hero-title">{escape(str(title))}</h1>'
        f"{subtitle_html}"
        "</div></div>",
        unsafe_allow_html=True,
    )


def top_bar(user: Optional[Dict[str, Any]] = None) -> None:
    """Barra de contexto con la marca y el usuario de la sesión."""
    if not user:
        return

    nombre = escape(str(user.get("nombre_usuario") or "Usuario"))
    rol = escape(str(user.get("rol") or ""))
    area = escape(area_visible(user.get("area_asignada")))
    area_html = f'<span class="ink-topbar-role">{area}</span>' if area else ""
    rol_html = f'<span class="ink-topbar-role">{rol}</span>' if rol else ""

    st.markdown(
        '<div class="ink-topbar">'
        '<div class="ink-topbar-brand">INKubiertos</div>'
        '<div class="ink-topbar-right">'
        f'<span class="ink-topbar-user">{nombre}</span>'
        f"{rol_html}{area_html}"
        "</div></div>",
        unsafe_allow_html=True,
    )


def metric_grid(
    items: Iterable[Dict[str, Any]],
    columns: Optional[int] = None,
) -> None:
    """Tarjetas de indicadores en una grilla responsive.

    Si no se indica `columns`, el ancho se deriva de la cantidad de
    indicadores recibidos.
    """
    tarjetas = []
    total = 0
    for item in items:
        total += 1
        tono = str(item.get("tone") or "default")
        if tono not in TONOS_METRICA:
            tono = "default"
        etiqueta = escape(str(item.get("label") or ""))
        valor_raw = item.get("value")
        valor = escape("—" if valor_raw is None else str(valor_raw))
        pista = item.get("hint")
        pista_html = (
            f'<div class="ink-metric-hint">{escape(str(pista))}</div>'
            if pista
            else ""
        )
        tarjetas.append(
            f'<div class="ink-metric ink-metric--{tono}">'
            f'<div class="ink-metric-label">{etiqueta}</div>'
            f'<div class="ink-metric-value">{valor}</div>'
            f"{pista_html}"
            "</div>"
        )

    # La grilla base tiene 5 columnas; para 1 a 4 tarjetas se ajusta el
    # número de columnas para que ocupen todo el ancho disponible.
    ancho = columns if columns else total
    clase = f" ink-metrics--{ancho}" if 1 <= ancho <= 4 else ""
    st.markdown(
        f'<div class="ink-metrics{clase}">{"".join(tarjetas)}</div>',
        unsafe_allow_html=True,
    )


def status_badge(label: Any, tone: Optional[str] = None) -> str:
    """Devuelve una etiqueta de estado con color semántico."""
    texto = str(label or "—")
    tono = tone or TONOS_ESTADO.get(texto, "muted")
    if tono not in TONOS_METRICA:
        tono = "muted"
    return (
        f'<span class="ink-status ink-status--{tono}">'
        f"{escape(texto)}</span>"
    )


def placeholder(title: str, message: str, badge: str = "Próxima etapa") -> None:
    """Tarjeta informativa para pantallas aún no implementadas."""
    st.markdown(
        f"""
        <div class="ink-placeholder">
            <div class="ink-placeholder-badge">{escape(badge)}</div>
            <div class="ink-placeholder-title">{escape(title)}</div>
            <p class="ink-placeholder-text">{escape(message)}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def empty_state(message: str) -> None:
    """Mensaje para listas o tablas sin datos."""
    st.markdown(
        f'<div class="ink-empty-state">{escape(message)}</div>',
        unsafe_allow_html=True,
    )
