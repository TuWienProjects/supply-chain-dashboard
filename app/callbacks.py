"""
callbacks.py - All interaction of the dashboard.

1. Clicks / brushes inside the charts update one "selection" store.
2. One main callback reads the sidebar filters, the view toggles and the selection,
   recomputes the KPI cards and redraws the five views.
3. "Clear chart selections" and "Reset all" buttons (handled in the first callback).

Linking rule (see filters.py): a selection filters every other view and the KPIs;
the view where it was made only highlights it.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any

from dash import Input, Output, State, callback, ctx, html, no_update

from .data_loader import ISO3_TO_EN, get_data
from .figures import (
    create_category_view,
    create_delivery_rate,
    create_discount_scatter,
    create_monthly_trend,
    create_world_map,
)
from .figures.delivery_rate import OTHER as OTHER_REGIONS
from .findings import HEADLINES, QUESTIONS
from .filters import EMPTY_SELECTION, SidebarFilters, compute_kpis, data_for_view, kpis_by_period, sidebar_mask
from .sparkline import sparkline
from .theme import MIN_LINES

# Loaded once when the app starts (about 5 MB, < 1 s).
DF = get_data()
# Reference values for "x % of all": with and without cancelled / fraud lines, so the
# comparison always uses the same rule as the current view (never more than 100 %).
ALL_KPIS = {
    True: compute_kpis(DF, SidebarFilters(exclude_canceled=True), EMPTY_SELECTION),
    False: compute_kpis(DF, SidebarFilters(exclude_canceled=False), EMPTY_SELECTION),
}
FULL_RANGE = (DF["order_month"].min(), DF["order_month"].max())
ALL_MONTHS = sorted(DF["order_month"].unique())
# The last two years with data for all 12 months (2016 and 2017; January 2018 alone is not comparable).
_MONTHS_PER_YEAR = DF.groupby("order_year")["order_month"].nunique()
YEAR_BEFORE, LAST_YEAR = sorted(int(y) for y in _MONTHS_PER_YEAR[_MONTHS_PER_YEAR == 12].index)[-2:]
MIN_LINES_MONTH = 30       # fewer order lines in a month: percentages jump by chance, so leave a gap


def _month(x: Any) -> str | None:
    """Plotly returns dates like '2017-10-01' (or with a time); we need '2017-10'."""
    return str(x)[:7] if x else None


def _toggle(current: Any, new: Any) -> Any:
    return None if current == new else new


# ---------------------------------------------------------------------------
# 1. Chart clicks -> selection store (and the reset button -> sidebar defaults)
# ---------------------------------------------------------------------------
SIDEBAR_IDS = ["filter-market", "filter-year", "filter-segment", "filter-shipping", "filter-category"]
TOGGLE_IDS = ["radio-map-metric", "radio-trend-view", "radio-category-view", "radio-discount-view",
              "radio-delivery-group"]
# Filter bar values, the cancelled/fraud switch and the five view toggles after "Reset all".
# The Q5 toggle is also an input of this callback; Dash allows a callback to update its own input.
SIDEBAR_DEFAULTS = [[], [], [], [], [], ["exclude"], "revenue", "total", "revenue", "loss", "mode"]


@callback(
    Output("store-selection", "data"),
    *[Output(i, "value") for i in SIDEBAR_IDS],
    Output("check-exclude-fraud", "value"),
    *[Output(i, "value") for i in TOGGLE_IDS],
    Input("chart-world-map", "clickData"),
    Input("chart-monthly-trend", "clickData"),
    Input("chart-monthly-trend", "selectedData"),
    Input("chart-category-heatmap", "clickData"),
    Input("chart-delivery-rate", "clickData"),
    Input("btn-clear-selection", "n_clicks"),
    Input("btn-reset", "n_clicks"),
    Input("radio-delivery-group", "value"),
    State("store-selection", "data"),
    prevent_initial_call=True,
)
def update_selection(map_click, trend_click, trend_brush, heat_click, delivery_click,
                     _clear, _reset, delivery_group, current):
    """Returns the new selection plus the sidebar values (unchanged unless "Reset all" was clicked).

    Both are outputs of ONE callback on purpose: with two separate callbacks the main
    update could start before the cleared selection arrived and show stale data.
    """
    keep_sidebar = [no_update] * len(SIDEBAR_DEFAULTS)
    sel = _new_selection(map_click, trend_click, trend_brush, heat_click, delivery_click, delivery_group, current)
    if "btn-reset" in {t["prop_id"].split(".")[0] for t in ctx.triggered}:
        return (sel, *SIDEBAR_DEFAULTS)
    return (sel, *keep_sidebar)


def _new_selection(map_click, trend_click, trend_brush, heat_click, delivery_click, delivery_group, current):
    sel = {**EMPTY_SELECTION, **(current or {})}
    # Several inputs can change in the same round trip (e.g. Plotly sends an empty
    # selection while a button is clicked), so look at all of them, buttons first.
    fired = {t["prop_id"].split(".")[0] for t in ctx.triggered}
    trigger = ctx.triggered_id

    if fired & {"btn-clear-selection", "btn-reset"}:
        return dict(EMPTY_SELECTION)

    if "radio-delivery-group" in fired:
        # A selected mode has no row in the region view (and the other way round), so it is dropped.
        hidden = "mode" if delivery_group == "region" else "region"
        if not sel[hidden]:
            return no_update          # nothing to drop: saves a second redraw of all views
        sel[hidden] = None
        return sel

    if trigger == "chart-world-map" and map_click:
        # A click on the map carries "location"; a click on a country bar has the code in customdata.
        point = map_click["points"][0]
        code = point.get("location") or (point.get("customdata") or [None])[-1]
        if code:
            sel["country"] = _toggle(sel["country"], code)

    elif trigger == "chart-monthly-trend" and any(t["prop_id"].endswith("selectedData") for t in ctx.triggered):
        # Brushing (drag) selects a range of months; double-click (selectedData = None) clears it.
        # Plotly also sends an empty selection after every redraw - that one is ignored.
        if trend_brush is None:
            sel["months"] = None
        else:
            months = sorted({_month(p.get("x")) for p in trend_brush.get("points", []) if p.get("x")})
            if not months:
                return no_update
            sel["months"] = [months[0], months[-1]]

    elif trigger == "chart-monthly-trend" and trend_click:
        m = _month(trend_click["points"][0].get("x"))
        sel["months"] = None if sel["months"] == [m, m] else [m, m]

    elif trigger == "chart-category-heatmap" and heat_click:
        category = heat_click["points"][0].get("y")
        if category != "Other":
            sel["category"] = _toggle(sel["category"], category)

    elif trigger == "chart-delivery-rate" and delivery_click:
        value = delivery_click["points"][0].get("y")
        key = "region" if delivery_group == "region" else "mode"
        if value != OTHER_REGIONS:
            sel[key] = _toggle(sel[key], value)

    else:
        return no_update
    return sel


# ---------------------------------------------------------------------------
# 2. Main update: KPIs, selection chips and the five views
# ---------------------------------------------------------------------------
def _fmt_money(v: float) -> str:
    return f"${v / 1e6:.2f} M" if v >= 1e6 else f"${v / 1e3:,.0f} k" if v >= 1e3 else f"${v:,.0f}"


def _fmt_pct(v: float | None) -> str:
    return "–" if v is None else f"{v:.1%}"


def _kpi_texts(k: dict, filtered: bool, exclude_canceled: bool = True) -> dict:
    """Main value + one line of context for each KPI card."""
    a = ALL_KPIS[exclude_canceled]
    if filtered and a["revenue"]:
        rev_sub = f"{k['revenue'] / a['revenue']:.1%} of all ({_fmt_money(a['revenue'])})"
        margin_sub = f"all data: {_fmt_pct(a['margin'])}"
        orders_sub = f"{k['lines']:,} order lines"
        late_sub = f"all data: {_fmt_pct(a['late_rate'])}"
    else:
        # Nothing to compare with yet; the definitions are in the tooltips of the cards.
        rev_sub = margin_sub = orders_sub = late_sub = ""
    return {
        "kpi-revenue": _fmt_money(k["revenue"]), "kpi-revenue-sub": rev_sub,
        "kpi-margin": _fmt_pct(k["margin"]), "kpi-margin-sub": margin_sub,
        "kpi-orders": f"{k['orders']:,}", "kpi-orders-sub": orders_sub,
        "kpi-late": _fmt_pct(k["late_rate"]), "kpi-late-sub": late_sub,
        "kpi-fraud": _fmt_pct(k["canceled_share"]), "kpi-fraud-sub": f"{k['canceled_lines']:,} order lines" if filtered else "",
    }


def _from_keys(filters_key: tuple, selection_key: tuple) -> tuple[SidebarFilters, dict]:
    """The cached functions below need hashable arguments (tuples); this turns them back."""
    *lists, exclude_canceled = filters_key
    return (SidebarFilters(*[list(v) for v in lists], exclude_canceled=exclude_canceled),
            {k: list(v) if isinstance(v, tuple) else v for k, v in selection_key})


# Card id -> (column in kpis_by_period, is the KPI a percentage?)
KPI_COLUMNS = {"kpi-revenue": ("revenue", False), "kpi-margin": ("margin", True), "kpi-orders": ("orders", False),
               "kpi-late": ("late_rate", True), "kpi-fraud": ("canceled_share", True)}
KPI_IDS = [i + part for i in KPI_COLUMNS for part in ("", "-sub", "-change", "-trend")]


def _change_text(before: float, after: float, is_percentage: bool) -> str:
    """Change between the two years: in % for amounts, in percentage points for percentages."""
    if is_percentage:
        text = f"{(after - before) * 100:+.1f} pts"
    elif before > 0:
        text = f"{after / before - 1:+.1%}"
    else:
        return ""
    return text.replace("-", "−") + f" in {LAST_YEAR}"


@lru_cache(maxsize=128)
def _kpi_history(filters_key: tuple, selection_key: tuple) -> dict:
    """Year-to-year change and trend line of every KPI card."""
    filters, sel = _from_keys(filters_key, selection_key)
    years = kpis_by_period(DF, filters, sel, "order_year")
    months = kpis_by_period(DF, filters, sel, "order_month").reindex(ALL_MONTHS)

    # No year comparison while the user looks at a certain time, if one year has too few order lines, or if
    # a month without orders makes the years incomparable (markets were served one after another: Africa
    # has orders only from Aug 2016 to Jan 2017, which would look like a collapse of 88 %).
    in_months = months.index[months["lines"] > 0].str[:4].value_counts()
    time_filter = bool(filters.years or sel["months"])
    comparable = not time_filter and all(
        y in years.index and years.loc[y, "lines"] >= MIN_LINES and in_months.get(str(y), 0) == 12 for y in (YEAR_BEFORE, LAST_YEAR))
    start, end = sel["months"] or FULL_RANGE
    active = [start <= m <= end and (not filters.years or int(m[:4]) in {int(y) for y in filters.years})
              for m in ALL_MONTHS]

    out = {}
    for card, (column, is_percentage) in KPI_COLUMNS.items():
        out[f"{card}-change"] = _change_text(years.loc[YEAR_BEFORE, column], years.loc[LAST_YEAR, column],
                                             is_percentage) if comparable else ""
        # A month without orders is 0 for revenue and orders, but unknown for a percentage.
        values = (months[column].where(months["lines"] >= MIN_LINES_MONTH) if is_percentage
                  else months[column].fillna(0))
        src = sparkline([None if v != v else float(v) for v in values], active) if months["lines"].any() else ""
        out[f"{card}-trend"] = html.Img(src=src, alt="Monthly trend, January 2015 to January 2018") if src else ""
    return out


def _chips(sel: dict) -> list:
    labels = []
    if sel["country"]:
        labels.append(str(ISO3_TO_EN.get(sel['country'], sel['country'])))
    if sel["months"]:
        a, b = sel["months"]
        labels.append(a if a == b else f"{a} to {b}")
    if sel["category"]:
        labels.append(sel['category'])
    if sel["mode"]:
        labels.append(sel['mode'])
    if sel["region"]:
        labels.append(sel['region'])
    if not labels:
        return [html.Span("Click any chart to filter the others", className="chip-empty")]
    return [html.Span(t, className="filter-chip") for t in labels]


# One toggle click asks for all five views again although only one of them changes. Finished figures
# are therefore kept in memory: same view + same filters + same selection -> no new calculation.
@lru_cache(maxsize=128)
def _figure(view: str, filters_key: tuple, selection_key: tuple, option: str | None):
    filters, sel = _from_keys(filters_key, selection_key)
    df = data_for_view(DF, sidebar_mask(DF, filters), sel, view)
    if view == "map":
        return create_world_map(df, option, sel["country"])
    if view == "trend":
        return create_monthly_trend(df, sel["months"], FULL_RANGE, option)
    if view == "heatmap":
        return create_category_view(df, option, sel["category"])
    if view == "delivery":
        return create_delivery_rate(df, option, sel["region"] if option == "region" else sel["mode"],
                                    ALL_KPIS[True]["late_rate"])
    return create_discount_scatter(df, option)


def headlines(views: dict, is_filtered: bool) -> list[str]:
    """The finding for the full data; the neutral question once anything is filtered, because a
    finding was checked for the full data only."""
    return [QUESTIONS[q] if is_filtered else HEADLINES[q][views[q]] for q in QUESTIONS]


# The headlines are outputs of the same callback as the charts, so a new headline never stands
# above an old chart, not even for a moment.
@callback(
    *[Output(i, "children") for i in KPI_IDS],
    Output("breadcrumb-chips", "children"),
    Output("chart-world-map", "figure"),
    Output("chart-delivery-rate", "figure"),
    Output("chart-monthly-trend", "figure"),
    Output("chart-category-heatmap", "figure"),
    Output("chart-discount-scatter", "figure"),
    *[Output(f"title-{q}", "children") for q in QUESTIONS],
    Input("filter-market", "value"),
    Input("filter-year", "value"),
    Input("filter-segment", "value"),
    Input("filter-shipping", "value"),
    Input("filter-category", "value"),
    Input("check-exclude-fraud", "value"),
    Input("radio-map-metric", "value"),
    Input("radio-delivery-group", "value"),
    Input("radio-category-view", "value"),
    Input("store-selection", "data"),
    Input("radio-trend-view", "value"),
    Input("radio-discount-view", "value"),
)
def update_dashboard(markets, years, segments, modes, categories, exclude, map_metric, delivery_group,
                     category_view, selection, trend_view="total", discount_view="loss"):
    filters = SidebarFilters(
        markets=markets or [], years=years or [], segments=segments or [], modes=modes or [],
        categories=categories or [], exclude_canceled=bool(exclude and "exclude" in exclude),
    )
    sel = {**EMPTY_SELECTION, **(selection or {})}

    kpis = compute_kpis(DF, filters, sel)
    is_filtered = (any([filters.markets, filters.years, filters.segments, filters.modes, filters.categories])
                   or any(sel.values()) or not filters.exclude_canceled)
    texts = _kpi_texts(kpis, is_filtered, filters.exclude_canceled)

    filters_key = (*[tuple(v) for v in (filters.markets, filters.years, filters.segments, filters.modes,
                                        filters.categories)], filters.exclude_canceled)
    selection_key = tuple((k, tuple(v) if isinstance(v, list) else v) for k, v in sel.items())
    texts |= _kpi_history(filters_key, selection_key)
    figures = [_figure(view, filters_key, selection_key, option) for view, option in (
        ("map", map_metric), ("delivery", delivery_group), ("trend", trend_view), ("heatmap", category_view),
        ("discount", discount_view))]
    chips = _chips(sel)
    if kpis["lines"] == 0 and any(sel.values()):
        # e.g. "Region: East of USA" is selected and then the sidebar is set to Europe.
        chips.append(html.Span("No matching records",
                               className="chip-warning"))
    titles = headlines({"Q1": map_metric, "Q2": trend_view, "Q3": category_view, "Q4": discount_view,
                        "Q5": delivery_group}, is_filtered)
    return (*[texts[i] for i in KPI_IDS], chips, *figures, *titles)
