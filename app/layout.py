"""
layout.py - The single-screen layout.

Structure (top to bottom):
  header with the active chart selections  ->  filter bar  ->  five KPI cards
  the five views in reading order: Q1 Q2 / Q3 Q4 Q5  ->  data source

One chart and one message per card: the headline says what to see, the toggle opens the details,
and everything else (definitions, order line counts) is in the tooltips. The dashboard is meant
for a broad, non-expert audience (avoiding the "curse of knowledge").
"""

from __future__ import annotations

from dash import dcc, html

from .data_loader import get_data
from .findings import HEADLINES, QUESTIONS
from .theme import MARKETS, SHIPPING_MODES

_DF = get_data()
_CATEGORIES = (
    _DF.groupby("category_name", observed=True)["net_revenue"].sum().sort_values(ascending=False).index.astype(str)
)
_YEARS = sorted(_DF["order_year"].unique().tolist())

# Facts in the header are computed from the data, not typed in.
_FACTS = (f"{len(_DF):,} order lines · {_DF['country_iso3'].nunique()} destination countries · "
          f"{_DF['order_date'].min():%b %Y} – {_DF['order_date'].max():%b %Y}")

GRAPH_CONFIG = {"displayModeBar": False, "displaylogo": False}
MAP_CONFIG = {
    **GRAPH_CONFIG,
    "scrollZoom": True,
    # Country shapes are bundled in app/assets/topojson so the map also works offline.
    "topojsonURL": "assets/topojson/",
}


def _kpi(label: str, value_id: str, sub_id: str, definition: str, extra_class: str = "") -> html.Div:
    return html.Div(className=f"kpi-card {extra_class}", title=definition, children=[
        html.Div(className="kpi-main", children=[
            html.P(label, className="kpi-label"),
            html.Span("…", id=value_id, className="kpi-value"),
            html.Div(className="kpi-context-row", children=[
                html.Span("", id=f"{value_id}-change", className="kpi-change",
                          title="Change from 2016 to 2017, the last two complete years. pts = percentage points."),
                html.Span("", id=sub_id, className="kpi-subtext"),
            ]),
        ]),
        html.Span("", id=f"{value_id}-trend", className="kpi-trend",
                  title="Monthly trend, Jan 2015 – Jan 2018 (starts at zero). Dark: selected months."),
    ])


def _dropdown(label: str, id_: str, options: list, placeholder: str) -> html.Div:
    # The placeholder ("All markets") already names the filter; the label is for screen readers.
    return html.Div(className="filter-group", title=label, children=[
        html.Label(label, htmlFor=id_, className="sr-only"),
        dcc.Dropdown(id=id_, options=options, value=[], multi=True, placeholder=placeholder,
                     className="dash-dropdown", clearable=True),
    ])


def _toggle(id_: str, options: list[tuple[str, str]], value: str) -> dcc.RadioItems:
    return dcc.RadioItems(id=id_, options=[{"label": l, "value": v} for l, v in options], value=value,
                          inline=True, className="custom-segmented")


def _card(qid: str, graph_id: str, toggle: dcc.RadioItems, config=None, grow: int = 1, note: str = ""):
    """One chart card. The tooltip of the headline gives its research question (project plan)."""
    return html.Section(className="chart-card", style={"flex": f"{grow} 1 0"}, children=[
        html.Div(className="chart-header", children=[
            html.H2(HEADLINES[qid][toggle.value], id=f"title-{qid}", className="chart-title",
                    title=f"{qid}: {QUESTIONS[qid]}{note}"),
            toggle,
        ]),
        dcc.Graph(id=graph_id, className="dash-graph", config=config or GRAPH_CONFIG, responsive=True),
    ])


filter_bar = html.Div(className="filter-bar", children=[
    _dropdown("Market", "filter-market", MARKETS, "All markets"),
    _dropdown("Order year", "filter-year", [{"label": str(y), "value": y} for y in _YEARS], "All years"),
    _dropdown("Customer segment", "filter-segment", ["Consumer", "Corporate", "Home Office"], "All segments"),
    _dropdown("Shipping mode", "filter-shipping", SHIPPING_MODES, "All shipping modes"),
    _dropdown("Product category", "filter-category", list(_CATEGORIES), "All categories"),
    dcc.Checklist(id="check-exclude-fraud", className="check-fraud",
                  options=[{"label": "Without cancelled / fraud", "value": "exclude"}], value=["exclude"]),
    html.Button("Reset", id="btn-reset", n_clicks=0, className="btn", title="Reset all filters, selections and views"),
])

layout = html.Div(id="dashboard", children=[
    html.Header(className="dash-header", children=[
        html.H1("Where does DataCo make money, lose money and deliver late?"),
        html.Div(className="selection", children=[
            html.Div(id="breadcrumb-chips", className="breadcrumb-chips"),
            html.Button("Clear", id="btn-clear-selection", n_clicks=0, className="btn",
                        title="Clear the selections made in the charts"),
        ]),
    ]),
    filter_bar,
    html.Div(className="kpi-row", children=[
        _kpi("Net revenue", "kpi-revenue", "kpi-revenue-sub", "Sales after discounts"),
        _kpi("Profit margin", "kpi-margin", "kpi-margin-sub", "Profit / net revenue"),
        _kpi("Orders", "kpi-orders", "kpi-orders-sub", "An order has one or more order lines (products)"),
        _kpi("Late deliveries", "kpi-late", "kpi-late-sub", "Share of the shipped order lines", "kpi-bad"),
        _kpi("Cancelled / suspected fraud", "kpi-fraud", "kpi-fraud-sub", "Share of all order lines"),
    ]),
    html.Main(className="chart-grid", children=[
        html.Div(className="grid-row", children=[
            _card("Q1", "chart-world-map",
                  _toggle("radio-map-metric", [("Revenue", "revenue"), ("Margin", "margin")], "revenue"),
                  MAP_CONFIG, grow=57,
                  note="\nWhite: no orders. Too small for the map: Singapore, Barbados, Hong Kong, Bahrain."),
            _card("Q2", "chart-monthly-trend",
                  _toggle("radio-trend-view", [("Total", "total"), ("By market", "market")], "total"), grow=43),
        ]),
        html.Div(className="grid-row", children=[
            _card("Q3", "chart-category-heatmap",
                  _toggle("radio-category-view", [("Revenue", "revenue"), ("Margin", "margin"),
                                                  ("By market", "market")], "revenue"), grow=36),
            _card("Q4", "chart-discount-scatter",
                  _toggle("radio-discount-view", [("Losses", "loss"), ("Profit", "profit")], "loss"), grow=32),
            _card("Q5", "chart-delivery-rate",
                  _toggle("radio-delivery-group", [("Mode", "mode"), ("Region", "region"), ("Days", "days")], "mode"),
                  grow=32),
        ]),
    ]),
    # The data source stays visible at every screen size.
    html.Footer(className="dash-footer", children=[
        html.Span(f"Data: DataCo Smart Supply Chain (Constante et al. 2019, Kaggle, CC0) · {_FACTS}"),
        html.Span("M. S. Bashir & M. F. Rehman · TU Wien"),
    ]),
    dcc.Store(id="store-selection", data=None),
])
