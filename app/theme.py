"""
theme.py - One place for all colours, fonts and shared chart settings.

Every colour has exactly ONE meaning in the whole dashboard ("be consistent",
"consider semantics", "do not use too many colors"):
- blue            = an amount of money (revenue, or a share of it),
- red             = bad: late deliveries and loss-making order lines, nothing else,
- orange / purple = margin below / above the average (margin map only),
- grey            = everything that needs no attention (reference, context, small samples).

There are no categorical hues: markets, categories and shipping modes are told apart by
their position and a direct label, which is easier to read than a colour legend.
"""

from __future__ import annotations

import plotly.graph_objects as go

# Inter is bundled in app/assets/fonts, so the dashboard looks the same offline.
# The fallbacks are fonts that exist on every Windows / macOS machine.
FONT = "Inter, 'Segoe UI', Roboto, Arial, sans-serif"

# --- Text colours -----------------------------------------------------------
INK = "#0F172A"        # titles, important numbers
TEXT = "#334155"       # normal text
MUTED = "#64748B"      # axis titles, notes
GRID = "#E2E8F0"

MARKETS = ["LATAM", "Europe", "Pacific Asia", "USCA", "Africa"]

# --- Semantic colours -------------------------------------------------------
BAD = "#CA0020"            # late or loss-making
BAD_LIGHT = "#F0A3A8"      # the same, while another row is selected
NEUTRAL = "#64748B"        # not above average / context (dark enough for white text on it)
NEUTRAL_LIGHT = "#CBD5E1"  # the same, while another row is selected
ACCENT = "#334155"         # dark slate for single-series marks that are not an amount
AMOUNT = "#2171B5"         # bars and lines that show money
AMOUNT_LIGHT = "#C6DBEF"   # the same, while another row is selected
SELECTED = "#111827"       # outline for the currently selected element

# ColorBrewer "Blues" (sequential, five clearly different steps). The lightest step is still
# visibly darker than white, because white means "no orders" on the map.
BLUES = ["#C6DBEF", "#9ECAE1", "#4292C6", "#2171B5", "#08306B"]
# ColorBrewer "PuOr" (diverging, colour-blind safe): orange = below, purple = above the overall
# margin, light grey = about average. Not red/blue, because red already means late / loss and
# blue already means an amount.
PUOR5 = ["#E66101", "#FDB863", "#ECECEF", "#B2ABD2", "#5E3C99"]
SMALL_SAMPLE = "#7B8794"   # darker grey: clearly different from the "about average" class
NO_DATA = "#FFFFFF"

SHIPPING_MODES = ["Same Day", "First Class", "Second Class", "Standard Class"]

# Minimum number of order lines before we trust a margin (country on the map, category in Q3).
MIN_LINES = 100
# A late rate is only coloured red when it is at least this much above the overall rate,
# so colour does not exaggerate differences of a fraction of a percentage point.
LATE_MARGIN_PP = 0.05


def margin_classes(overall: float) -> tuple[list[float], list[str]]:
    """Five margin classes around the overall margin: much lower / lower / about average
    (+-1 percentage point) / higher / much higher."""
    edges = [overall - 0.03, overall - 0.01, overall + 0.01, overall + 0.03]
    e = [f"{x * 100:.1f}" for x in edges]          # short labels; the colour bar title says "Margin (%)"
    labels = [f"< {e[0]}", f"{e[0]}–{e[1]}", f"{e[1]}–{e[2]} avg", f"{e[2]}–{e[3]}", f"> {e[3]}"]
    return edges, labels


def stepped_scale(colors: list[str]) -> list[list]:
    """Turn n colours into a stepped Plotly colour scale for z = 0 .. n-1 (classed map)."""
    n = len(colors)
    scale = []
    for i, c in enumerate(colors):
        scale.append([i / n, c])
        scale.append([(i + 1) / n, c])
    return scale


def panel_title(fig: go.Figure, text: str, xref: str, yref: str, x: float = 0, yshift: int = 5) -> None:
    """Horizontal title above a panel, used instead of rotated axis titles (easier to read)."""
    fig.add_annotation(text=text, x=x, y=1, xref=xref, yref=yref, xanchor="left", yanchor="bottom",
                       yshift=yshift, showarrow=False, align="left", font=dict(size=11, color=TEXT))


def bar_gap(rows: int) -> float:
    """Gap between horizontal bars; with fewer than four rows the bars do not get thicker."""
    return 1 - 0.7 * min(1.0, rows / 4)


def fmt_pct(v) -> str:
    """'12.3%' or '–' (never 'NaN%' in a tooltip)."""
    try:
        return "–" if v is None or v != v else f"{v:.1%}"
    except TypeError:
        return "–"


def fmt_value(v: float) -> str:
    """Bar label: '4.2', but '642' instead of '641.9'."""
    return f"{v:,.0f}" if abs(v) >= 100 else f"{v:.1f}"


def base_layout(**overrides) -> dict:
    """Layout settings shared by all five figures."""
    layout = dict(
        font=dict(family=FONT, size=11, color=TEXT),
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FFFFFF",
        margin=dict(l=10, r=10, t=10, b=10),
        hoverlabel=dict(bgcolor=INK, bordercolor=INK, font=dict(family=FONT, size=12, color="#FFFFFF")),
        showlegend=False,
    )
    layout.update(overrides)
    return layout


def empty_figure(detail: str = "No orders match the current filters") -> go.Figure:
    """Figure shown when the filters leave nothing (or too little) to plot - never an error or 'NaN'."""
    fig = go.Figure()
    fig.add_annotation(text=f"<b>No matching records</b><br><span style='font-size:11px'>{detail}.<br>"
                            "Click 'Reset' to see all data again.</span>",
                       # Centre of the card; without this the position depends on the axes of the chart before.
                       x=0.5, y=0.5, xref="paper", yref="paper",
                       showarrow=False, font=dict(size=13, color=MUTED, family=FONT))
    # autoexpand=False: do not keep the space that the labels of the chart before needed.
    fig.update_layout(**base_layout(margin=dict(l=10, r=10, t=10, b=10, autoexpand=False)))
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    return fig
