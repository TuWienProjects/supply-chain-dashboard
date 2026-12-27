"""
delivery_rate.py - Q5: which shipments miss their promise?

"Mode" (default) and "Region": share of shipped lines that arrived late, as bars on a common 0-100 % scale.
Bars are grey, and red only where the late rate is at least 5 percentage points above the
overall rate of all data (grey bars, colour only for the point you want to make). A smaller
threshold would colour half of the regions red for differences of 0.5 points.
"Days" (dumbbell): promised shipping days (open circle) vs. the days the LATE
shipments actually took (red dot). The length of the line is the delay. We do not plot the
average of all shipments: for Standard Class early and late ones cancel out (4.0 vs 3.99
days), which would wrongly suggest that the promise is kept.

The late rate is almost the same in every region: the shipping mode decides lateness, not the
destination. The region view lists the 8 regions with the most shipments and groups the rest,
so the labels stay readable.

Clicking a row selects that shipping mode or region and filters the other views.
"""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

from ..theme import (BAD, BAD_LIGHT, GRID, INK, LATE_MARGIN_PP, NEUTRAL, NEUTRAL_LIGHT, SHIPPING_MODES,
                     bar_gap, base_layout, empty_figure, panel_title)

TOP_REGIONS = 8
OTHER = "Other regions"


def group_small_regions(df: pd.DataFrame, selected: str | None = None) -> pd.DataFrame:
    """Keep the largest regions (and the selected one), put the others into one group."""
    size = df.loc[df["is_shipped"], "order_region"].value_counts()
    size = size[size > 0]
    if len(size) <= TOP_REGIONS + 1:
        return df
    keep = [str(r) for r in size.index[:TOP_REGIONS]]
    if selected and selected not in keep and selected in set(size.index.astype(str)):
        keep = keep[:-1] + [selected]
    return df.assign(order_region=df["order_region"].astype(str).where(df["order_region"].isin(keep), OTHER))


def delivery_table(df: pd.DataFrame, grouping: str = "mode") -> pd.DataFrame:
    col = "order_region" if grouping == "region" else "shipping_mode"
    shipped = df[df["is_shipped"]]
    late = shipped[shipped["is_late"]]
    t = (shipped.groupby(col, observed=True)
         .agg(promised=("days_scheduled", "mean"), actual=("days_real", "mean"),
              late_rate=("is_late", "mean"), lines=("order_id", "size"))
         .join(late.groupby(col, observed=True).agg(actual_late=("days_real", "mean"),
                                                    late_lines=("order_id", "size")))
         .reset_index().rename(columns={col: "group"}))
    t["late_lines"] = t["late_lines"].fillna(0).astype(int)
    # A group without late lines: its "late" dot sits on the promise.
    t["actual_late"] = t["actual_late"].fillna(t["promised"])
    t["group"] = t["group"].astype(str)
    if grouping == "region":
        t = t.sort_values("late_rate", ascending=False)
        t = pd.concat([t[t["group"] != OTHER], t[t["group"] == OTHER]])     # the rest always comes last
    else:
        order = {m: i for i, m in enumerate(SHIPPING_MODES)}
        t = t.sort_values("group", key=lambda s: s.map(order))
    return t.reset_index(drop=True)


def create_delivery_rate(df: pd.DataFrame, grouping: str = "mode", selected: str | None = None,
                         reference: float | None = None) -> go.Figure:
    """`reference` = late rate of all data. The bars are compared with it and not with the current
    selection; otherwise "First Class only" would be 100 % late and still look average (grey)."""
    if df.empty or not df["is_shipped"].any():
        return empty_figure("No shipped orders match the current filters")

    t = delivery_table(group_small_regions(df, selected) if grouping == "region" else df, grouping)
    overall = reference if reference is not None else float(df.loc[df["is_shipped"], "is_late"].mean())
    y = t["group"].tolist()
    fade = selected in y
    active = [g == selected or not fade for g in y]
    fig = _days(t, y, active) if grouping == "days" else _late_rate(t, y, active, overall)

    labels = [f"<b>{g}</b>" if g == selected else g for g in y]
    fig.update_layout(**base_layout(margin=dict(l=8, r=14, t=24, b=22 if grouping == "days" else 8),
                                    bargap=0.15 if len(y) > 8 else bar_gap(len(y)), clickmode="event"))
    fig.update_yaxes(autorange="reversed", showgrid=False, automargin=True, ticksuffix=" ", tickvals=y, ticktext=labels,
                     tickfont=dict(size=12, color=INK))
    return fig


def _late_rate(t: pd.DataFrame, y: list[str], active: list[bool], overall: float) -> go.Figure:
    above = (t["late_rate"] >= overall + LATE_MARGIN_PP).to_numpy()
    colors = [(BAD if a else NEUTRAL) if on else (BAD_LIGHT if a else NEUTRAL_LIGHT) for a, on in zip(above, active)]
    # The value is printed inside the bar, so the average line can never cross it.
    fig = go.Figure(go.Bar(
        x=t["late_rate"] * 100, y=y, orientation="h", marker_color=colors, marker_line_width=0,
        text=[f"{v:.0%}" for v in t["late_rate"]], textposition="inside", insidetextanchor="start", textangle=0,
        insidetextfont=dict(color=["#FFFFFF" if on else INK for on in active]), textfont=dict(size=12),
        constraintext="none", customdata=t["lines"],
        hovertemplate="<b>%{y}</b><br>Late: %{x:.1f}% of shipped lines<br>Shipped lines: %{customdata:,}<extra></extra>",
    ))
    fig.add_vline(x=overall * 100, line=dict(color=INK, width=1, dash="dot"))
    fig.update_xaxes(range=[0, 101], visible=False)
    panel_title(fig, f"Late (%) · dotted: all data {overall * 100:.0f} % · red: clearly above", "x domain", "y domain")
    return fig


def _days(t: pd.DataFrame, y: list[str], active: list[bool]) -> go.Figure:
    """Promise vs. late shipments."""
    fig = go.Figure()
    for g, p, a in zip(y, t["promised"], t["actual_late"]):
        fig.add_trace(go.Scatter(x=[p, a], y=[g, g], mode="lines", line=dict(color=NEUTRAL_LIGHT, width=4),
                                 hoverinfo="skip"))
    fig.add_trace(go.Scatter(
        x=t["promised"], y=y, mode="markers", name="Promised",
        marker=dict(size=13, color="#FFFFFF", line=dict(color=INK, width=1.8)), customdata=t["lines"],
        hovertemplate="<b>%{y}</b><br>Promised: %{x:.1f} days<br>Shipped lines: %{customdata:,}<extra></extra>",
    ))
    fig.add_trace(go.Scatter(
        x=t["actual_late"], y=y, mode="markers", name="Late shipments",
        marker=dict(size=13, color=[(BAD if on else BAD_LIGHT) if n > 0 else INK
                                    for n, on in zip(t["late_lines"], active)]),
        customdata=list(zip(t["late_lines"], t["actual_late"] - t["promised"], t["actual"])),
        hovertemplate="<b>%{y}</b><br>Late shipments took %{x:.1f} days (%{customdata[1]:.1f} days late)"
                      "<br>Late lines: %{customdata[0]:,}<br>All shipments: %{customdata[2]:.2f} days on average"
                      "<extra></extra>",
    ))
    max_days = float(max(t["promised"].max(), t["actual_late"].max()))
    fig.update_xaxes(range=[-0.4, max(5.0, max_days + 0.4)], dtick=1, gridcolor=GRID, zeroline=False,
                     tickfont=dict(size=11))
    panel_title(fig, f"Days: ○ promised <span style='color:{BAD}'>●</span> late shipments", "x domain", "y domain")
    return fig
