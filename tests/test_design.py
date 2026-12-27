"""Checks for the design rules and for robustness.

Every number comes from the data, every mark
has the number of order lines in its tooltip, colours keep one meaning, no "NaN" or
crash appears for any combination of filters, and nothing is fetched from the internet.
"""
import itertools
import json
import re
from pathlib import Path

import plotly.io as pio
import pytest

from app import callbacks as cb
from app import theme
from app.filters import EMPTY_SELECTION

ROOT = Path(__file__).resolve().parent.parent
FIGURE_SLICE = slice(len(cb.KPI_IDS) + 1, len(cb.KPI_IDS) + 6)          # the five headlines follow


# (map, delivery, category), selection, trend, discount: together these show every view of every card
VIEWS = [("revenue", "mode", "revenue", "total", "loss"), ("margin", "region", "margin", "market", "profit"),
         ("margin", "days", "market", "market", "profit")]


def _all_figs(view, sidebar=([], [], [], [], []), selection=None, exclude=("exclude",)):
    out = cb.update_dashboard(*sidebar, list(exclude), *view[:3], selection, *view[3:])
    return out, _figs(out)


def _figs(out):
    return [json.loads(pio.to_json(f)) for f in out[FIGURE_SLICE]]


# --- 1. Every mark that shows data says how many order lines are behind it ----------

@pytest.mark.parametrize("map_metric,group,heat", [("revenue", "mode", "revenue"), ("margin", "region", "market")])
def test_every_data_tooltip_shows_the_line_count(map_metric, group, heat):
    out = cb.update_dashboard([], [], [], [], [], ["exclude"], map_metric, group, heat, None)
    for fig in _figs(out):
        for trace in fig["data"]:
            tpl = trace.get("hovertemplate")
            if tpl is None or trace.get("hoverinfo") == "skip":
                continue
            assert re.search(r"lines", tpl, re.I), f"{trace.get('type')} tooltip without n: {tpl[:80]}"


# --- 2. No crash and no 'NaN' for any combination of filters, toggles and selections ----

SIDEBARS = [
    ([], [], [], [], []),
    (["Africa"], [2015], [], [], []),                 # Africa had no orders in 2015 -> empty
    (["Europe"], [2017], ["Corporate"], ["Same Day"], ["Cameras"]),
    ([], [2018], [], [], []),
]
SELECTIONS = [
    None,
    {**EMPTY_SELECTION, "country": "AUT"},
    {**EMPTY_SELECTION, "months": ["2016-02", "2016-02"], "category": "Golf Balls"},
    {**EMPTY_SELECTION, "region": "East of USA", "country": "FRA"},   # impossible together
]


@pytest.mark.parametrize("sidebar,selection,exclude", list(itertools.product(SIDEBARS, SELECTIONS, [True, False])))
def test_no_crash_and_no_nan_anywhere(sidebar, selection, exclude):
    for view in VIEWS:
        out, _ = _all_figs(view, sidebar, selection, ["exclude"] if exclude else [])
        kpi_text = " ".join(str(x) for x in out[:len(cb.KPI_IDS)])
        assert "nan" not in kpi_text.lower()
        for fig in _figs(out):
            texts = [a.get("text", "") for a in fig["layout"].get("annotations", [])]
            for trace in fig["data"]:
                for key in ("text", "customdata"):
                    texts.append(json.dumps(trace.get(key)))
            joined = " ".join(texts)
            assert "NaN" not in joined and "nan%" not in joined.lower(), joined[:200]


def test_empty_views_say_no_matching_records():
    out = cb.update_dashboard(["Africa"], [2015], [], [], [], ["exclude"], "revenue", "mode", "revenue", None)
    for fig in _figs(out):
        texts = " ".join(a.get("text", "") for a in fig["layout"].get("annotations", []))
        assert "No matching records" in texts and "'Reset'" in texts
        note = fig["layout"]["annotations"][0]             # centred in the card, whatever was drawn before
        assert (note["x"], note["y"], note["xref"], note["yref"]) == (0.5, 0.5, "paper", "paper")


# --- 3. Colour rules ------------------------------------------------------------------

def _colours(node, found=None):
    """Every hex colour used by the marks of a figure (traces and their colour scales)."""
    found = set() if found is None else found
    if isinstance(node, dict):
        for v in node.values():
            _colours(v, found)
    elif isinstance(node, list):
        for v in node:
            _colours(v, found)
    elif isinstance(node, str):
        found.update(c.upper() for c in re.findall(r"#[0-9A-Fa-f]{6}", node))
    return found


def _is_grey(c):
    r, g, b = (int(c[i:i + 2], 16) / 255 for i in (1, 3, 5))
    return max(r, g, b) < 0.35 or max(r, g, b) - min(r, g, b) < 0.2       # near-black ink or a grey


ALLOWED = {
    "blue": {c.upper() for c in [*theme.BLUES, theme.AMOUNT, theme.AMOUNT_LIGHT]},
    "red": {theme.BAD, theme.BAD_LIGHT},
    "puor": {c.upper() for c in theme.PUOR5},
}


@pytest.mark.parametrize("view", VIEWS)
def test_each_view_only_uses_the_hue_that_carries_its_meaning(view):
    """Blue = money, red = late / loss, orange-purple = margin vs. average. No other hue exists."""
    world, delivery, trend, category, discount = _all_figs(view)[1]
    expected = [(world, "puor" if view[0] == "margin" else "blue"), (delivery, "red"), (trend, "blue"),
                (category, "blue"), (discount, "red")]
    for fig, meaning in expected:
        extra = {c for c in _colours(fig["data"]) if not _is_grey(c)} - ALLOWED[meaning]
        assert not extra, (meaning, extra)


def test_no_colour_legend_is_needed_for_categories():
    out = cb.update_dashboard([], [], [], [], [], ["exclude"], "revenue", "mode", "revenue", None)
    for fig in _figs(out):
        assert not fig["layout"].get("showlegend")


def _contrast(a, b):
    def lum(c):
        v = [int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        v = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in v]
        return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]
    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def test_text_and_marks_have_enough_contrast():
    for c in (theme.INK, theme.TEXT, theme.MUTED):
        assert _contrast(c, "#FFFFFF") >= 4.5
    for c in (theme.BAD, theme.NEUTRAL, theme.AMOUNT):      # marks, also carry white labels
        assert _contrast(c, "#FFFFFF") >= 4.5


def test_text_in_charts_is_never_smaller_than_10_px():
    for view in VIEWS:
        for fig in _all_figs(view)[1]:
            sizes = [float(x) for x in re.findall(r'"size": ([\d.]+)', json.dumps(
                [fig["layout"].get("annotations"), {k: v for k, v in fig["layout"].items() if "axis" in k}]))]
            assert min(sizes) >= 10


def test_no_pie_3d_or_dual_axis():
    for view in VIEWS:
        for fig in _all_figs(view)[1]:
            assert {t["type"] for t in fig["data"]} <= {"choropleth", "bar", "scatter", "heatmap"}
            assert not any(v.get("overlaying") for k, v in fig["layout"].items() if "axis" in k)


def test_late_red_only_when_clearly_above_average(valid):
    from app.figures.delivery_rate import create_delivery_rate
    regions = create_delivery_rate(valid, "region")
    bars = [t for t in regions.data if t.type == "bar"][0]
    assert theme.BAD not in bars.marker.color          # regions differ by < 5 pp -> none red
    modes = create_delivery_rate(valid, "mode")
    bars = [t for t in modes.data if t.type == "bar"][0]
    assert list(bars.marker.color).count(theme.BAD) == 2   # First Class, Second Class


def test_late_red_does_not_disappear_when_only_the_late_mode_is_left():
    out = cb.update_dashboard([], [], [], ["First Class"], [], ["exclude"], "revenue", "mode", "revenue", None)
    bars = [t for t in _figs(out)[1]["data"] if t["type"] == "bar"][0]
    assert bars["marker"]["color"] == [theme.BAD]


# --- 4. Honest axes: quantity axes start at zero ------------------------------

def test_quantity_axes_start_at_zero(valid):
    from app.figures import create_category_view, create_delivery_rate, create_discount_scatter, create_monthly_trend, create_world_map
    for fig in (create_monthly_trend(valid), create_monthly_trend(valid, view="market"),
                create_discount_scatter(valid), create_discount_scatter(valid, "profit")):
        for ax in fig.select_yaxes():
            assert ax.rangemode == "tozero" or (ax.range is not None and ax.range[0] <= 0)
    for fig in (create_world_map(valid), create_world_map(valid, "margin"), create_category_view(valid),
                create_category_view(valid, "margin"), create_delivery_rate(valid, "days"),
                create_delivery_rate(valid), create_delivery_rate(valid, "region")):
        for ax in fig.select_xaxes():
            assert ax.range[0] <= 0


def test_discount_axis_is_to_scale(valid):
    from app.figures import create_discount_scatter
    trace = create_discount_scatter(valid).data[0]
    assert list(trace.x)[-3:] == pytest.approx([18, 20, 25])       # numbers, not equally spaced labels


# --- 5. Offline: no web address is used at runtime --------------------------------------------

def test_app_code_and_assets_fetch_nothing_from_the_internet():
    from app.layout import MAP_CONFIG
    assert MAP_CONFIG["topojsonURL"] == "assets/topojson/"
    assert (ROOT / "app/assets/topojson/world_110m.json").exists()
    assert list((ROOT / "app/assets/fonts").glob("*.woff2"))
    css = (ROOT / "app/assets/style.css").read_text(encoding="utf-8")
    assert "http" not in css
    main = (ROOT / "app/main.py").read_text(encoding="utf-8")
    assert "serve_locally=True" in main


def test_footer_facts_come_from_the_data(df):
    from app import layout
    assert f"{len(df):,} order lines" in layout._FACTS
    assert f"{df['country_iso3'].nunique()} destination countries" in layout._FACTS


def test_cache_has_no_personal_data_or_store_coordinates(df):
    banned = {"Customer Email", "Customer Password", "Customer Fname", "Customer Lname", "Customer Street",
              "Latitude", "Longitude", "Product Image"}
    lowered = {c.lower() for c in df.columns}
    assert not {b.lower() for b in banned} & lowered
    assert not any("email" in c or "password" in c or "latitude" in c or "longitude" in c for c in lowered)


def test_q5_shows_the_delay_of_late_shipments_not_the_average(valid):
    from app.figures.delivery_rate import delivery_table
    t = delivery_table(valid, "mode").set_index("group")
    # Standard Class: on average on time (3.99 vs 4) but late shipments take 5.5 days.
    assert abs(t.loc["Standard Class", "actual"] - 4.0) < 0.05
    assert t.loc["Standard Class", "actual_late"] - t.loc["Standard Class", "promised"] > 1.4
    assert t.loc["Second Class", "actual_late"] == pytest.approx(4.5, abs=0.05)


def test_reset_also_resets_the_v5_toggle():
    assert cb.SIDEBAR_DEFAULTS[-1] == "mode" and "radio-delivery-group" in cb.TOGGLE_IDS


def test_trend_line_is_not_drawn_across_months_without_orders(valid):
    from app.figures import create_monthly_trend
    sub = valid[(valid["country_iso3"] == "FRA") & (valid["category_name"] == "Cleats")]
    line = [t for t in create_monthly_trend(sub).data if t.type == "scatter"][0]
    assert line.connectgaps is False and any(v is None or v != v for v in line.y)


def test_finding_q5_numbers(valid):
    from app.figures.delivery_rate import delivery_table
    modes = delivery_table(valid, "mode")["late_rate"]
    regions = delivery_table(valid, "region")["late_rate"]
    assert modes.min() == pytest.approx(0.40, abs=0.01) and modes.max() == 1.0
    assert regions.min() > 0.515 and regions.max() < 0.605


# --- 6. Multiple comparisons: the findings are not a lucky pattern ---------------------

@pytest.mark.parametrize("half", [0, 1])
def test_findings_hold_in_both_random_halves_of_the_orders(valid, half):
    """Confirmatory check: split the orders at random and test every finding in each half."""
    import numpy as np
    orders = valid["order_id"].unique()
    in_a = set(np.random.default_rng(2026).permutation(orders)[: len(orders) // 2])
    d = valid[valid["order_id"].isin(in_a) == (half == 0)]
    c = d.groupby("country_en", observed=True)["net_revenue"].sum()
    assert set(c.nlargest(4).index) == {"United States", "France", "Mexico", "Germany"}
    cat = d.groupby("category_name", observed=True)[["net_revenue", "profit"]].sum()
    assert cat["net_revenue"].nlargest(8).sum() / cat["net_revenue"].sum() == pytest.approx(0.85, abs=0.015)
    assert (cat.loc[cat["net_revenue"].nlargest(8).index, "profit"] > 0).all()
    assert abs(d["discount_rate"].corr(d["profit_ratio"])) < 0.02
    late = d.groupby("shipping_mode", observed=True)["is_late"].mean()
    assert late["First Class"] == 1.0 and late["Second Class"] == pytest.approx(0.80, abs=0.02)
    regions = d.groupby("order_region", observed=True)["is_late"].agg(["mean", "size"])
    big = regions[regions["size"] >= 1000]["mean"]
    assert big.max() - big.min() < 0.1


# --- 7. Simple cards: one chart, one message -----------------------------------------------------------

@pytest.mark.parametrize("view", VIEWS)
def test_little_text_in_every_chart(view):
    """Panel title + at most two short notes; only the heatmap prints a number in every cell."""
    for i, fig in enumerate(_all_figs(view)[1]):
        if i == 3 and view[2] == "market":
            continue
        texts = [a["text"] for a in fig["layout"].get("annotations", [])]
        assert len(texts) <= 3 and sum(len(t) for t in texts) <= 100, texts


def test_every_view_has_a_short_headline():
    from app import layout  # noqa: F401  (creates the toggles)
    from app.findings import HEADLINES, QUESTIONS
    assert HEADLINES.keys() == QUESTIONS.keys()
    for views in HEADLINES.values():
        assert all(len(h) <= 45 for h in views.values())


def test_headline_is_a_finding_only_for_the_full_data_and_arrives_with_its_chart():
    from app.findings import HEADLINES, QUESTIONS

    def titles(*args, **kw):
        return list(_all_figs(*args, **kw)[0][-5:])          # same callback as the charts
    for view in VIEWS:
        keys = dict(zip(("Q1", "Q5", "Q3", "Q2", "Q4"), view))
        assert titles(view) == [HEADLINES[q][keys[q]] for q in QUESTIONS]
    questions = list(QUESTIONS.values())
    assert titles(VIEWS[0], (["Europe"], [], [], [], [])) == questions
    assert titles(VIEWS[0], exclude=()) == questions
    assert titles(VIEWS[0], selection={**EMPTY_SELECTION, "country": "FRA"}) == questions


def test_headline_facts(valid):
    """The headlines that no other test covers."""
    from app.figures.category_heatmap import category_totals
    from app.figures.delivery_rate import delivery_table
    from app.figures.world_map import TOP_COUNTRIES, country_table
    c = country_table(valid).nlargest(TOP_COUNTRIES, "revenue")
    assert c["margin"].between(0.10, 0.15).all()
    assert c["revenue"].iloc[:4].sum() / valid["net_revenue"].sum() == pytest.approx(1 / 3, abs=0.01)
    top = set(category_totals(valid).index)
    for _, market in valid.groupby("market", observed=True):
        assert set(category_totals(market).index) == top
    days = delivery_table(valid, "days")
    delay = days["actual_late"] - days["promised"]
    assert delay.min() == pytest.approx(1, abs=0.05) and delay.max() == pytest.approx(2.5, abs=0.05)
