"""
category_heatmap.py - Q3: what sells, and at what margin?

"Revenue" (default) and "Margin": horizontal bars, always sorted by net revenue, so a category
keeps its place when the view changes. Length on a common zero baseline is the most accurate
visual channel. One measure at a time keeps the chart simple; the other is in the tooltip.
"By market": heatmap of category x market (binning) for the detail question
"is the mix the same everywhere?". The share is printed in every cell, because colour alone
is not good for comparing values, so the chart needs no colour legend.

Rows: the eight categories with the most revenue in the current selection + "Other"
(small categories are grouped). In the full data these eight make 85 % of the revenue.

Clicking a row selects that category and filters the other views.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from ..theme import (AMOUNT, AMOUNT_LIGHT, BLUES, INK, MARKETS, MIN_LINES, NEUTRAL, NEUTRAL_LIGHT, SELECTED,
                     bar_gap, base_layout, empty_figure, fmt_pct, fmt_value, panel_title)

TOP_N = 8


def _rows(df: pd.DataFrame, selected_category: str | None) -> tuple[list[str], pd.Series]:
    """Row names (top categories + "Other") and the row each order line belongs to."""
    totals = df.groupby("category_name", observed=True)["net_revenue"].sum().sort_values(ascending=False)
    top = [str(c) for c in totals.index[:TOP_N]]
    # A selected category always gets its own row, so its highlight never disappears.
    if selected_category and selected_category not in top and selected_category in set(totals.index.astype(str)):
        top = top[:-1] + [selected_category]
    rows = top + (["Other"] if len(totals) > len(top) else [])
    label = df["category_name"].astype("category").map(lambda c: c if c in top else "Other").astype(str)
    return rows, label


def category_totals(df: pd.DataFrame, selected_category: str | None = None) -> pd.DataFrame:
    """Revenue, margin and line count per row (also used by the tests)."""
    rows, label = _rows(df, selected_category)
    t = (df.assign(row=label).groupby("row")
         .agg(revenue=("net_revenue", "sum"), profit=("profit", "sum"), lines=("order_id", "size")).reindex(rows))
    t["margin"] = t["profit"] / t["revenue"].where(t["revenue"] > 0)
    t["share"] = t["revenue"] / t["revenue"].sum()
    return t


def category_table(df: pd.DataFrame, selected_category: str | None = None) -> dict:
    """The same per market (rows x markets)."""
    rows, label = _rows(df, selected_category)
    present = set(df["market"].astype(str).unique())
    cols = [m for m in MARKETS if m in present]
    grouped = pd.DataFrame({"row": label, "col": df["market"].astype(str),
                            "rev": df["net_revenue"], "profit": df["profit"]}).groupby(["row", "col"])
    rev = grouped["rev"].sum().unstack().reindex(index=rows, columns=cols).fillna(0.0)
    profit = grouped["profit"].sum().unstack().reindex(index=rows, columns=cols).fillna(0.0)
    lines = grouped.size().unstack().reindex(index=rows, columns=cols).fillna(0).astype(int)
    share = rev.div(rev.sum(axis=0).replace(0, np.nan), axis=1).fillna(0.0) * 100
    margin = profit / rev.where(rev > 0)            # NaN where a cell has no revenue
    return {"rows": rows, "cols": cols, "rev": rev, "profit": profit, "lines": lines,
            "share": share, "margin": margin}


def create_category_view(df: pd.DataFrame, view: str = "revenue", selected_category: str | None = None) -> go.Figure:
    if df.empty:
        return empty_figure("No orders match the current filters")
    fig = _by_market(df, selected_category) if view == "market" else _bars(df, view, selected_category)
    fig.update_yaxes(autorange="reversed", showgrid=False, zeroline=False, ticksuffix=" ", automargin=True,
                     tickmode="linear", dtick=1,      # never skip a category name on small screens
                     tickfont=dict(size=12, color=INK))
    return fig


def _bars(df: pd.DataFrame, metric: str, selected: str | None) -> go.Figure:
    t = category_totals(df, selected)
    rows = list(t.index)
    active = [r == selected or selected not in rows for r in rows]
    if metric == "margin":
        # Margins of small categories are mostly noise, so their bars are light.
        value, title = t["margin"] * 100, "Margin (%)"
        colors = [NEUTRAL if (on and n >= MIN_LINES) else NEUTRAL_LIGHT for on, n in zip(active, t["lines"])]
    else:
        scale, unit = (1e6, "M USD") if t["revenue"].max() >= 1e6 else (1e3, "k USD")
        value, title = t["revenue"] / scale, f"Net revenue ({unit})"
        colors = [AMOUNT if on else AMOUNT_LIGHT for on in active]

    fig = go.Figure(go.Bar(
        x=value, y=rows, orientation="h", marker_line_width=0, marker_color=colors,
        text=["–" if v != v else fmt_value(v) for v in value], textposition="outside", cliponaxis=False,
        constraintext="none", textfont=dict(size=12, color=INK),
        customdata=list(zip(t["lines"], [fmt_pct(v) for v in t["share"]], [fmt_pct(v) for v in t["margin"]],
                            t["revenue"])),
        hovertemplate="<b>%{y}</b><br>Net revenue: $%{customdata[3]:,.0f} (%{customdata[1]} of all)"
                      "<br>Margin: %{customdata[2]}<br>Order lines: %{customdata[0]:,}<extra></extra>",
    ))
    low, high = min(0.0, float(value.min())), max(0.0, float(value.max()))
    fig.update_layout(**base_layout(margin=dict(l=8, r=12, t=24, b=8), clickmode="event", bargap=bar_gap(len(rows))))
    fig.update_xaxes(visible=False, range=[low * 1.2, high * 1.12 or 1])
    panel_title(fig, title, "x domain", "y domain")
    return fig


def _by_market(df: pd.DataFrame, selected: str | None) -> go.Figure:
    t = category_table(df, selected)
    rows, cols = t["rows"], t["cols"]
    share = t["share"].to_numpy()
    # Tooltip text is formatted here, so an empty cell shows "–" and never "NaN%".
    custom = np.dstack([
        [[f"{v:.1f}%" for v in r] for r in share],
        [[f"${v:,.0f}" for v in r] for r in t["rev"].to_numpy()],
        [[fmt_pct(v) for v in r] for r in t["margin"].to_numpy()],
        [[f"{int(v):,}" for v in r] for r in t["lines"].to_numpy()],
    ])
    zmax = max(5.0, float(np.ceil(share.max() / 5) * 5))
    fig = go.Figure(go.Heatmap(
        z=share, x=cols, y=rows, zmin=0, zmax=zmax, showscale=False, xgap=2, ygap=2, customdata=custom,
        colorscale=[[0, "#FFFFFF"], [0.25, BLUES[0]], [0.5, BLUES[1]], [0.8, BLUES[2]], [1, BLUES[3]]],
        hovertemplate="<b>%{y}</b> · %{x}<br>Share of market revenue: %{customdata[0]}<br>Net revenue: %{customdata[1]}"
                      "<br>Margin: %{customdata[2]}<br>Order lines: %{customdata[3]}<extra></extra>",
    ))
    # Cell labels as annotations so each one can have its own colour (dark cells get white text).
    fig.update_layout(annotations=[
        dict(x=c, y=r, text=f"{v:.0f}" if v >= 0.5 else ("<1" if v > 0 else "–"), showarrow=False,
             font=dict(size=11, color="#FFFFFF" if v / zmax > 0.9 else INK))
        for r, line in zip(rows, share) for c, v in zip(cols, line)
    ])
    if selected in rows:
        i = rows.index(selected)
        fig.add_shape(type="rect", xref="paper", yref="y", x0=0, x1=1, y0=i - 0.5, y1=i + 0.5,
                      line=dict(color=SELECTED, width=2), fillcolor="rgba(0,0,0,0)")
    fig.update_layout(**base_layout(margin=dict(l=8, r=8, t=24, b=22), clickmode="event"))
    fig.update_xaxes(showgrid=False, tickfont=dict(size=11, color=INK), tickangle=0, showline=False)
    panel_title(fig, "Share of each market's net revenue (%)", "x domain", "y domain")
    return fig
