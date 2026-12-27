"""
filters.py - Filtering and KPI logic, kept free of Dash so it can be unit-tested.

Two kinds of filters exist:
1. Sidebar filters (market, year, segment, shipping mode, category, and the
   switch for cancelled / fraud orders). They apply to every view.
2. Linked selections made by clicking or brushing inside a chart (country on the
   map, month range in the trend, category in the heatmap, shipping mode or region
   in the delivery view). A selection filters every OTHER view and the KPI cards.
   The view where the selection was made keeps showing all its items and only
   highlights the selected one - otherwise clicking a heatmap row would leave a
   single row showing 100 %, which says nothing.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

# Which selection belongs to which view (a view ignores its own selection).
VIEW_SELECTIONS = {
    "map": {"country"},
    "trend": {"months"},
    "heatmap": {"category"},
    "delivery": {"mode", "region"},
    "discount": set(),
}

EMPTY_SELECTION = {"country": None, "months": None, "category": None, "mode": None, "region": None}


@dataclass
class SidebarFilters:
    markets: list = field(default_factory=list)
    years: list = field(default_factory=list)
    segments: list = field(default_factory=list)
    modes: list = field(default_factory=list)
    categories: list = field(default_factory=list)
    exclude_canceled: bool = True


def sidebar_mask(df: pd.DataFrame, f: SidebarFilters) -> np.ndarray:
    """Boolean mask for the sidebar filters."""
    mask = np.ones(len(df), dtype=bool)
    if f.markets:
        mask &= df["market"].isin(f.markets).to_numpy()
    if f.years:
        mask &= df["order_year"].isin([int(y) for y in f.years]).to_numpy()
    if f.segments:
        mask &= df["customer_segment"].isin(f.segments).to_numpy()
    if f.modes:
        mask &= df["shipping_mode"].isin(f.modes).to_numpy()
    if f.categories:
        mask &= df["category_name"].isin(f.categories).to_numpy()
    if f.exclude_canceled:
        mask &= ~df["is_canceled_or_fraud"].to_numpy()
    return mask


def selection_mask(df: pd.DataFrame, selection: dict, ignore: set | None = None) -> np.ndarray:
    """Boolean mask for the linked chart selections, skipping the ones in `ignore`."""
    ignore = ignore or set()
    sel = {**EMPTY_SELECTION, **(selection or {})}
    mask = np.ones(len(df), dtype=bool)
    if sel["country"] and "country" not in ignore:
        mask &= (df["country_iso3"] == sel["country"]).to_numpy()
    if sel["months"] and "months" not in ignore:
        start, end = sel["months"]
        months = df["order_month"].to_numpy()
        mask &= (months >= start) & (months <= end)
    if sel["category"] and "category" not in ignore:
        mask &= (df["category_name"] == sel["category"]).to_numpy()
    if sel["mode"] and "mode" not in ignore:
        mask &= (df["shipping_mode"] == sel["mode"]).to_numpy()
    if sel["region"] and "region" not in ignore:
        mask &= (df["order_region"] == sel["region"]).to_numpy()
    return mask


def data_for_view(df: pd.DataFrame, base_mask: np.ndarray, selection: dict, view: str) -> pd.DataFrame:
    """Rows a given view should show: sidebar filters + all selections except its own."""
    return df[base_mask & selection_mask(df, selection, ignore=VIEW_SELECTIONS[view])]


def compute_kpis(df_all: pd.DataFrame, filters: SidebarFilters, selection: dict) -> dict:
    """Numbers for the five KPI cards.

    Revenue, margin and orders use the filtered lines; the late rate only counts
    lines that were actually shipped. The cancelled / fraud share is computed on
    the same filters but with those lines included (otherwise it would always be
    0 % while they are excluded).
    """
    sel_mask = selection_mask(df_all, selection)
    shown = df_all[sidebar_mask(df_all, filters) & sel_mask]

    including = SidebarFilters(**{**filters.__dict__, "exclude_canceled": False})
    scope = df_all[sidebar_mask(df_all, including) & sel_mask]

    revenue = float(shown["net_revenue"].sum())
    profit = float(shown["profit"].sum())
    shipped = shown[shown["is_shipped"]]
    return {
        "lines": len(shown),
        "revenue": revenue,
        "margin": profit / revenue if revenue > 0 else None,
        "orders": int(shown["order_id"].nunique()),
        "late_rate": float(shipped["is_late"].mean()) if len(shipped) else None,
        "canceled_share": float(scope["is_canceled_or_fraud"].mean()) if len(scope) else None,
        "canceled_lines": int(scope["is_canceled_or_fraud"].sum()),
    }


def kpis_by_period(df_all: pd.DataFrame, filters: SidebarFilters, selection: dict, period: str) -> pd.DataFrame:
    """The five KPIs per `period` ("order_year" or "order_month"), with the same rules as compute_kpis.

    Uses all filters and selections except the time ones: a comparison between years or a trend
    makes no sense if only one year is left.
    """
    no_time = SidebarFilters(**{**filters.__dict__, "years": [], "exclude_canceled": False})
    scope = df_all[sidebar_mask(df_all, no_time) & selection_mask(df_all, selection, ignore={"months"})]
    shown = scope[~scope["is_canceled_or_fraud"]] if filters.exclude_canceled else scope
    g = shown.groupby(period)
    revenue = g["net_revenue"].sum()
    return pd.DataFrame({
        "revenue": revenue,
        "margin": g["profit"].sum() / revenue.where(revenue > 0),
        "orders": g["order_id"].nunique(),
        "late_rate": shown[shown["is_shipped"]].groupby(period)["is_late"].mean(),
        "canceled_share": scope.groupby(period)["is_canceled_or_fraud"].mean(),
        "lines": g.size(),
    })
