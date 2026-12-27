"""Callbacks called directly, as in the Dash testing docs."""
from contextvars import copy_context

import pytest
from dash import no_update
from dash._callback_context import context_value
from dash._utils import AttributeDict

from app import callbacks as cb
from app.filters import EMPTY_SELECTION


def run_selection(trigger: str, **inputs):
    args = dict(map_click=None, trend_click=None, trend_brush=None, heat_click=None, delivery_click=None,
                _clear=0, _reset=0, delivery_group="mode", current=dict(EMPTY_SELECTION))
    args.update(inputs)

    def call():
        context_value.set(AttributeDict(triggered_inputs=[{"prop_id": trigger, "value": None}]))
        return cb.update_selection(*args.values())[0]
    return copy_context().run(call)


def test_map_click_selects_and_toggles_country():
    click = {"points": [{"location": "FRA"}]}
    sel = run_selection("chart-world-map.clickData", map_click=click)
    assert sel["country"] == "FRA"
    sel = run_selection("chart-world-map.clickData", map_click=click, current=sel)
    assert sel["country"] is None


def test_trend_click_and_brush():
    sel = run_selection("chart-monthly-trend.clickData", trend_click={"points": [{"x": "2016-03-01"}]})
    assert sel["months"] == ["2016-03", "2016-03"]
    brush = {"points": [{"x": "2016-05-01"}, {"x": "2016-02-01"}, {"x": "2016-03-01 00:00"}]}
    sel = run_selection("chart-monthly-trend.selectedData", trend_brush=brush)
    assert sel["months"] == ["2016-02", "2016-05"]


def test_heatmap_other_row_is_not_selectable():
    sel = run_selection("chart-category-heatmap.clickData", heat_click={"points": [{"y": "Other"}]})
    assert sel["category"] is None


def test_delivery_click_depends_on_grouping():
    click = {"points": [{"y": "Western Europe"}]}
    sel = run_selection("chart-delivery-rate.clickData", delivery_click=click, delivery_group="region")
    assert sel["region"] == "Western Europe" and sel["mode"] is None


def test_selected_mode_stays_when_q5_switches_between_mode_and_days():
    cur = {**EMPTY_SELECTION, "mode": "First Class"}
    assert run_selection("radio-delivery-group.value", delivery_group="days", current=cur) is no_update
    assert run_selection("radio-delivery-group.value", delivery_group="region", current=cur)["mode"] is None


def test_reset_wins_when_fired_together_with_an_empty_brush():
    args = dict(map_click=None, trend_click=None, trend_brush={"points": []}, heat_click=None, delivery_click=None,
                _clear=0, _reset=1, delivery_group="mode", current={**EMPTY_SELECTION, "region": "East of USA"})

    def call():
        context_value.set(AttributeDict(triggered_inputs=[
            {"prop_id": "chart-monthly-trend.selectedData", "value": {"points": []}},
            {"prop_id": "btn-reset.n_clicks", "value": 1},
        ]))
        return cb.update_selection(*args.values())
    out = copy_context().run(call)
    assert out[0] == EMPTY_SELECTION
    assert list(out[1:]) == cb.SIDEBAR_DEFAULTS          # sidebar + toggles reset in the same callback


def test_clear_button_empties_selection():
    sel = run_selection("btn-clear-selection.n_clicks", current={**EMPTY_SELECTION, "country": "FRA"})
    assert sel == EMPTY_SELECTION


def test_dashboard_update_returns_all_outputs():
    out = cb.update_dashboard([], [], [], [], [], ["exclude"], "revenue", "mode", "revenue", None)
    assert len(out) == len(cb.KPI_IDS) + 1 + 5 + 5
    assert out[0] == "$31.64 M"


def test_dashboard_update_with_selection_and_filters():
    sel = {**EMPTY_SELECTION, "country": "DEU", "months": ["2017-01", "2017-06"]}
    out = cb.update_dashboard(["Europe"], [2017], [], [], [], [], "margin", "region", "margin", sel)
    kpi = dict(zip(cb.KPI_IDS, out))
    assert kpi["kpi-revenue"].startswith("$") and "of all" in kpi["kpi-revenue-sub"]


def test_revenue_share_never_above_100_percent_when_cancelled_included():
    out = cb.update_dashboard([], [], [], [], [], [], "revenue", "mode", "revenue", None)
    kpi = dict(zip(cb.KPI_IDS, out))
    assert kpi["kpi-revenue-sub"].startswith("100.0% of all")


def test_impossible_selection_is_flagged():
    sel = {**EMPTY_SELECTION, "region": "East of USA"}
    out = cb.update_dashboard(["Europe"], [], [], [], [], ["exclude"], "revenue", "region", "revenue", sel)
    chips = out[len(cb.KPI_IDS)]
    assert any("No matching records" in str(c.children) for c in chips)


def test_clicking_a_country_bar_selects_the_country():
    click = {"points": [{"y": "France", "customdata": ["France", 1.0, "12.8%", 5, "FRA"]}]}
    assert run_selection("chart-world-map.clickData", map_click=click)["country"] == "FRA"


def test_grouped_rows_cannot_be_selected():
    from app.figures.delivery_rate import OTHER
    sel = run_selection("chart-delivery-rate.clickData", delivery_click={"points": [{"y": OTHER}]}, delivery_group="region")
    assert sel["region"] is None
    assert run_selection("chart-category-heatmap.clickData", heat_click={"points": [{"y": "Other"}]})["category"] is None


# --- KPI cards: yearly change and trend line --------------------------------------------------
def _kpis(years=(), modes=(), categories=(), markets=(), sel=None):
    out = cb.update_dashboard(list(markets), list(years), [], list(modes), list(categories), ["exclude"],
                              "revenue", "mode", "revenue", sel)
    return dict(zip(cb.KPI_IDS, out))


def test_yearly_change_of_the_kpis():
    k = _kpis()
    assert (cb.YEAR_BEFORE, cb.LAST_YEAR) == (2016, 2017)          # January 2018 alone is not a year
    assert k["kpi-revenue-change"] == "−4.3% in 2017"
    assert k["kpi-margin-change"] == "+0.6 pts in 2017"
    assert k["kpi-orders-change"] == "+4.8% in 2017"
    assert k["kpi-late-change"] == "−0.5 pts in 2017"
    assert k["kpi-fraud-change"] == "+0.2 pts in 2017"


def test_yearly_change_follows_filters_but_not_time_or_tiny_samples():
    assert _kpis(modes=["First Class"])["kpi-revenue-change"] not in ("", _kpis()["kpi-revenue-change"])
    assert _kpis(years=[2017])["kpi-revenue-change"] == ""
    assert _kpis(sel={**EMPTY_SELECTION, "months": ["2017-01", "2017-03"]})["kpi-late-change"] == ""
    assert _kpis(categories=["Golf Bags & Carts"])["kpi-margin-change"] == ""


def test_no_yearly_change_when_a_market_was_not_served_all_year():
    for market in ("LATAM", "Europe", "Pacific Asia", "USCA", "Africa"):
        assert _kpis(markets=[market])["kpi-revenue-change"] == ""


def test_monthly_kpis_add_up_to_the_card(df):
    from app.filters import SidebarFilters, compute_kpis, kpis_by_period
    f = SidebarFilters(markets=["Europe"])
    months, total = kpis_by_period(df, f, EMPTY_SELECTION, "order_month"), compute_kpis(df, f, EMPTY_SELECTION)
    assert months["revenue"].sum() == pytest.approx(total["revenue"])
    assert months["orders"].sum() == total["orders"] and months["lines"].sum() == total["lines"]


def test_trend_line_has_a_zero_baseline_gaps_and_highlights_the_time_filter():
    from urllib.parse import unquote
    from app.sparkline import sparkline
    svg = unquote(sparkline([10.0, 9.0, None, 10.0], [True] * 4))
    assert 'd="M3.0 3.0L41.0 5.0M117.0 3.0"' in svg                # 9 of 10 stays near the top; gap at None
    assert sparkline([None, None], [True, True]) == ""
    full, part = _kpis()["kpi-revenue-trend"].src, _kpis(years=[2017])["kpi-revenue-trend"].src
    assert unquote(part).split("/>")[1] == unquote(full).split("/>")[1]      # the whole line stays visible
    assert unquote(part).split("/>")[2] != unquote(full).split("/>")[2]      # only 2017 is dark
