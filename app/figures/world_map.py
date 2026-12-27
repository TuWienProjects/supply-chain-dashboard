"""
world_map.py - Q1: which countries bring the revenue, and at what margin?

Left: choropleth map - shows WHERE the revenue is.
Right: bars for the six largest countries - shows HOW MUCH. Colour is weak for comparing
values, so the exact comparison uses bar length on a common zero baseline.

Two metrics, chosen with the toggle above the chart:
- Net revenue: sequential ColorBrewer Blues in five classes. Revenue per country is very
  skewed (USA 4.2 M USD, median country 26 k USD), so a linear scale would make almost
  every country the same pale blue. The class limits follow the largest country, so the
  map stays readable after filtering.
- Margin: diverging ColorBrewer PuOr in five classes around the overall margin of the
  current selection. Countries with fewer than 100 order lines are grey because their
  margin is mostly noise. White always means "no orders".

Clicking a country or its bar selects it and filters the other views.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from ..theme import (AMOUNT, AMOUNT_LIGHT, BLUES, INK, MIN_LINES, NEUTRAL, NEUTRAL_LIGHT, NO_DATA, PUOR5,
                     SELECTED, SMALL_SAMPLE, bar_gap, base_layout, empty_figure, fmt_pct, fmt_value, margin_classes, stepped_scale)

BORDER = "#AEB8C4"
TOP_COUNTRIES = 6
CUSTOM = ["country_en", "revenue", "margin_text", "lines", "country_iso3"]

# Revenue classes: each boundary is a fixed fraction of the largest country, rounded
# to a "nice" number. For the full data this gives 10 k / 100 k / 500 k / 2 M.
# Making the classes relative keeps the map readable after filtering (e.g. one month).
_CLASS_FRACTIONS = [1 / 400, 1 / 40, 1 / 8, 1 / 2]


def _nice(x: float) -> float:
    """Closest number of the form 1, 2, 2.5 or 5 x 10^k (on a log scale)."""
    x = max(float(x), 1e-9)
    exp = np.floor(np.log10(x))
    candidates = [m * 10**e for e in (exp - 1, exp, exp + 1) for m in (1, 2, 2.5, 5)]
    return float(min(candidates, key=lambda c: abs(np.log(c / x))))


def _fmt_usd(x: float) -> str:
    if x >= 1e6:
        return f"{x / 1e6:g} M"
    if x >= 1e3:
        return f"{x / 1e3:g} k"
    return f"{x:g}"


def revenue_classes(max_revenue: float) -> tuple[list[float], list[str]]:
    edges = sorted({_nice(max_revenue * f) for f in _CLASS_FRACTIONS})
    bins = [0.0, *edges, np.inf]
    labels = [f"< {_fmt_usd(edges[0])}"]
    labels += [f"{_fmt_usd(a)}–{_fmt_usd(b)}" for a, b in zip(edges[:-1], edges[1:])]
    labels += [f"> {_fmt_usd(edges[-1])}"]
    return bins, labels


def country_table(df: pd.DataFrame) -> pd.DataFrame:
    geo = (
        df.groupby(["country_iso3", "country_en"], observed=True)
        .agg(revenue=("net_revenue", "sum"), profit=("profit", "sum"), lines=("order_id", "size"))
        .reset_index()
    )
    geo["margin"] = np.where(geo["revenue"] > 0, geo["profit"] / geo["revenue"], np.nan)
    geo["margin_text"] = [fmt_pct(m) for m in geo["margin"]]
    return geo


def _legend(title: str, labels: list[str]) -> dict:
    """Horizontal class legend under the map."""
    return dict(title=dict(text=title, side="top", font=dict(size=11)), orientation="h",
                tickvals=list(range(len(labels))), ticktext=labels, tickfont=dict(size=10.5),
                thickness=9, len=0.55, x=0.35, xanchor="center", y=0, yanchor="bottom", ypad=0)


def _add_country_bars(fig: go.Figure, geo: pd.DataFrame, metric: str, selected: str | None) -> None:
    """The countries with the most revenue as horizontal bars, right of the map."""
    top = geo.nlargest(TOP_COUNTRIES, "revenue")
    if selected and selected not in set(top["country_iso3"]):     # a selected country is always listed
        top = pd.concat([top.iloc[:-1], geo[geo["country_iso3"] == selected]])
    is_sel = (top["country_iso3"] == selected).to_numpy()
    fade = is_sel.any()

    if metric == "margin":
        value, full, light = top["margin"] * 100, NEUTRAL, NEUTRAL_LIGHT
        text = [f"{v:.1f}" + ("" if n >= MIN_LINES else "*") for v, n in zip(value, top["lines"])]
        title = "Largest countries (%)"
    else:
        scale, unit = (1e6, "M USD") if top["revenue"].max() >= 1e6 else (1e3, "k USD")
        value, full, light = top["revenue"] / scale, AMOUNT, AMOUNT_LIGHT
        text = [fmt_value(v) for v in value]
        title = f"Largest countries ({unit})"
    names = [c if len(c) <= 17 else c[:16] + "…" for c in top["country_en"].astype(str)]
    fig.add_trace(go.Bar(
        x=value, y=names, orientation="h", marker_color=[full if (s or not fade) else light for s in is_sel],
        marker_line_width=0, text=text, textposition="outside", cliponaxis=False, constraintext="none",
        textfont=dict(size=12, color=INK), customdata=top[CUSTOM].to_numpy(), hovertemplate=HOVER,
    ))
    low, high = min(0.0, float(value.min())), max(0.0, float(value.max()))
    fig.update_layout(
        xaxis=dict(domain=[0.83, 0.955], range=[low * 1.2, high * 1.02 or 1], visible=False, fixedrange=True),
        yaxis=dict(domain=[0.1, 0.86], autorange="reversed", fixedrange=True, showgrid=False, ticksuffix=" ",
                   tickmode="linear", dtick=1, tickfont=dict(size=12, color=INK)),
        bargap=bar_gap(len(top)),
    )
    fig.add_annotation(text=title, x=0.71, y=0.96, xref="paper", yref="paper", xanchor="left", yanchor="top",
                       align="left", showarrow=False, font=dict(size=11, color=INK))


HOVER = (
    "<b>%{customdata[0]}</b><br>"
    "Net revenue: $%{customdata[1]:,.0f}<br>"
    "Margin: %{customdata[2]}<br>"
    "Order lines: %{customdata[3]:,}<extra></extra>"
)


def create_world_map(df: pd.DataFrame, metric: str = "revenue", selected_iso3: str | None = None) -> go.Figure:
    if df.empty:
        return empty_figure("No orders match the current filters")

    geo = country_table(df)
    border = dict(color=BORDER, width=0.5)
    fig = go.Figure()

    if metric == "margin":
        overall = geo["profit"].sum() / geo["revenue"].sum()
        reliable = geo[geo["lines"] >= MIN_LINES]
        small = geo[geo["lines"] < MIN_LINES]
        edges, labels = margin_classes(overall)
        if len(reliable):
            fig.add_trace(go.Choropleth(
                locations=reliable["country_iso3"], z=np.digitize(reliable["margin"].to_numpy(), edges),
                zmin=-0.5, zmax=4.5, colorscale=stepped_scale(PUOR5), marker_line=border,
                customdata=reliable[CUSTOM].to_numpy(), hovertemplate=HOVER,
                colorbar=_legend(f"Margin (%) · dark grey: under {MIN_LINES} order lines", labels),
            ))
        if len(small):
            fig.add_trace(go.Choropleth(
                locations=small["country_iso3"], z=np.zeros(len(small)),
                colorscale=[[0, SMALL_SAMPLE], [1, SMALL_SAMPLE]], showscale=False, marker_line=border,
                customdata=small[CUSTOM].to_numpy(),
                hovertemplate=HOVER.replace("<extra>", f"<br><i>Fewer than {MIN_LINES} lines: margin not reliable</i><extra>"),
            ))
    else:
        bins, labels = revenue_classes(float(geo["revenue"].max()))
        cls = pd.cut(geo["revenue"], bins, labels=False, right=False).astype(int)
        fig.add_trace(go.Choropleth(
            locations=geo["country_iso3"], z=cls, zmin=-0.5, zmax=len(labels) - 0.5,
            colorscale=stepped_scale(BLUES[-len(labels):]), marker_line=border,
            customdata=geo[CUSTOM].to_numpy(), hovertemplate=HOVER,
            colorbar=_legend("Net revenue (USD)", labels),
        ))

    if selected_iso3 and selected_iso3 in set(geo["country_iso3"]):
        fig.add_trace(go.Choropleth(
            locations=[selected_iso3], z=[0], colorscale=[[0, "rgba(0,0,0,0)"], [1, "rgba(0,0,0,0)"]],
            showscale=False, marker_line=dict(color=SELECTED, width=2.2), hoverinfo="skip",
        ))

    fig.update_layout(**base_layout(
        margin=dict(l=6, r=6, t=6, b=6),
        geo=dict(
            domain=dict(x=[0, 0.7], y=[0.19, 1]),
            projection_type="natural earth", showframe=False, bgcolor="rgba(0,0,0,0)",
            showcoastlines=False, showland=True, landcolor=NO_DATA,
            showcountries=True, countrycolor=BORDER, countrywidth=0.5,
            lataxis=dict(range=[-56, 78]), lonaxis=dict(range=[-150, 170]),
        ),
        clickmode="event", dragmode="pan",
    ))
    _add_country_bars(fig, geo, metric, selected_iso3)
    return fig
