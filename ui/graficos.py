"""Gráficos de barras con la identidad visual de INKubiertos.

Todos los gráficos de la app pasan por aquí para compartir paleta, tipografía,
título y formato de montos en pesos chilenos.
"""
from __future__ import annotations

from typing import Optional, Sequence, Tuple

import pandas as pd
import streamlit as st

from ui.format import fmt_clp
from ui.theme import BORDER_SOFT, MUTED, RED, TEXT, WINE

# Etiqueta compacta del eje de montos: $1,2M · $350K · $900 (coma decimal chilena).
EJE_CLP = (
    "abs(datum.value) >= 1000000"
    " ? '$' + replace(format(datum.value / 1000000, '.1~f'), '.', ',') + 'M'"
    " : abs(datum.value) >= 1000"
    " ? '$' + format(datum.value / 1000, '.0f') + 'K'"
    " : '$' + format(datum.value, '.0f')"
)


def grafico_barras(
    datos: pd.DataFrame,
    etiqueta: str,
    valor: str,
    *,
    titulo: Optional[str] = None,
    subtitulo: Optional[str] = None,
    eje_valor: Optional[str] = None,
    horizontal: bool = False,
    tooltip_extra: Sequence[Tuple[str, str]] = (),
    color: str = WINE,
    altura: Optional[int] = None,
) -> None:
    """Barras de montos en CLP.

    `tooltip_extra` son pares (columna, título) que se agregan al tooltip.
    El orden de las barras es el del DataFrame.
    """
    import altair as alt

    datos = datos.copy()
    datos["_monto"] = datos[valor].map(lambda v: fmt_clp(v))
    cantidad = len(datos)

    eje_monto = alt.Axis(labelExpr=EJE_CLP, grid=True, gridColor=BORDER_SOFT, tickCount=5)
    if horizontal:
        categoria = alt.Y(
            etiqueta, type="nominal", sort=None, title=None,
            axis=alt.Axis(labelLimit=220, ticks=False, domain=False),
        )
        medida = alt.X(
            valor, type="quantitative", scale=alt.Scale(zero=True),
            title=eje_valor, axis=eje_monto,
        )
    else:
        rotar = cantidad > 12
        categoria = alt.X(
            etiqueta, type="nominal", sort=None, title=None,
            axis=alt.Axis(
                labelAngle=-45 if rotar else 0,
                labelAlign="right" if rotar else "center",
                labelLimit=160, ticks=False, labelOverlap=False,
            ),
        )
        medida = alt.Y(
            valor, type="quantitative", scale=alt.Scale(zero=True),
            title=eje_valor, axis=eje_monto,
        )

    tooltip = [
        alt.Tooltip(etiqueta, type="nominal", title=etiqueta),
        alt.Tooltip("_monto", type="nominal", title=eje_valor or valor),
    ] + [alt.Tooltip(col, type="nominal", title=nombre) for col, nombre in tooltip_extra]

    if altura is None:
        altura = max(160, 34 * cantidad + 40) if horizontal else 320

    propiedades = {"height": altura}
    if titulo:
        propiedades["title"] = alt.TitleParams(
            text=titulo,
            subtitle=subtitulo or "",
            anchor="start",
            fontSize=16,
            fontWeight=700,
            color=TEXT,
            subtitleColor=MUTED,
            subtitleFontSize=12,
            offset=12,
        )

    grafico = (
        alt.Chart(datos)
        .mark_bar(color=color, cornerRadiusEnd=3)
        .encode(
            x=medida if horizontal else categoria,
            y=categoria if horizontal else medida,
            tooltip=tooltip,
        )
        .properties(**propiedades)
        .configure_axis(labelColor=MUTED, titleColor=MUTED, labelFont="Inter", titleFont="Inter")
        .configure_title(font="Inter", subtitleFont="Inter")
        .configure_view(strokeWidth=0)
    )
    st.altair_chart(grafico, width="stretch")



DIAS_CORTOS = ("lun", "mar", "mié", "jue", "vie", "sáb", "dom")


def etiqueta_dia(fecha) -> str:
    """Etiqueta corta de una fecha con su mes: 'lun 27/10'."""
    return f"{DIAS_CORTOS[fecha.weekday()]} {fecha.strftime('%d/%m')}"


def grafico_ingresos_jornada(
    montos: dict,
    *,
    color: str = RED,
    altura: int = 320,
) -> None:
    """Barras de ingresos por jornada con eje de fechas 'lun 27/10'.

    `montos` es {date: monto}. Cada jornada es una barra propia aunque dos
    fechas compartan etiqueta (p. ej. el mismo día de años distintos).
    """
    import altair as alt

    datos = pd.DataFrame(
        [
            {
                "clave": fecha.isoformat(),
                "etiqueta": etiqueta_dia(fecha),
                "fecha_txt": f"{DIAS_CORTOS[fecha.weekday()]} {fecha.strftime('%d/%m/%Y')}",
                "monto": float(monto),
                "_monto": fmt_clp(monto),
            }
            for fecha, monto in sorted(montos.items())
        ]
    )
    etiquetas = dict(zip(datos["clave"], datos["etiqueta"]))
    cantidad = len(datos)
    rotar = cantidad > 10

    # labelExpr no puede leer el DataFrame: se traduce clave → etiqueta con
    # un diccionario literal de Vega.
    mapa = "{" + ",".join(f"'{k}':'{v}'" for k, v in etiquetas.items()) + "}"

    grafico = (
        alt.Chart(datos)
        .mark_bar(color=color, cornerRadiusTopLeft=3, cornerRadiusTopRight=3)
        .encode(
            x=alt.X(
                "clave:O",
                sort="ascending",
                title=None,
                axis=alt.Axis(
                    labelExpr=f"{mapa}[datum.value]",
                    labelAngle=-45 if rotar else 0,
                    labelAlign="right" if rotar else "center",
                    labelOverlap="parity" if cantidad > 31 else False,
                    ticks=False,
                ),
            ),
            y=alt.Y(
                "monto:Q",
                title=None,
                scale=alt.Scale(zero=True),
                axis=alt.Axis(
                    labelExpr=EJE_CLP, grid=True, gridColor=BORDER_SOFT, tickCount=5
                ),
            ),
            tooltip=[
                alt.Tooltip("fecha_txt:N", title="Jornada"),
                alt.Tooltip("_monto:N", title="Ingresos"),
            ],
        )
        .properties(height=altura)
        .configure_axis(labelColor=MUTED, titleColor=MUTED, labelFont="Inter", titleFont="Inter")
        .configure_view(strokeWidth=0)
    )
    st.altair_chart(grafico, width="stretch")
