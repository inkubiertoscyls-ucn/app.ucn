"""Gráficos de barras con la identidad visual de INKubiertos.

Todos los gráficos de la app pasan por aquí para compartir paleta, tipografía,
título y formato de montos en pesos chilenos.
"""
from __future__ import annotations

from typing import Optional, Sequence, Tuple

import pandas as pd
import streamlit as st

from ui.format import fmt_clp
from ui.theme import AMBER, BORDER_SOFT, MUTED, MUTED_SOFT, RED, TEXT, WINE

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


# Colores por estado de stock, en el mismo orden en que se muestran.
COLORES_ESTADO = {
    "Sin stock": MUTED_SOFT,
    "Crítico": RED,
    "Bajo": AMBER,
}


def grafico_alertas(datos: pd.DataFrame, *, titulo: Optional[str] = None) -> None:
    """Un solo gráfico con todos los productos en alerta.

    Cada barra es el stock del producto como porcentaje de su mínimo, así
    productos con unidades distintas comparten escala. Las líneas marcan el
    umbral crítico (70%) y el mínimo (100%). Columnas esperadas: `etiqueta`,
    `estado`, `pct_minimo`, `stock_txt`, `minimo_txt`, `area`.
    """
    import altair as alt

    datos = datos.copy()
    datos["_pct_barra"] = datos["pct_minimo"].clip(upper=100)
    datos["_pct_txt"] = datos["pct_minimo"].map(
        lambda v: f"{v:.0f}%".replace(".", ",")
    )
    estados = [e for e in COLORES_ESTADO if e in set(datos["estado"])]
    cantidad = datos["etiqueta"].nunique()

    eje_y = alt.Y(
        "etiqueta:N", sort=None, title=None,
        axis=alt.Axis(labelLimit=260, ticks=False, domain=False),
    )
    barras = alt.Chart(datos).mark_bar(cornerRadiusEnd=3, height={"band": 0.7}).encode(
        x=alt.X(
            "_pct_barra:Q",
            title="Stock actual como % del mínimo",
            scale=alt.Scale(domain=[0, 100], nice=False),
            axis=alt.Axis(
                values=[0, 25, 50, 70, 100],
                labelExpr="datum.value + '%'",
                grid=True, gridColor=BORDER_SOFT,
            ),
        ),
        y=eje_y,
        color=alt.Color(
            "estado:N",
            title="Estado",
            scale=alt.Scale(
                domain=estados, range=[COLORES_ESTADO[e] for e in estados]
            ),
            legend=alt.Legend(orient="top", direction="horizontal", title=None),
        ),
        tooltip=[
            alt.Tooltip("producto:N", title="Producto"),
            alt.Tooltip("area:N", title="Área"),
            alt.Tooltip("estado:N", title="Estado"),
            alt.Tooltip("stock_txt:N", title="Stock actual"),
            alt.Tooltip("minimo_txt:N", title="Mínimo"),
            alt.Tooltip("_pct_txt:N", title="% del mínimo"),
        ],
    )
    # Marca visible para productos sin stock (barra de largo cero).
    puntos = alt.Chart(datos).transform_filter(
        alt.datum._pct_barra <= 0
    ).mark_tick(thickness=3, size=14, color=MUTED).encode(
        x=alt.X("_pct_barra:Q"), y=eje_y
    )
    umbrales = alt.Chart(
        pd.DataFrame({"x": [70, 100], "texto": ["Crítico < 70%", "Mínimo"]})
    ).mark_rule(strokeDash=[4, 3], color=MUTED).encode(x="x:Q")

    propiedades = {"height": max(140, 26 * cantidad + 40)}
    if titulo:
        propiedades["title"] = alt.TitleParams(
            text=titulo, anchor="start", fontSize=16, fontWeight=700,
            color=TEXT, offset=12,
        )

    grafico = (
        alt.layer(barras, puntos, umbrales)
        .properties(**propiedades)
        .configure_axis(labelColor=MUTED, titleColor=MUTED, labelFont="Inter", titleFont="Inter")
        .configure_legend(labelColor=TEXT, labelFont="Inter")
        .configure_title(font="Inter")
        .configure_view(strokeWidth=0)
    )
    st.altair_chart(grafico, width="stretch")
