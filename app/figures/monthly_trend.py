"""
monthly_trend.py - Q2: how did revenue develop, and what changed?

"Total" (default): ONE line for the net revenue per month. Time is on the horizontal axis and
a line is the right chart for a trend. The light area is honest because the axis
starts at zero. The October 2017 break is annotated: orders shrink from about three items to one.

"By market": one small bar chart per market with the same time axis and the same revenue scale
("small multiples"). They show that the markets were served one after another. A stack in five
colours is hard to read: only its lowest segment has a common baseline and the
reader has to keep looking up the legend.

The number of items per order is in the tooltip of the line. We do not add it on a second y-axis,
because dual axes make unrelated scales look comparable.

Interaction: click a month, or drag horizontally to select a range of months. The
selection filters all other views.
"""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from ..theme import AMOUNT, GRID, INK, MARKETS, base_layout, empty_figure, panel_title

BREAK_MONTH = "2017-10"


def _month_start(m: str) -> pd.Timestamp:
    return pd.Timestamp(f"{m}-01")


def _hover(name: str, unit: str, extra: str = "") -> str:
    return (f"<b>%{{customdata[0]}}</b> · {name}<br>Net revenue: $%{{y:,.2f}} {unit}"
            f"<br>Order lines: %{{customdata[1]:,}}{extra}<extra></extra>")


def create_monthly_trend(df: pd.DataFrame, selected_months: list[str] | None = None,
                         full_range: tuple[str, str] | None = None, view: str = "total") -> go.Figure:
    """`full_range` = first and last month of the whole data, so the time axis stays the
    same when a selection leaves only a few months (keeps the time context)."""
    if df.empty:
        return empty_figure("No orders match the current filters")
    fig, unit = _by_market(df) if view == "market" else _total(df)

    if selected_months:
        start, end = selected_months
        fig.add_shape(type="rect", xref="x", yref="paper", y0=0, y1=1, layer="below",
                      x0=_month_start(start) - pd.Timedelta(days=15), x1=_month_start(end) + pd.Timedelta(days=15),
                      fillcolor="rgba(15,23,42,0.08)", line=dict(color=INK, width=1))
    fig.update_layout(**base_layout(
        margin=dict(l=76 if view == "market" else 34, r=14, t=24, b=22), bargap=0.15,
        dragmode="select", selectdirection="h", clickmode="event", hovermode="closest",
    ))
    fig.update_xaxes(showgrid=False, showline=False, tickformat="%b %Y", dtick="M6", tickfont=dict(size=11),
                     ticks="outside", ticklen=5, tickcolor="rgba(0,0,0,0)")      # a little space below the axis
    if full_range:
        fig.update_xaxes(range=[_month_start(full_range[0]) - pd.Timedelta(days=20),
                                _month_start(full_range[1]) + pd.Timedelta(days=20)])
    panel_title(fig, f"Net revenue per month ({unit} USD)", "x domain", "y domain")
    return fig


def _scale(largest: float) -> tuple[float, str]:
    """Millions for the full data, thousands when the filters leave only small amounts."""
    return (1e6, "M") if largest >= 0.5e6 else (1e3, "k")


def _total(df: pd.DataFrame) -> tuple[go.Figure, str]:
    month = df.groupby("order_month").agg(revenue=("net_revenue", "sum"), lines=("order_id", "size"),
                                          orders=("order_id", "nunique"))
    # Months without orders (e.g. after filtering) stay empty: the line is not drawn across them.
    months = pd.period_range(month.index[0], month.index[-1], freq="M").strftime("%Y-%m").tolist()
    full = month.reindex(months)
    items = month["lines"] / month["orders"]
    scale, unit = _scale(month["revenue"].max())

    fig = make_subplots(rows=1, cols=1)
    fig.add_trace(go.Scatter(
        x=[_month_start(m) for m in months], y=full["revenue"] / scale, mode="lines+markers", connectgaps=False,
        name="All markets", line=dict(color=AMOUNT, width=2.5), marker=dict(size=4, color=AMOUNT),
        fill="tozeroy", fillcolor="rgba(198,219,239,0.45)", hoveron="points",
        customdata=list(zip(months, full["lines"].fillna(0).astype(int), (full["lines"] / full["orders"]).fillna(0))),
        hovertemplate=_hover("all markets", unit, "<br>Items per order: %{customdata[2]:.1f}"),
    ))
    # Annotate the October 2017 break when both sides of it are visible.
    if months[0] < BREAK_MONTH <= months[-1]:
        bx = _month_start(BREAK_MONTH) - pd.Timedelta(days=15)
        fig.add_shape(type="line", xref="x", yref="paper", x0=bx, x1=bx, y0=0, y1=1,
                      line=dict(color=INK, width=1, dash="dash"))
        before, after = items[items.index < BREAK_MONTH].mean(), items[items.index > BREAK_MONTH].mean()
        text = "<b>Oct 2017</b>"
        if pd.notna(after):
            text += f"<br>from {before:.1f} to {after:.1f} items per order"
        fig.add_annotation(x=bx, y=0.3, xref="x", yref="y domain", xanchor="right", yanchor="middle", xshift=-8,
                           text=text, showarrow=False, align="right", font=dict(size=12, color=INK))
    fig.update_yaxes(gridcolor=GRID, zeroline=True, zerolinecolor=GRID, rangemode="tozero", nticks=4,
                     tickfont=dict(size=11))
    return fig, unit


def _by_market(df: pd.DataFrame) -> tuple[go.Figure, str]:
    by_market = df.pivot_table(index="order_month", columns="market", values="net_revenue",
                               aggfunc="sum", observed=True)
    lines = df.pivot_table(index="order_month", columns="market", values="order_id", aggfunc="size", observed=True)
    markets = [m for m in MARKETS if m in by_market.columns]
    largest = float(by_market.max().max())
    scale, unit = _scale(largest)
    fig = make_subplots(rows=len(markets), cols=1, shared_xaxes=True, vertical_spacing=0.03)
    for i, market in enumerate(markets, start=1):
        rev = by_market[market].dropna()
        fig.add_trace(go.Bar(
            x=[_month_start(m) for m in rev.index], y=rev / scale, name=market, marker_color=AMOUNT, marker_line_width=0,
            customdata=list(zip(rev.index, lines[market].reindex(rev.index).astype(int))),
            hovertemplate=_hover(market, unit),
        ), row=i, col=1)
        # Direct label instead of a legend; the same range in every row keeps the bars comparable.
        top = largest / scale * 1.05
        fig.update_yaxes(range=[0, top], tickvals=[top / 2], ticktext=[market], showgrid=False, zeroline=True,
                         zerolinecolor=GRID, zerolinewidth=1, tickfont=dict(size=11, color=INK), row=i, col=1)
    return fig, unit
