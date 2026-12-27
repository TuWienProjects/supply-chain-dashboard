"""Every view must render for the full data, a small subset, an empty selection and every toggle."""
import json

import plotly.io as pio
import pytest

from app.figures import (create_category_view, create_delivery_rate, create_discount_scatter,
                         create_monthly_trend, create_world_map)
from app.figures.world_map import revenue_classes

CASES = {
    "map_revenue": lambda d: create_world_map(d, "revenue"),
    "map_margin": lambda d: create_world_map(d, "margin", "USA"),
    "trend": lambda d: create_monthly_trend(d, ["2016-01", "2016-06"]),
    "trend_by_market": lambda d: create_monthly_trend(d, ["2016-01", "2016-06"], view="market"),
    "category_revenue": lambda d: create_category_view(d, "revenue", "Cleats"),
    "category_margin": lambda d: create_category_view(d, "margin", "Cleats"),
    "category_by_market": lambda d: create_category_view(d, "market", "Cleats"),
    "discount_loss": create_discount_scatter,
    "discount_profit": lambda d: create_discount_scatter(d, "profit"),
    "delivery_mode": lambda d: create_delivery_rate(d, "mode", "First Class"),
    "delivery_days": lambda d: create_delivery_rate(d, "days", "First Class"),
    "delivery_region": lambda d: create_delivery_rate(d, "region", "Western Europe"),
}


@pytest.mark.parametrize("name", CASES)
@pytest.mark.parametrize("subset", ["all", "one_country", "empty"])
def test_figures_render(valid, name, subset):
    data = {"all": valid, "one_country": valid[valid["country_iso3"] == "AUT"], "empty": valid.iloc[0:0]}[subset]
    fig = CASES[name](data)
    json.loads(pio.to_json(fig))        # must be serialisable for the browser


def test_map_uses_bundled_topojson_names(valid):
    fig = create_world_map(valid, "revenue")
    assert fig.data[0].locations[0].isupper() and len(fig.data[0].locations[0]) == 3


def test_revenue_classes_full_data():
    _, labels = revenue_classes(4_187_763)
    assert labels == ["< 10 k", "10 k–100 k", "100 k–500 k", "500 k–2 M", "> 2 M"]


def test_trend_annotates_break_with_computed_change(valid):
    fig = create_monthly_trend(valid)
    text = " ".join(a.text for a in fig.layout.annotations)
    assert "Oct 2017" in text and "from 3.0 to 1.0 items per order" in text


def test_market_rows_share_one_scale_and_add_up_to_the_total(valid):
    fig = create_monthly_trend(valid, view="market")
    bars = [t for t in fig.data if t.type == "bar"]
    assert len(bars) == 5
    ranges = {tuple(fig.layout["yaxis" + t.yaxis[1:]].range) for t in bars}
    assert len(ranges) == 1 and next(iter(ranges))[0] == 0
    total = [t for t in create_monthly_trend(valid).data if t.type == "scatter"][0]
    assert sum(sum(t.y) for t in bars) == pytest.approx(sum(total.y))


def test_country_bars_match_the_data_and_keep_a_selected_country(valid):
    from app.figures.world_map import country_table
    top = country_table(valid).nlargest(6, "revenue")
    bars = [t for t in create_world_map(valid).data if t.type == "bar"][0]
    assert [c[4] for c in bars.customdata] == list(top["country_iso3"])
    assert list(bars.x) == pytest.approx(list(top["revenue"] / 1e6))
    bars = [t for t in create_world_map(valid, "revenue", "AUT").data if t.type == "bar"][0]
    assert bars.customdata[-1][4] == "AUT" and len(bars.y) == 6


def test_category_rows_cover_all_revenue(valid):
    from app.figures.category_heatmap import category_totals
    t = category_totals(valid)
    assert len(t) == 9 and t.index[-1] == "Other"
    assert t["revenue"].sum() == pytest.approx(valid["net_revenue"].sum())
    assert t["lines"].sum() == len(valid)


def test_q4_shows_how_much_profit_the_losses_cost(valid):
    def note(d):
        gains, losses = d.loc[d["profit"] > 0, "profit"].sum(), -d.loc[d["profit"] < 0, "profit"].sum()
        text = " ".join(a.text for a in create_discount_scatter(d).layout.annotations)
        assert f"cancel out <b>{losses / gains:.0%}".replace("%", " %") in text
        return text
    assert "49 %" in note(valid)
    note(valid[valid["market"] == "Africa"])           # follows the filters


def test_q5_explains_red_and_the_dotted_line(valid):
    text = create_delivery_rate(valid).layout.annotations[0].text
    assert "dotted: all data 57 %" in text and "red: clearly above" in text


def test_small_regions_are_grouped_but_nothing_is_lost(valid):
    from app.figures.delivery_rate import OTHER, delivery_table, group_small_regions
    t = delivery_table(group_small_regions(valid), "region")
    assert len(t) == 9 and t["group"].iloc[-1] == OTHER
    assert t["lines"].sum() == valid["is_shipped"].sum()
    assert "Central Asia" in set(delivery_table(group_small_regions(valid, "Central Asia"), "region")["group"])
