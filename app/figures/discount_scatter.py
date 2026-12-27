"""
discount_scatter.py - Q4: do discounts cause the losses?

The discount rate has only 18 levels (0-25 %), so a raw scatter of 170,000 lines would be
18 overplotted columns. Instead we aggregate per discount level ("model-based
abstraction": mean -> position, confidence interval -> length).

"Losses" (default): share of order lines that lose money, and how much profit that costs: the sum
of all losses divided by the sum of all profits of the other lines.
"Profit": mean profit ratio per discount level with its 95 % confidence interval.
Both would slope if discounts mattered; both are flat. We use dots, not bars: 18 red bars of
the same height were a lot of ink for "nothing changes" (data-ink ratio).

The x-axis is numeric, so 15 % to 25 % is twice as long as 15 % to 20 %. The y-axis starts at zero,
otherwise differences of one percentage point would look large.

The CI uses the normal approximation; with about 9,600 lines per level that is safe
(central limit theorem). Levels with fewer than 30 lines are light grey.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from ..theme import ACCENT, BAD, GRID, INK, MUTED, NEUTRAL_LIGHT, base_layout, empty_figure, panel_title


def discount_stats(df: pd.DataFrame) -> dict:
    """Per-level aggregates and summary numbers (also used by the tests)."""
    g = df.groupby("discount_rate").agg(
        mean_ratio=("profit_ratio", "mean"), sd=("profit_ratio", "std"),
        n=("profit_ratio", "size"), loss_share=("is_loss", "mean"),
    ).reset_index()
    g["ci95"] = 1.96 * g["sd"].fillna(0) / np.sqrt(g["n"])
    r = df["discount_rate"].corr(df["profit_ratio"]) if len(df) > 2 else np.nan
    gains = df.loc[df["profit"] > 0, "profit"].sum()
    losses = -df.loc[df["profit"] < 0, "profit"].sum()
    return {
        "levels": g,
        "r": float(r) if pd.notna(r) else None,
        "loss_share": float(df["is_loss"].mean()),
        "loss_vs_gain": float(losses / gains) if gains > 0 else None,
        "mean_ratio": float(df["profit_ratio"].mean()),
    }


MIN_LEVEL_LINES = 30   # below this a discount level's mean / share is shown in grey (too noisy)


def create_discount_scatter(df: pd.DataFrame, view: str = "loss") -> go.Figure:
    if df.empty:
        return empty_figure("No orders match the current filters")
    if len(df) < MIN_LEVEL_LINES * 3:
        return empty_figure(f"Only {len(df)} order lines – too few for a reliable comparison of 18 discount levels")

    s = discount_stats(df)
    g = s["levels"]
    x = g["discount_rate"] * 100
    ok = (g["n"] >= MIN_LEVEL_LINES).to_numpy()

    if view == "profit":
        value, average, colour = g["mean_ratio"] * 100, s["mean_ratio"] * 100, ACCENT
        r = "" if s["r"] is None else f" · r = {s['r']:.3f}".replace("-", "−")
        title = f"Profit ratio (%), mean ± 95 % CI{r}"
        low, high = float((value - g["ci95"] * 100).min()), max(16.0, float((value + g["ci95"] * 100).max()))
        error = dict(type="data", array=g["ci95"] * 100, color=ACCENT, thickness=1.4, width=0)
        hover = "Average profit ratio: %{y:.1f}% (±%{customdata[1]:.1f})"
    else:
        value, average, colour = g["loss_share"] * 100, s["loss_share"] * 100, BAD
        title = "Order lines that lose money (%)"
        low, high, error = 0.0, max(24.0, float(value.max())), None
        hover = "Loss-making lines: %{y:.1f}%"

    fig = go.Figure(go.Scatter(
        x=x, y=value, mode="markers", error_y=error,
        marker=dict(color=[colour if o else NEUTRAL_LIGHT for o in ok], size=10),
        customdata=np.c_[g["n"], g["ci95"] * 100],
        hovertemplate=f"Discount %{{x:.0f}}%<br>{hover}<br>Order lines: %{{customdata[0]:,}}<extra></extra>",
    ))
    fig.add_hline(y=average, line=dict(color=MUTED, width=1, dash="dot"), layer="below")
    # There is no discount level between 20 and 25 %, so the label never covers a dot.
    fig.add_annotation(text=f"avg. {average:.0f} %".replace("-", "−"), x=22.5, y=average, xref="x", yref="y",
                       yanchor="bottom", showarrow=False, font=dict(size=12, color=INK))
    if view == "loss" and s["loss_vs_gain"]:
        # Second half of Q4 ("how much profit is lost?"), in the empty space below the dots.
        fig.add_annotation(text=f"These losses cancel out <b>{s['loss_vs_gain']:.0%}</b> of the other profits".replace("%", " %"),
                           x=0.5, y=average / 4, xref="x domain", yref="y", showarrow=False,
                           font=dict(size=13, color=INK))
    fig.update_layout(**base_layout(margin=dict(l=30, r=14, t=24, b=36)))
    x_title = "Discount (%)" + ("" if ok.all() else f" · light grey: under {MIN_LEVEL_LINES} lines")
    fig.update_xaxes(showgrid=False, zeroline=False, range=[-1, 26], tickvals=[0, 5, 10, 15, 20, 25],
                     tickfont=dict(size=11), title_text=x_title, title_font=dict(size=11, color=MUTED), title_standoff=4)
    fig.update_yaxes(range=[min(0.0, low * 1.1), high * 1.1], gridcolor=GRID, zeroline=True,
                     zerolinecolor=NEUTRAL_LIGHT, nticks=4, tickfont=dict(size=11))
    panel_title(fig, title, "x domain", "y domain")
    return fig
