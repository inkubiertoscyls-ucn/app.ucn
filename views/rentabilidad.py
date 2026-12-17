"""Análisis de ingresos del reporte FUDO sin conciliación por producto."""
from __future__ import annotations
from datetime import timedelta
from typing import Any
import pandas as pd
import streamlit as st
from core.tiempo import hoy_chile
from data.catalogos import listar_eventos
from data.errors import ErrorDatos
from data.permisos import ADMINISTRADOR
from ui.feedback import mostrar_error, mostrar_vacio
from ui.format import fmt_cantidad, fmt_clp, fmt_pct
from ui.graficos import DIAS_CORTOS, grafico_ingresos_jornada
from ui.layout import metric_grid, page_header, section_title

# Nombres cortos para mostrar; las claves internas no cambian.
ETIQUETAS_TABLA = {
    "Ingresos ($ CLP)": "Ingresos",
    "Consumos ($ CLP)": "Consumos",
    "Mermas ($ CLP)": "Mermas",
    "Costo artista ($ CLP)": "Artista",
    "Costo total ($ CLP)": "Costo total",
    "Ventas menos costos registrados ($ CLP)": "Ventas − costos",
    "Consumos sobre ingresos": "Consumos / ingresos",
    "Diferencia frente al promedio sin evento ($ CLP)": "Ingresos vs. promedio sin evento",
}


def _costo_artistas(eventos):
    """Suma el costo acordado con los artistas de una misma jornada."""
    from decimal import Decimal

    return sum(
        (Decimal(str(evento.get("costo_artista") or 0)) for evento in eventos),
        Decimal(0),
    )


def _clp(valor: Any) -> str:
    return fmt_clp(valor) if valor is not None else "—"

def _ventas_horarias(desde, hasta):
    """Lee ingresos horarios sin mezclarlos con ventas por producto."""
    from db.supabase_client import get_supabase_client

    client = get_supabase_client()
    filas = []
    inicio = 0
    while True:
        consulta = client.table("hecho_reporte_ventas_fudo").select(
            "fecha_venta,hora,total_venta,cantidad_operaciones"
        )
        if desde is not None:
            consulta = consulta.gte("fecha_venta", desde.isoformat())
        if hasta is not None:
            consulta = consulta.lte("fecha_venta", hasta.isoformat())
        lote = (consulta.order("fecha_venta").order("hora")
                .range(inicio, inicio + 499).execute().data or [])
        filas.extend(lote)
        if len(lote) < 500:
            break
        inicio += 500
    return filas


def _jornadas_horarias(filas, desde=None, hasta=None):
    """Agrupa horas FUDO por jornada comercial, sin alterar la fecha original."""
    from datetime import date
    from decimal import Decimal

    jornadas = {}
    for fila in filas:
        fecha = date.fromisoformat(str(fila["fecha_venta"])[:10])
        if int(fila["hora"]) < 6:
            fecha -= timedelta(days=1)
        if (desde is not None and fecha < desde) or (hasta is not None and fecha > hasta):
            continue
        jornadas[fecha] = jornadas.get(fecha, Decimal(0)) + Decimal(str(fila["total_venta"]))
    return jornadas




def _costos_por_jornada(desde=None, hasta=None):
    """Obtiene consumos y mermas con jornada comercial verificable."""
    from datetime import date
    from decimal import Decimal
    from db.supabase_client import get_supabase_client

    client = get_supabase_client()
    resumen = {}
    inicio = 0
    while True:
        consulta = client.table("vista_costos_jornada_simple").select(
            "jornada_comercial,clasificacion_costo,costo_jornada_clp"
        ).not_.is_("jornada_comercial", "null")
        if desde is not None:
            consulta = consulta.gte("jornada_comercial", desde.isoformat())
        if hasta is not None:
            consulta = consulta.lte("jornada_comercial", hasta.isoformat())
        lote = consulta.range(inicio, inicio + 499).execute().data or []
        for fila in lote:
            fecha = date.fromisoformat(str(fila["jornada_comercial"])[:10])
            tipo = str(fila.get("clasificacion_costo") or "")
            if tipo not in ("Consumo", "Merma"):
                continue
            registro = resumen.setdefault(fecha, {"Consumo": Decimal(0), "Merma": Decimal(0)})
            registro[tipo] += Decimal(str(fila.get("costo_jornada_clp") or 0))
        if len(lote) < 500:
            break
        inicio += 500
    return resumen


PERIODOS = {
    "7 días": 7,
    "30 días": 30,
    "90 días": 90,
    "Este mes": None,
    "Personalizado": None,
    "Todo": None,
}


def _filtros_periodo(hoy):
    """Barra de filtros del período, arriba del gráfico.

    Devuelve (desde, hasta, todo). Si el rango personalizado es inválido
    devuelve (None, None, False) tras mostrar el aviso.
    """
    defecto = "Todo" if st.session_state.get("rent_todo") else "90 días"
    with st.container(key="ink-acciones-rent"):
        c_periodo, c_desde, c_hasta = st.columns([2.6, 1, 1], vertical_alignment="bottom")
        with c_periodo:
            periodo = st.segmented_control(
                "Período del gráfico",
                list(PERIODOS),
                default=defecto,
                key="rent_periodo",
            ) or defecto
        personalizado = periodo == "Personalizado"
        if periodo == "Todo":
            desde, hasta = None, None
        elif periodo == "Este mes":
            desde, hasta = hoy.replace(day=1), hoy
        elif personalizado:
            desde = hasta = None
        else:
            desde, hasta = hoy - timedelta(days=PERIODOS[periodo] - 1), hoy
        # Fuera de "Personalizado" las fechas solo informan el rango elegido;
        # la clave cambia con el período para que muestren el valor nuevo.
        sufijo = "" if personalizado else f"_{periodo}"
        with c_desde:
            elegido_desde = st.date_input(
                "Desde",
                value=desde if not personalizado else hoy - timedelta(days=89),
                format="DD/MM/YYYY",
                key=f"rent_desde{sufijo}",
                disabled=not personalizado,
            )
        with c_hasta:
            elegido_hasta = st.date_input(
                "Hasta",
                value=hasta if not personalizado else hoy,
                format="DD/MM/YYYY",
                key=f"rent_hasta{sufijo}",
                disabled=not personalizado,
            )
    if personalizado:
        desde, hasta = elegido_desde, elegido_hasta
        if desde > hasta:
            st.warning("La fecha inicial debe ser anterior o igual a la final.")
            return None, None, False
    return desde, hasta, periodo == "Todo"


def _texto_periodo(desde, hasta, todo, jornadas) -> str:
    if todo:
        if not jornadas:
            return "todo el historial"
        desde, hasta = min(jornadas), max(jornadas)
    def _txt(fecha) -> str:
        return f"{DIAS_CORTOS[fecha.weekday()]} {fecha.strftime('%d/%m/%Y')}"

    return f"{_txt(desde)} – {_txt(hasta)}"


def render_rentabilidad() -> None:
    """Análisis de ingresos FUDO sin ventas por producto ni conciliación."""
    from datetime import date
    from decimal import Decimal

    user = st.session_state.get("user") or {}
    if user.get("rol") != ADMINISTRADOR:
        st.error("No tienes permisos para acceder a esta sección.")
        st.stop()

    page_header(
        "Rentabilidad",
        "Ingresos FUDO y costos de insumos por jornada comercial.",
        scope="Administración",
    )
    hoy = hoy_chile()
    titulo_grafico = st.empty()
    desde, hasta, todo = _filtros_periodo(hoy)
    if desde is None and not todo:
        return
    try:
        # Incluir el día posterior para capturar las horas 00:00–05:59 de la última jornada.
        filas = _ventas_horarias(None if todo else desde, None if todo else hasta + timedelta(days=1))
        jornadas = _jornadas_horarias(filas, None if todo else desde, None if todo else hasta)
    except Exception:
        st.error("No se pudieron consultar los ingresos FUDO.")
        return

    try:
        costos = _costos_por_jornada(None if todo else desde, None if todo else hasta)
    except Exception:
        costos = None
        st.warning("No se pudieron consultar los costos operativos por jornada.")

    # El título se dibuja arriba de los filtros, pero su nota depende del período.
    with titulo_grafico.container():
        section_title(
            "Ingresos por jornada",
            _texto_periodo(desde, hasta, todo, jornadas) if jornadas else None,
        )
    if not jornadas:
        mostrar_vacio("No hay ventas FUDO importadas para el período seleccionado.")
    else:
        grafico_ingresos_jornada(jornadas)
    total = sum(jornadas.values(), Decimal(0))
    metric_grid([
        {"label": "Ingresos del período", "value": _clp(total), "tone": "wine"},
        {"label": "Jornadas con ventas registradas", "value": fmt_cantidad(len(jornadas)), "tone": "default"},
        {"label": "Promedio por jornada registrada", "value": _clp(total / len(jornadas)) if jornadas else "—", "tone": "muted"},
    ])
    try:
        # Un evento inactivo (cancelado o de prueba) no suma su costo ni saca
        # su jornada del promedio sin evento.
        eventos = listar_eventos()
    except ErrorDatos as exc:
        mostrar_error(exc, prefijo="No se pudieron consultar los eventos.")
        eventos = []
    section_title("Ingresos en jornadas con artistas", "Ventas, insumos y costo del artista en la jornada de cada evento activo")
    fechas_evento = set()
    grupos = {}
    for evento in eventos:
        valor = evento.get("fecha_evento")
        if not valor:
            continue
        try:
            fecha = date.fromisoformat(str(valor)[:10])
        except ValueError:
            continue
        fechas_evento.add(fecha)
        if (todo or desde <= fecha <= hasta):
            grupos.setdefault(fecha, []).append(evento)
    normales = [monto for fecha, monto in jornadas.items() if fecha not in fechas_evento]
    promedio = sum(normales, Decimal(0)) / len(normales) if normales else None
    filas_evento = []
    for fecha, grupo in sorted(grupos.items(), reverse=True):
        ingreso = jornadas.get(fecha)
        desglose = costos.get(fecha) if costos is not None else None
        consumo = desglose["Consumo"] if desglose is not None else None
        merma = desglose["Merma"] if desglose is not None else None
        costo_artista = _costo_artistas(grupo)
        costo_total = consumo + merma + costo_artista if desglose is not None else None
        filas_evento.append({
            "Jornada": fecha.strftime("%d/%m/%Y"),
            "Artistas": " / ".join(str(e.get("nombre_artista") or "Sin nombre") for e in grupo),
            "Ingresos ($ CLP)": _clp(ingreso) if ingreso is not None else "Sin datos",
            "Consumos ($ CLP)": _clp(consumo) if consumo is not None else "Sin datos",
            "Mermas ($ CLP)": _clp(merma) if merma is not None else "Sin datos",
            "Costo artista ($ CLP)": _clp(costo_artista),
            "Costo total ($ CLP)": _clp(costo_total) if costo_total is not None else "Sin datos",
            "Ventas menos costos registrados ($ CLP)": _clp(ingreso - costo_total) if ingreso is not None and costo_total is not None else "Sin datos",
            "Consumos sobre ingresos": fmt_pct(consumo / ingreso * 100, 1) if ingreso and consumo is not None else "Sin datos",
            "Diferencia frente al promedio sin evento ($ CLP)": _clp(ingreso - promedio) if ingreso is not None and promedio is not None else "Sin datos",
        })
    if filas_evento:
        st.dataframe(
            pd.DataFrame(filas_evento),
            width="stretch",
            hide_index=True,
            column_config={
                columna: st.column_config.TextColumn(etiqueta)
                for columna, etiqueta in ETIQUETAS_TABLA.items()
            },
        )
    else:
        mostrar_vacio("No hay eventos registrados en el período.")

    with st.expander("¿Cómo se calculan estos valores?", icon=":material/info:"):
        st.markdown(
            "\n".join(
                [
                    "- **Ingresos:** reporte horario de FUDO. Las ventas entre "
                    "00:00 y 05:59 cuentan para la jornada anterior.",
                    "- **Consumos y mermas:** salidas y mermas de inventario con "
                    "fecha y hora real; se cuentan una sola vez.",
                    "- **Artista:** costo acordado de los eventos activos de esa "
                    "jornada. Los eventos inactivos no se consideran.",
                    "- **Costo total:** consumos + mermas + artista.",
                    "- **Consumos / ingresos:** si es muy bajo para lo vendido, "
                    "revisa los costos unitarios de los productos o si faltan "
                    "salidas por registrar.",
                    "- **Sin datos** significa que no hay registros ese día (no "
                    "es $0). Las jornadas sin reporte importado no aparecen en "
                    "el gráfico.",
                    "- **Ventas − costos** no incluye otros gastos (sueldos, "
                    "arriendo, servicios): no es utilidad neta.",
                    "- **Ingresos vs. promedio sin evento** compara solo "
                    "ingresos, sin descontar costos.",
                ]
            )
        )
