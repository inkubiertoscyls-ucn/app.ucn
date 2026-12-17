"""Tema visual de INKubiertos.

Concentra los tokens de diseño extraídos del mockup y el CSS que adapta
Streamlit a la identidad visual del proyecto. No contiene lógica de negocio.
"""
import streamlit as st

from ui.imagenes import FONDO

# Tokens de color para gráficos (mismos valores que las variables CSS).
WINE = "#800020"
AMBER = "#E58E19"
RED = "#C6282D"
GREEN = "#1E7F47"
TEXT = "#111113"
MUTED = "#6B6B70"
MUTED_SOFT = "#9A9AA1"
BORDER_SOFT = "#E7E7EA"

CSS = """
<style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

    :root {
        --ink-sidebar: #0E0E0F;
        --ink-sidebar-hover: #1A1A1D;
        --ink-sidebar-border: #26262A;
        --ink-surface: #FFFFFF;
        --ink-canvas: #F9F9FB;
        --ink-border: #D1D1D6;
        --ink-border-soft: #E7E7EA;
        --ink-wine: #800020;
        --ink-wine-dark: #5C0017;
        --ink-wine-soft: #F7E9ED;
        --ink-amber: #E58E19;
        --ink-amber-soft: #FDF3E3;
        --ink-red: #C6282D;
        --ink-red-soft: #FBEAEA;
        --ink-green: #1E7F47;
        --ink-green-soft: #E8F7ED;
        --ink-text: #111113;
        --ink-muted: #6B6B70;
        --ink-muted-soft: #9A9AA1;
        --ink-sidebar-card: #151517;
        --ink-sidebar-line: #242427;
        --ink-sidebar-text-soft: #A6A6AD;
        --ink-sidebar-label: #6F6F77;
        --ink-fondo: url('__FONDO__');
    }

    html, body, [class*="css"] {
        font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
    }

    /* Streamlit fija su propia fuente y relleno en los títulos de markdown;
       este selector tiene la misma especificidad y se carga después. */
    .stApp h1, .stApp h2, .stApp h3, .stApp h4 {
        font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
    }

    .stApp {
        background: var(--ink-canvas);
    }

    #MainMenu, footer {
        visibility: hidden;
    }

    .stApp [data-testid="stHeader"] {
        background: transparent !important;
        height: 2.25rem;
    }

    /* Se ocultan las acciones de Streamlit, pero no la barra completa: en ella
       vive el botón que abre el menú lateral, el único acceso a la navegación
       en el celular (allí el menú parte cerrado). */
    [data-testid="stToolbarActions"],
    [data-testid="stMainMenu"],
    [data-testid="stAppDeployButton"],
    [data-testid="stStatusWidget"],
    [data-testid="stDecoration"] {
        display: none;
    }

    [data-testid="stExpandSidebarButton"] {
        background: var(--ink-sidebar);
        border-radius: 8px;
        width: 2.4rem;
        height: 2.4rem;
        box-shadow: 0 2px 8px rgba(14, 14, 15, 0.18);
    }

    [data-testid="stExpandSidebarButton"] span {
        color: #FFFFFF !important;
    }

    /* Con el menú cerrado, el botón para abrirlo ocupa la esquina superior:
       se baja el contenido para que no lo tape. */
    .stApp:has([data-testid="stExpandSidebarButton"]) .block-container {
        padding-top: 4.25rem;
    }

    /* Contenedor oculto para scripts de comportamiento (cerrar el menú). */
    .st-key-ink-js,
    .st-key-ink-js-camara {
        display: none;
    }

    .block-container {
        max-width: 1280px;
        padding: 1.25rem 2.5rem 3rem 2.5rem;
    }

    /* ---------------------------------------------------------------
       Sidebar
       --------------------------------------------------------------- */
    [data-testid="stSidebar"] {
        background: var(--ink-sidebar);
        border-right: 1px solid var(--ink-sidebar-border);
    }

    /* Ancho fijo solo con el menú abierto y en pantallas medianas o grandes:
       al colapsarlo Streamlit lo oculta y en el celular usa todo el ancho. */
    @media (min-width: 640px) {
        [data-testid="stSidebar"][data-collapsed="false"] {
            min-width: 248px;
            max-width: 248px;
        }
    }

    [data-testid="stSidebar"] [data-testid="stSidebarContent"] {
        padding: 1rem 0.75rem 1.25rem 0.75rem;
        min-height: calc(100vh - 2.25rem);
        display: flex;
        flex-direction: column;
    }

    [data-testid="stSidebar"] [data-testid="stSidebarUserContent"] {
        padding: 0;
    }

    .ink-sidebar-brand {
        padding: 0.1rem 0.5rem 0.9rem 0.5rem;
        text-align: center;
    }

    .ink-sidebar-logo {
        display: block;
        width: 100%;
        max-width: 170px;
        height: auto;
        margin: 0 auto 0.35rem auto;
    }

    .ink-sidebar-subtitle {
        color: var(--ink-muted-soft);
        font-size: 0.72rem;
        margin-top: 0.2rem;
        letter-spacing: 0.01em;
    }

    .ink-sidebar-user {
        background: var(--ink-sidebar-card);
        border: 1px solid var(--ink-sidebar-line);
        border-radius: 10px;
        padding: 0.7rem 0.75rem;
        margin: 0 0.15rem 1rem 0.15rem;
    }

    .ink-sidebar-user-name {
        color: #FFFFFF;
        font-size: 0.84rem;
        font-weight: 600;
        line-height: 1.2;
        overflow: hidden;
        text-overflow: ellipsis;
        white-space: nowrap;
    }

    .ink-sidebar-user-role {
        color: var(--ink-sidebar-text-soft);
        font-size: 0.72rem;
        margin-top: 0.15rem;
    }

    .ink-sidebar-label {
        color: var(--ink-sidebar-label);
        font-size: 0.64rem;
        font-weight: 700;
        letter-spacing: 0.09em;
        text-transform: uppercase;
        padding: 0 0.55rem;
        margin: 0.25rem 0 0.4rem 0;
    }

    .ink-sidebar-rule {
        border-top: 1px solid var(--ink-sidebar-line);
        margin: 0.8rem 0.35rem 0.8rem 0.35rem;
    }

    .ink-sidebar-spacer {
        flex: 1 1 auto;
        min-height: 1.25rem;
    }

    [data-testid="stSidebar"] .stButton > button {
        background: transparent;
        color: #C7C7CE;
        border: 1px solid transparent;
        border-radius: 8px;
        text-align: left;
        justify-content: flex-start;
        padding: 0.55rem 0.65rem;
        font-weight: 500;
        font-size: 0.86rem;
        min-height: 2.35rem;
        margin-bottom: 0.1rem;
        transition: background 120ms ease, color 120ms ease;
    }

    [data-testid="stSidebar"] .stButton > button:hover {
        background: var(--ink-sidebar-hover);
        color: #FFFFFF;
        border-color: transparent;
    }

    [data-testid="stSidebar"] .stButton > button[kind="primary"],
    [data-testid="stSidebar"] .stButton > button[data-testid="stBaseButton-primary"] {
        background: var(--ink-wine);
        color: #FFFFFF;
        border-color: var(--ink-wine);
        font-weight: 600;
    }

    [data-testid="stSidebar"] .stButton > button[kind="primary"]:hover,
    [data-testid="stSidebar"] .stButton > button[data-testid="stBaseButton-primary"]:hover {
        background: var(--ink-wine-dark);
        border-color: var(--ink-wine-dark);
    }

    [data-testid="stSidebar"] .stButton > button p {
        font-size: 0.86rem;
    }

    /* ---------------------------------------------------------------
       Tipografía y encabezados
       --------------------------------------------------------------- */
    h1, h2, h3, h4 {
        color: var(--ink-text);
        letter-spacing: -0.02em;
    }

    h1 {
        font-size: 1.9rem;
        font-weight: 800;
        margin-bottom: 0.15rem;
    }

    h2 {
        font-size: 1.25rem;
        font-weight: 700;
        margin-top: 1.75rem;
        margin-bottom: 0.8rem;
    }

    h3 {
        font-size: 1.02rem;
        font-weight: 650;
    }

    p {
        color: var(--ink-text);
    }

    /* La etiqueta de los botones es un <p>: debe heredar el color del botón
       (blanco en los primarios) en vez del color de texto general. */
    .stButton button p,
    .stDownloadButton button p,
    [data-testid="stFormSubmitButton"] button p {
        color: inherit;
    }

    .ink-page-head {
        margin: 0.15rem 0 1.4rem 0;
    }

    .ink-page-head .ink-page-title {
        padding: 0;
        color: var(--ink-text);
        font-size: 1.9rem;
        font-weight: 800;
        letter-spacing: -0.03em;
        line-height: 1.15;
        margin: 0;
    }

    .ink-page-subtitle {
        color: var(--ink-muted);
        font-size: 0.92rem;
        margin: 0.3rem 0 0 0;
        line-height: 1.45;
    }

    .ink-page-title-row {
        display: flex;
        align-items: center;
        flex-wrap: wrap;
        gap: 0.4rem 0.75rem;
    }

    .ink-scope.ink-scope--inline {
        margin: 0;
        font-size: 0.74rem;
    }

    /* Título de sección con nota en la misma línea */
    .ink-section {
        display: flex;
        align-items: baseline;
        flex-wrap: wrap;
        gap: 0.25rem 0.75rem;
        margin: 1.6rem 0 0.6rem 0;
    }
    .stApp .ink-section .ink-section-title {
        margin: 0;
        padding: 0;
        font-size: 1.15rem;
        font-weight: 700;
        color: var(--ink-text);
        letter-spacing: -0.01em;
    }
    .ink-section-hint {
        font-size: 0.82rem;
        color: var(--ink-muted);
    }

    /* Tarjetas métricas heredadas */
    .metric-card {
        background: var(--ink-surface);
        border: 1px solid var(--ink-border-soft);
        border-radius: 12px;
        padding: 1.1rem 1.2rem;
        box-shadow: 0 1px 2px rgba(17, 17, 19, 0.03);
    }

    .metric-label {
        color: var(--ink-muted);
        font-size: 0.7rem;
        font-weight: 700;
        margin-bottom: 0.35rem;
        text-transform: uppercase;
        letter-spacing: 0.055em;
    }

    .metric-value {
        color: var(--ink-text);
        font-size: 1.9rem;
        font-weight: 800;
        line-height: 1.1;
        letter-spacing: -0.03em;
    }

    /* Barra superior de contexto */
    .ink-topbar {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 1rem;
        padding: 0.15rem 0 1rem 0;
        border-bottom: 1px solid var(--ink-border-soft);
        margin-bottom: 1.5rem;
    }

    .ink-topbar-brand {
        color: var(--ink-text);
        font-size: 1.02rem;
        font-weight: 800;
        letter-spacing: -0.035em;
    }

    .ink-topbar-right {
        display: flex;
        align-items: center;
        gap: 0.65rem;
        color: var(--ink-muted);
        font-size: 0.78rem;
    }

    .ink-topbar-user {
        font-weight: 600;
        color: var(--ink-text);
    }

    .ink-topbar-role {
        background: var(--ink-canvas);
        border: 1px solid var(--ink-border);
        border-radius: 999px;
        padding: 0.18rem 0.55rem;
        font-size: 0.7rem;
        color: var(--ink-muted);
        white-space: nowrap;
    }

    /* ---------------------------------------------------------------
       Botones, formularios e inputs
       --------------------------------------------------------------- */
    .stButton > button,
    [data-testid="stFormSubmitButton"] > button {
        border-radius: 8px;
        font-weight: 600;
        font-size: 0.86rem;
        min-height: 2.5rem;
        transition: background 120ms ease, border-color 120ms ease, color 120ms ease;
    }

    .stButton > button[kind="primary"],
    [data-testid="stFormSubmitButton"] > button[kind="primary"],
    .stButton > button[data-testid="stBaseButton-primary"],
    [data-testid="stFormSubmitButton"] > button[data-testid="stBaseButton-primary"] {
        background: var(--ink-wine);
        color: #FFFFFF;
        border: 1px solid var(--ink-wine);
    }

    .stButton > button[kind="primary"]:hover,
    [data-testid="stFormSubmitButton"] > button[kind="primary"]:hover,
    .stButton > button[data-testid="stBaseButton-primary"]:hover,
    [data-testid="stFormSubmitButton"] > button[data-testid="stBaseButton-primary"]:hover {
        background: var(--ink-wine-dark);
        border-color: var(--ink-wine-dark);
        color: #FFFFFF;
    }

    .stButton > button[kind="secondary"],
    [data-testid="stFormSubmitButton"] > button[kind="secondary"] {
        background: var(--ink-surface);
        color: var(--ink-text);
        border: 1px solid var(--ink-border);
    }

    .stButton > button[kind="secondary"]:hover,
    [data-testid="stFormSubmitButton"] > button[kind="secondary"]:hover {
        background: var(--ink-canvas);
        border-color: #B9B9C1;
    }

    .stButton > button[kind="tertiary"],
    [data-testid="stFormSubmitButton"] > button[kind="tertiary"] {
        background: transparent;
        color: var(--ink-muted);
        border: 1px solid transparent;
        font-weight: 500;
    }

    .stButton > button[kind="tertiary"]:hover,
    [data-testid="stFormSubmitButton"] > button[kind="tertiary"]:hover {
        color: var(--ink-wine);
        background: var(--ink-wine-soft);
    }

    [data-testid="stForm"] {
        background: var(--ink-surface);
        border: 1px solid var(--ink-border-soft);
        border-radius: 12px;
        padding: 1.25rem 1.35rem;
        box-shadow: 0 1px 2px rgba(17, 17, 19, 0.03);
    }

    [data-baseweb="input"],
    [data-baseweb="textarea"],
    [data-baseweb="select"] > div {
        border-radius: 8px !important;
        border-color: var(--ink-border) !important;
        background: #FFFFFF !important;
    }

    [data-baseweb="input"]:focus-within,
    [data-baseweb="textarea"]:focus-within,
    [data-baseweb="select"] > div:focus-within {
        border-color: var(--ink-wine) !important;
        box-shadow: 0 0 0 1px var(--ink-wine) !important;
    }

    [data-testid="stWidgetLabel"] p,
    .stTextInput label,
    .stSelectbox label,
    .stNumberInput label,
    .stTextArea label {
        color: var(--ink-text);
        font-size: 0.82rem;
        font-weight: 600;
    }

    [data-testid="stCaptionContainer"] {
        color: var(--ink-muted);
    }

    [data-testid="stAlert"] {
        border-radius: 10px;
    }

    hr {
        border-color: var(--ink-border-soft);
    }

    /* ---------------------------------------------------------------
       Portada del inicio (fotografía del local)
       --------------------------------------------------------------- */
    .ink-hero {
        border-radius: 14px;
        overflow: hidden;
        min-height: 150px;
        padding: 1.6rem 1.8rem;
        margin: 0 0 1.4rem 0;
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 1.5rem;
        background:
            linear-gradient(90deg, rgba(14, 14, 15, 0.92) 0%, rgba(14, 14, 15, 0.70) 45%, rgba(92, 0, 23, 0.35) 100%),
            var(--ink-fondo) center 60% / cover no-repeat,
            var(--ink-sidebar);
        box-shadow: 0 8px 24px rgba(14, 14, 15, 0.12);
    }

    .ink-hero .ink-hero-title {
        color: #FFFFFF;
        padding: 0;
        font-size: 1.85rem;
        font-weight: 800;
        letter-spacing: -0.03em;
        line-height: 1.15;
        margin: 0;
    }

    .ink-hero-subtitle {
        color: #E7E7EA;
        font-size: 0.92rem;
        margin: 0.35rem 0 0 0;
        line-height: 1.45;
    }

    @media (max-width: 640px) {
        .ink-hero {
            padding: 1.25rem;
        }
    }

    /* ---------------------------------------------------------------
       Login
       --------------------------------------------------------------- */
    .ink-login-wrap {
        padding-top: 1.1rem;
    }

    .ink-login-brand {
        /* Fotografía del local con un velo oscuro para que el texto se lea. */
        background:
            linear-gradient(180deg, rgba(14, 14, 15, 0.55) 0%, rgba(14, 14, 15, 0.30) 40%, rgba(14, 14, 15, 0.92) 100%),
            linear-gradient(135deg, rgba(92, 0, 23, 0.45) 0%, rgba(14, 14, 15, 0) 60%),
            var(--ink-fondo) center / cover no-repeat,
            var(--ink-sidebar);
        border: 1px solid var(--ink-sidebar-line);
        border-radius: 16px;
        min-height: 560px;
        padding: 2.4rem 2.6rem;
        display: flex;
        flex-direction: column;
        justify-content: space-between;
        box-shadow: 0 10px 30px rgba(14, 14, 15, 0.18);
        overflow: hidden;
    }

    .ink-login-logo {
        display: block;
        width: 100%;
        max-width: 260px;
        height: auto;
        filter: drop-shadow(0 4px 14px rgba(0, 0, 0, 0.55));
    }

    .ink-login-tagline {
        color: #E7E7EA;
        text-shadow: 0 1px 8px rgba(0, 0, 0, 0.6);
        font-size: 1.02rem;
        margin-top: 0.65rem;
        max-width: 15rem;
        line-height: 1.45;
    }

    .ink-login-brand-copy {
        color: #C7C7CE;
        font-size: 0.86rem;
        line-height: 1.6;
        max-width: 17rem;
        margin-bottom: 0.25rem;
    }

    .ink-login-brand-rule {
        border-top: 1px solid rgba(255, 255, 255, 0.18);
        margin: 1.4rem 0;
    }

    .ink-login-brand-foot {
        color: var(--ink-sidebar-text-soft);
        font-size: 0.72rem;
        letter-spacing: 0.01em;
    }

    .ink-login-panel {
        padding: 1.4rem 0.5rem 0.5rem 1.4rem;
    }

    .ink-login-title {
        color: var(--ink-text);
        font-size: 2rem;
        font-weight: 800;
        letter-spacing: -0.035em;
        margin: 0;
    }

    .ink-login-subtitle {
        color: var(--ink-muted);
        font-size: 0.92rem;
        margin: 0.35rem 0 1.5rem 0;
        line-height: 1.5;
    }

    .ink-login-alt {
        color: var(--ink-muted);
        font-size: 0.8rem;
        text-align: center;
        margin-top: 0.9rem;
    }

    .ink-login-divider {
        display: flex;
        align-items: center;
        gap: 0.75rem;
        color: var(--ink-muted-soft);
        font-size: 0.72rem;
        margin: 1.1rem 0 0.35rem 0;
    }

    .ink-login-divider::before,
    .ink-login-divider::after {
        content: "";
        height: 1px;
        background: var(--ink-border-soft);
        flex: 1;
    }

    .ink-auth-note {
        background: var(--ink-canvas);
        border: 1px solid var(--ink-border-soft);
        border-radius: 10px;
        padding: 1rem 1.1rem;
        color: var(--ink-muted);
        font-size: 0.84rem;
        line-height: 1.55;
    }

    /* ---------------------------------------------------------------
       Estados y placeholders
       --------------------------------------------------------------- */
    .ink-placeholder {
        background: var(--ink-surface);
        border: 1px solid var(--ink-border-soft);
        border-radius: 12px;
        padding: 2.2rem 1.75rem;
        text-align: center;
    }

    .ink-placeholder-badge {
        display: inline-block;
        background: var(--ink-wine-soft);
        color: var(--ink-wine);
        border: 1px solid #E9CCD5;
        border-radius: 999px;
        padding: 0.2rem 0.65rem;
        font-size: 0.68rem;
        font-weight: 700;
        letter-spacing: 0.05em;
        text-transform: uppercase;
        margin-bottom: 0.8rem;
    }

    .ink-placeholder-title {
        color: var(--ink-text);
        font-size: 1.1rem;
        font-weight: 700;
        margin: 0 0 0.35rem 0;
    }

    .ink-placeholder-text {
        color: var(--ink-muted);
        font-size: 0.86rem;
        line-height: 1.55;
        max-width: 34rem;
        margin: 0 auto;
    }

    .ink-empty-state {
        background: var(--ink-surface);
        border: 1px dashed var(--ink-border);
        border-radius: 12px;
        padding: 2rem 1.5rem;
        text-align: center;
        color: var(--ink-muted);
        font-size: 0.86rem;
    }

    /* ---------------------------------------------------------------
       Dashboard e inventario
       --------------------------------------------------------------- */
    .ink-scope {
        display: inline-flex;
        align-items: center;
        gap: 0.4rem;
        background: var(--ink-wine-soft);
        border: 1px solid #E9CCD5;
        color: var(--ink-wine);
        border-radius: 999px;
        padding: 0.22rem 0.65rem;
        font-size: 0.72rem;
        font-weight: 600;
        margin: 0 0 1rem 0;
    }

    .ink-metrics {
        display: grid;
        grid-template-columns: repeat(5, minmax(0, 1fr));
        gap: 0.85rem;
        margin: 0.2rem 0 1.15rem 0;
    }

    .ink-metric {
        background: var(--ink-surface);
        border: 1px solid var(--ink-border-soft);
        border-top: 3px solid var(--ink-border);
        border-radius: 12px;
        padding: 0.95rem 1rem 1rem 1rem;
        box-shadow: 0 1px 2px rgba(17, 17, 19, 0.03);
        min-width: 0;
    }

    .ink-metric--wine { border-top-color: var(--ink-wine); }
    .ink-metric--green { border-top-color: var(--ink-green); }
    .ink-metric--amber { border-top-color: var(--ink-amber); }
    .ink-metric--red { border-top-color: var(--ink-red); }
    .ink-metric--muted { border-top-color: var(--ink-muted-soft); }

    .ink-metric-label {
        color: var(--ink-muted);
        font-size: 0.67rem;
        font-weight: 700;
        letter-spacing: 0.055em;
        text-transform: uppercase;
        line-height: 1.3;
        margin-bottom: 0.35rem;
    }

    .ink-metric-value {
        color: var(--ink-text);
        font-size: 1.72rem;
        font-weight: 800;
        line-height: 1.1;
        letter-spacing: -0.03em;
        font-variant-numeric: tabular-nums;
    }

    .ink-metric-hint {
        color: var(--ink-muted);
        font-size: 0.71rem;
        line-height: 1.35;
        margin-top: 0.35rem;
    }

    .ink-panel {
        background: var(--ink-surface);
        border: 1px solid var(--ink-border-soft);
        border-radius: 12px;
        padding: 1.15rem 1.25rem;
        box-shadow: 0 1px 2px rgba(17, 17, 19, 0.03);
        height: 100%;
        margin-bottom: 1rem;
    }

    .ink-panel--value {
        border-left: 3px solid var(--ink-wine);
    }

    .ink-panel-label {
        color: var(--ink-muted);
        font-size: 0.68rem;
        font-weight: 700;
        letter-spacing: 0.055em;
        text-transform: uppercase;
        margin-bottom: 0.4rem;
    }

    .ink-panel-value {
        color: var(--ink-text);
        font-size: 1.9rem;
        font-weight: 800;
        letter-spacing: -0.035em;
        line-height: 1.15;
        font-variant-numeric: tabular-nums;
    }

    .ink-panel-value--muted {
        color: var(--ink-muted-soft);
    }

    .ink-panel-stamp {
        color: var(--ink-text);
        font-size: 1.05rem;
        font-weight: 700;
        letter-spacing: -0.01em;
        line-height: 1.35;
        font-variant-numeric: tabular-nums;
    }

    .ink-panel-hint {
        color: var(--ink-muted);
        font-size: 0.76rem;
        line-height: 1.45;
        margin-top: 0.3rem;
    }

    .ink-table-meta {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 1rem;
        flex-wrap: wrap;
        color: var(--ink-muted);
        font-size: 0.76rem;
        margin: 0.1rem 0 0.7rem 0;
    }

    .ink-table-wrap {
        background: var(--ink-surface);
        border: 1px solid var(--ink-border-soft);
        border-radius: 12px;
        overflow-x: auto;
        box-shadow: 0 1px 2px rgba(17, 17, 19, 0.03);
    }

    .ink-table {
        width: 100%;
        border-collapse: collapse;
        font-size: 0.82rem;
    }

    .ink-table th {
        background: #FCFCFD;
        border-bottom: 1px solid var(--ink-border-soft);
        color: var(--ink-muted);
        font-size: 0.66rem;
        font-weight: 700;
        letter-spacing: 0.06em;
        padding: 0.75rem 1rem;
        text-align: left;
        text-transform: uppercase;
        white-space: nowrap;
    }

    .ink-table td {
        border-bottom: 1px solid var(--ink-border-soft);
        color: var(--ink-text);
        padding: 0.72rem 1rem;
        vertical-align: middle;
    }

    .ink-table tr:last-child td {
        border-bottom: none;
    }

    .ink-table tbody tr:hover {
        background: #FAFAFC;
    }

    .ink-table .is-num {
        text-align: right;
        white-space: nowrap;
        font-variant-numeric: tabular-nums;
    }

    .ink-table .is-date {
        white-space: nowrap;
        color: var(--ink-muted);
    }

    .ink-product-name {
        font-weight: 600;
    }

    .ink-muted {
        color: var(--ink-muted);
    }

    .ink-row--bajo { background: #FFFCF5; }
    .ink-row--critico { background: #FDF7F7; }
    .ink-row--sin-stock { background: #FAFAFB; }

    .ink-table tbody tr.ink-row--bajo:hover { background: #FFF9EC; }
    .ink-table tbody tr.ink-row--critico:hover { background: #FCEFEF; }
    .ink-table tbody tr.ink-row--sin-stock:hover { background: #F4F4F7; }

    .ink-status {
        display: inline-flex;
        align-items: center;
        gap: 0.35rem;
        border-radius: 999px;
        padding: 0.2rem 0.55rem;
        font-size: 0.7rem;
        font-weight: 700;
        line-height: 1.2;
        white-space: nowrap;
    }

    .ink-status::before {
        content: "";
        width: 0.38rem;
        height: 0.38rem;
        border-radius: 50%;
        background: currentColor;
        flex: 0 0 auto;
    }

    .ink-status--green { color: var(--ink-green); background: var(--ink-green-soft); }
    .ink-status--amber { color: var(--ink-amber); background: var(--ink-amber-soft); }
    .ink-status--red { color: var(--ink-red); background: var(--ink-red-soft); }
    .ink-status--wine { color: var(--ink-wine); background: var(--ink-wine-soft); }
    .ink-status--muted { color: var(--ink-muted); background: var(--ink-canvas); }
    .ink-status--default { color: var(--ink-text); background: var(--ink-canvas); }

    .ink-metrics--1 { grid-template-columns: minmax(0, 1fr); }
    .ink-metrics--2 { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .ink-metrics--3 { grid-template-columns: repeat(3, minmax(0, 1fr)); }
    .ink-metrics--4 { grid-template-columns: repeat(4, minmax(0, 1fr)); }

    .ink-stock-preview {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 1rem;
        flex-wrap: wrap;
        background: var(--ink-canvas);
        border: 1px solid var(--ink-border-soft);
        border-radius: 10px;
        padding: 0.85rem 1rem;
        margin: 0.4rem 0 0.9rem 0;
    }

    .ink-stock-preview-label {
        color: var(--ink-muted);
        font-size: 0.7rem;
        font-weight: 700;
        letter-spacing: 0.05em;
        text-transform: uppercase;
    }

    .ink-stock-preview-value {
        color: var(--ink-text);
        font-size: 1.25rem;
        font-weight: 800;
        line-height: 1.2;
        font-variant-numeric: tabular-nums;
    }

    .ink-stock-preview-value--danger { color: var(--ink-red); }
    .ink-stock-preview-value--ok { color: var(--ink-green); }

    .ink-delta {
        font-weight: 700;
        font-variant-numeric: tabular-nums;
        white-space: nowrap;
    }

    .ink-delta.is-pos { color: var(--ink-green); }
    .ink-delta.is-neg { color: var(--ink-red); }

    .ink-stock-preview-detail {
        color: var(--ink-muted);
        font-size: 0.78rem;
        margin-top: 0.15rem;
    }

    .ink-data-note {
        background: var(--ink-wine-soft);
        border-left: 3px solid var(--ink-wine);
        border-radius: 8px;
        color: var(--ink-wine-dark);
        font-size: 0.8rem;
        line-height: 1.5;
        padding: 0.7rem 0.9rem;
        margin: 0.2rem 0 1rem 0;
    }

    @media (max-width: 1100px) {
        .ink-metrics {
            grid-template-columns: repeat(2, minmax(0, 1fr));
        }
    }

    @media (max-width: 640px) {
        .ink-metrics {
            grid-template-columns: 1fr;
        }

        .ink-panel-value {
            font-size: 1.55rem;
        }
    }

    /* ---------------------------------------------------------------
       Barra de acciones superior y panel de la acción abierta
       --------------------------------------------------------------- */
    [class*="st-key-ink-acciones-"] {
        background: var(--ink-surface);
        border: 1px solid var(--ink-border-soft);
        border-radius: 12px;
        padding: 0.6rem;
        margin: 0.35rem 0 0.9rem 0;
        box-shadow: 0 1px 2px rgba(17, 17, 19, 0.03);
    }

    [class*="st-key-ink-acciones-"] .stButton > button {
        min-height: 2.9rem;
        border-radius: 10px;
    }

    [class*="st-key-ink-acciones-"] .stButton > button[kind="secondary"] {
        background: var(--ink-canvas);
        border-color: var(--ink-border-soft);
    }

    [class*="st-key-ink-acciones-"] .stButton > button[kind="secondary"]:hover {
        background: var(--ink-wine-soft);
        border-color: var(--ink-wine);
        color: var(--ink-wine);
    }

    [class*="st-key-ink-filtros-"] {
        background: var(--ink-surface);
        border: 1px solid var(--ink-border-soft);
        border-radius: 12px;
        padding: 0.85rem 1rem 0.4rem 1rem;
        margin: 0.2rem 0 1rem 0;
        box-shadow: 0 1px 2px rgba(17, 17, 19, 0.03);
    }

    /* Selector de vista tipo pestañas dentro de la barra de acciones */
    [class*="st-key-ink-acciones-"] [data-testid="stButtonGroup"] button {
        min-height: 2.7rem;
        font-weight: 600;
    }
    [class*="st-key-ink-acciones-"] [data-testid="stButtonGroup"] button[kind="segmented_controlActive"] {
        background: var(--ink-wine);
        border-color: var(--ink-wine);
        color: #FFFFFF;
    }

    [class*="st-key-ink-panel-"] {
        background: var(--ink-surface);
        border-left: 4px solid var(--ink-wine) !important;
        border-radius: 12px !important;
        box-shadow: 0 6px 18px rgba(17, 17, 19, 0.06);
        margin-bottom: 1.1rem;
    }

    [class*="st-key-ink-panel-"] [data-testid="stForm"] {
        border: none;
        padding: 0;
        box-shadow: none;
    }

    .ink-panel-head { padding: 0.1rem 0 0.2rem 0; }
    .ink-panel-title {
        font-size: 1.02rem;
        font-weight: 700;
        color: var(--ink-text);
    }
    .ink-panel-desc {
        font-size: 0.84rem;
        color: var(--ink-muted);
        margin-top: 0.15rem;
    }

    /* Tabla de solicitudes pendientes con acciones por fila. */
    [class*="st-key-ink-pendientes"] {
        background: var(--ink-surface);
        border: 1px solid var(--ink-border-soft);
        border-top: 3px solid var(--ink-amber);
        border-radius: 12px;
        padding: 0.85rem 1rem;
        margin-bottom: 1.1rem;
    }
    .ink-pend-head {
        font-size: 0.74rem;
        font-weight: 700;
        letter-spacing: 0.04em;
        text-transform: uppercase;
        color: var(--ink-muted);
    }
    .ink-pend-cell { font-size: 0.9rem; color: var(--ink-text); }
    .ink-pend-cell small { color: var(--ink-muted); }

    /* ---------------------------------------------------------------
       Carga de archivos: pasos, zona de carga y espera de vista previa
       --------------------------------------------------------------- */
    .ink-pasos {
        display: grid;
        grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
        gap: 0.75rem;
        margin: 0.2rem 0 1rem 0;
    }
    .ink-paso {
        display: flex;
        gap: 0.7rem;
        align-items: flex-start;
        background: var(--ink-surface);
        border: 1px solid var(--ink-border-soft);
        border-radius: 12px;
        padding: 0.8rem 0.9rem;
    }
    .ink-paso-num {
        flex: 0 0 auto;
        width: 1.75rem;
        height: 1.75rem;
        border-radius: 999px;
        background: var(--ink-wine);
        color: #FFFFFF;
        font-weight: 700;
        font-size: 0.85rem;
        display: inline-flex;
        align-items: center;
        justify-content: center;
    }
    .ink-paso-titulo { font-weight: 700; font-size: 0.9rem; color: var(--ink-text); }
    .ink-paso-detalle { font-size: 0.8rem; color: var(--ink-muted); margin-top: 0.1rem; }

    [data-testid="stFileUploaderDropzone"] {
        min-height: 7.5rem;
        background: var(--ink-wine-soft);
        border: 2px dashed #D9A9B7;
        border-radius: 14px;
        transition: border-color 120ms ease, background 120ms ease;
    }
    [data-testid="stFileUploaderDropzone"]:hover {
        border-color: var(--ink-wine);
        background: #F3DEE4;
    }
    /* Botón de Streamlit para cambiar de cámara: solo aparece en el teléfono
       y por defecto es un ícono casi invisible sobre la imagen. */
    [data-testid="stCameraInputSwitchButton"] {
        mix-blend-mode: normal;
        opacity: 1;
    }
    [data-testid="stCameraInputSwitchButton"] button {
        min-height: 44px;
        padding: 0.3rem 0.9rem;
        background: rgba(17, 17, 19, 0.78);
        border: 1px solid rgba(255, 255, 255, 0.55);
        border-radius: 999px;
        color: #FFFFFF;
    }
    [data-testid="stCameraInputSwitchButton"] button::after {
        content: "Dar vuelta cámara";
        margin-left: 0.4rem;
        font-size: 0.85rem;
        font-weight: 600;
        color: #FFFFFF;
    }

    /* Textos en español: Streamlit trae "Take Photo" y "Clear photo" fijos.
       El de tomar la foto está dentro de la vista en vivo de la cámara. */
    [data-testid="stCameraInputButton"] {
        display: flex;
        flex-direction: row;
        align-items: center;
        justify-content: center;
        gap: 0.35rem;
        font-size: 0;
    }
    [data-testid="stCameraInputButton"]::after {
        content: "Borrar foto";
        font-size: 1rem;
        font-weight: 600;
    }
    [data-testid="stCameraInputWebcamComponent"] [data-testid="stCameraInputButton"]::after {
        content: "Tomar foto";
    }

    [data-testid="stFileUploaderDropzone"] button {
        border-radius: 8px;
        font-weight: 600;
    }

    .ink-espera {
        text-align: center;
        background: var(--ink-surface);
        border: 1px dashed var(--ink-border);
        border-radius: 14px;
        padding: 2.2rem 1.25rem;
        margin: 0.4rem 0 1rem 0;
    }
    .ink-espera-titulo {
        font-weight: 700;
        font-size: 1rem;
        color: var(--ink-text);
        margin-top: 0.6rem;
    }
    .ink-espera-detalle {
        font-size: 0.85rem;
        color: var(--ink-muted);
        max-width: 34rem;
        margin: 0.3rem auto 0 auto;
    }
    .ink-espera-chips {
        display: flex;
        flex-wrap: wrap;
        justify-content: center;
        gap: 0.4rem;
        margin-top: 0.85rem;
    }
    .ink-espera-chip {
        font-size: 0.75rem;
        font-weight: 600;
        color: var(--ink-wine);
        background: var(--ink-wine-soft);
        border-radius: 999px;
        padding: 0.18rem 0.6rem;
    }

    /* ---------------------------------------------------------------
       Inicio del operario: bienvenida y fichas de productos a atender
       --------------------------------------------------------------- */
    .ink-bienvenida {
        background: linear-gradient(135deg, var(--ink-wine) 0%, var(--ink-wine-dark) 100%);
        color: #FFFFFF;
        border-radius: 14px;
        padding: 1.6rem 1.8rem;
        margin: 0.25rem 0 1.4rem 0;
        box-shadow: 0 8px 22px rgba(128, 0, 32, 0.18);
    }
    .ink-bienvenida-saludo { font-size: 1.7rem; font-weight: 800; line-height: 1.2; }
    .ink-bienvenida-fecha { font-size: 1.02rem; margin-top: 0.35rem; opacity: 0.92; }
    .ink-bienvenida-area {
        display: inline-block;
        margin-top: 0.75rem;
        padding: 0.2rem 0.65rem;
        border-radius: 999px;
        background: rgba(255, 255, 255, 0.16);
        font-size: 0.8rem;
        font-weight: 600;
    }

    .ink-fichas {
        display: grid;
        grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
        gap: 0.9rem;
        margin: 0.4rem 0 1rem 0;
    }
    .ink-ficha {
        background: var(--ink-surface);
        border: 1px solid var(--ink-border-soft);
        border-top: 4px solid var(--ink-border);
        border-radius: 12px;
        padding: 0.9rem 1rem 1rem 1rem;
        box-shadow: 0 1px 2px rgba(17, 17, 19, 0.03);
        min-width: 0;
    }
    .ink-ficha--red { border-top-color: var(--ink-red); }
    .ink-ficha--amber { border-top-color: var(--ink-amber); }
    .ink-ficha--muted { border-top-color: var(--ink-muted-soft); }
    .ink-ficha-top {
        display: flex;
        justify-content: space-between;
        align-items: flex-start;
        gap: 0.5rem;
    }
    .ink-ficha-nombre {
        font-weight: 700;
        color: var(--ink-text);
        font-size: 0.95rem;
        overflow-wrap: anywhere;
    }
    .ink-ficha-pct {
        font-size: 2rem;
        font-weight: 800;
        color: var(--ink-text);
        margin-top: 0.5rem;
        line-height: 1;
    }
    .ink-ficha--red .ink-ficha-pct { color: var(--ink-red); }
    .ink-ficha--amber .ink-ficha-pct { color: var(--ink-amber); }
    .ink-ficha--muted .ink-ficha-pct { color: var(--ink-muted); }
    .ink-ficha-label { font-size: 0.78rem; color: var(--ink-muted); margin-top: 0.2rem; }
    .ink-ficha-barra {
        height: 6px;
        background: var(--ink-border-soft);
        border-radius: 999px;
        margin: 0.65rem 0 0.55rem 0;
        overflow: hidden;
    }
    .ink-ficha-barra span { display: block; height: 100%; border-radius: 999px; background: var(--ink-muted-soft); }
    .ink-ficha--red .ink-ficha-barra span { background: var(--ink-red); }
    .ink-ficha--amber .ink-ficha-barra span { background: var(--ink-amber); }
    .ink-ficha-detalle { font-size: 0.8rem; color: var(--ink-muted); }

    @media (max-width: 900px) {
        .block-container {
            padding: 1rem 1rem 2rem 1rem;
        }

        .ink-login-brand {
            min-height: auto;
            padding: 2rem 1.75rem;
        }

        .ink-login-panel {
            padding: 0.5rem 0 0 0;
        }

        .ink-topbar {
            align-items: flex-start;
            flex-direction: column;
            gap: 0.35rem;
        }
    }
    /* ---------------------------------------------------------------
       Celular y tablet
       Va al final para que gane sobre las reglas de escritorio de igual
       especificidad (por ejemplo .ink-metrics--4).
       --------------------------------------------------------------- */
    @media (max-width: 1100px) {
        .ink-metrics--4 {
            grid-template-columns: repeat(2, minmax(0, 1fr));
        }
    }

    @media (max-width: 768px) {
        /* Con letra menor a 16px, Safari en iPhone hace zoom al escribir. */
        [data-baseweb="input"] input,
        [data-baseweb="textarea"] textarea,
        [data-baseweb="select"] input,
        [data-baseweb="select"] > div {
            font-size: 16px !important;
        }

        /* Fondo sólido para que el botón del menú no flote sobre el texto
           (solo con sesión iniciada: en el login no hay botón que proteger). */
        .stApp:has([data-testid="stExpandSidebarButton"]) [data-testid="stHeader"] {
            background: var(--ink-canvas) !important;
        }

        [data-testid="stSidebar"] .stButton > button {
            min-height: 2.8rem;
            font-size: 0.95rem;
        }

        [data-testid="stSidebar"] .stButton > button p {
            font-size: 0.95rem;
        }
    }

    @media (max-width: 640px) {
        .block-container {
            padding: 1rem 0.85rem 2.5rem 0.85rem;
        }

        .stApp:has([data-testid="stExpandSidebarButton"]) .block-container {
            padding-top: 4.25rem;
        }

        h1,
        .ink-page-head .ink-page-title,
        .ink-hero .ink-hero-title {
            font-size: 1.45rem;
        }

        h2 { font-size: 1.12rem; }

        .ink-page-head { margin-bottom: 1rem; }
        .ink-page-subtitle,
        .ink-hero-subtitle { font-size: 0.86rem; }

        .ink-hero {
            min-height: 0;
            flex-direction: column;
            align-items: flex-start;
            padding: 1.2rem;
        }

        .ink-topbar {
            padding-bottom: 0.7rem;
            margin-bottom: 1rem;
        }

        .ink-topbar-right {
            flex-wrap: wrap;
            gap: 0.4rem;
        }

        /* Indicadores en una sola columna, más compactos. */
        .ink-metrics,
        .ink-metrics--2,
        .ink-metrics--3,
        .ink-metrics--4 {
            grid-template-columns: minmax(0, 1fr);
            gap: 0.6rem;
        }

        .ink-metric { padding: 0.75rem 0.9rem 0.8rem 0.9rem; }
        .ink-metric-value { font-size: 1.45rem; overflow-wrap: anywhere; }
        .ink-panel { padding: 0.95rem 1rem; }
        .ink-panel-value { font-size: 1.5rem; overflow-wrap: anywhere; }

        .ink-table { font-size: 0.78rem; }
        .ink-table th,
        .ink-table td { padding: 0.6rem 0.7rem; }

        [data-testid="stForm"] { padding: 1rem 0.9rem; }

        [class*="st-key-ink-filtros-"] { padding: 0.75rem 0.8rem 0.3rem 0.8rem; }

        /* En la barra de acciones, las columnas de relleno quedan vacías al
           apilarse: se ocultan para no dejar huecos. */
        [class*="st-key-ink-acciones-"] [data-testid="stColumn"]:not(:has(button)) {
            display: none;
        }

        /* La cabecera de la tabla de solicitudes no sirve con las filas
           apiladas: cada fila se lee como una ficha. */
        .st-key-ink-pend-cabecera { display: none; }

        .ink-bienvenida { padding: 1.2rem 1.25rem; }
        .ink-bienvenida-saludo { font-size: 1.35rem; }
        .ink-bienvenida-fecha { font-size: 0.92rem; }

        .ink-fichas { grid-template-columns: minmax(0, 1fr); }
        .ink-ficha-pct { font-size: 1.7rem; }

        /* Login: la portada se reduce para que el formulario quede a la vista. */
        .ink-login-wrap { padding-top: 0; }
        .ink-login-brand {
            min-height: 0;
            padding: 1.4rem 1.3rem;
        }
        .ink-login-logo { max-width: 170px; }
        .ink-login-tagline { font-size: 0.92rem; max-width: none; }
        .ink-login-brand-rule,
        .ink-login-brand-copy,
        .ink-login-brand-foot { display: none; }
        .ink-login-title { font-size: 1.6rem; }
        .ink-login-subtitle { margin-bottom: 1rem; }
    }
</style>
"""


def inject_theme() -> None:
    """Inyecta el CSS global. Debe llamarse después de set_page_config."""
    st.markdown(CSS.replace("__FONDO__", FONDO), unsafe_allow_html=True)
