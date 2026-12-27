"""Filtering, linked selections and KPI logic."""
import numpy as np
import pytest

from app.filters import EMPTY_SELECTION, SidebarFilters, compute_kpis, data_for_view, selection_mask, sidebar_mask


def test_default_filters_exclude_only_canceled(df):
    mask = sidebar_mask(df, SidebarFilters())
    assert mask.sum() == (~df["is_canceled_or_fraud"]).sum()
    assert sidebar_mask(df, SidebarFilters(exclude_canceled=False)).all()


def test_sidebar_filters_combine_with_and(df):
    f = SidebarFilters(markets=["Europe"], years=[2016], modes=["First Class"])
    sub = df[sidebar_mask(df, f)]
    assert len(sub) > 0
    assert set(sub["market"]) == {"Europe"} and set(sub["order_year"]) == {2016}
    assert set(sub["shipping_mode"]) == {"First Class"}


def test_month_range_selection_is_inclusive(df):
    sub = df[selection_mask(df, {"months": ["2016-02", "2016-04"]})]
    assert sorted(sub["order_month"].unique()) == ["2016-02", "2016-03", "2016-04"]


def test_view_ignores_its_own_selection(df):
    base = sidebar_mask(df, SidebarFilters())
    sel = {**EMPTY_SELECTION, "category": "Cleats", "country": "FRA"}
    heat = data_for_view(df, base, sel, "heatmap")      # filtered by country, not by category
    assert heat["category_name"].nunique() > 1 and set(heat["country_iso3"]) == {"FRA"}
    mapdf = data_for_view(df, base, sel, "map")         # filtered by category, not by country
    assert mapdf["country_iso3"].nunique() > 1 and set(mapdf["category_name"]) == {"Cleats"}
    disc = data_for_view(df, base, sel, "discount")     # filtered by both
    assert set(disc["country_iso3"]) == {"FRA"} and set(disc["category_name"]) == {"Cleats"}


def test_kpis_full_data(df):
    k = compute_kpis(df, SidebarFilters(), EMPTY_SELECTION)
    assert k["revenue"] == pytest.approx(31_644_665, abs=5)
    assert k["orders"] == 62_897
    assert k["canceled_share"] == pytest.approx(0.043, abs=5e-4)   # not 0 although they are excluded


def test_canceled_share_respects_other_filters(df):
    k = compute_kpis(df, SidebarFilters(markets=["Africa"]), EMPTY_SELECTION)
    africa = df[df["market"] == "Africa"]
    assert k["canceled_share"] == pytest.approx(africa["is_canceled_or_fraud"].mean())


def test_late_rate_ignores_unshipped_lines(df):
    k = compute_kpis(df, SidebarFilters(exclude_canceled=False), EMPTY_SELECTION)
    shipped = df[df["is_shipped"]]
    assert k["late_rate"] == pytest.approx(shipped["is_late"].mean())


def test_empty_result_gives_none_not_crash(df):
    k = compute_kpis(df, SidebarFilters(markets=["Europe"]), {**EMPTY_SELECTION, "region": "South of  USA"})
    assert k["lines"] == 0 and k["margin"] is None and k["late_rate"] is None
