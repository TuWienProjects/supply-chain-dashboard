"""The cleaned data and the numbers quoted on the dashboard ("Key findings") and in the report."""
import numpy as np
import pandas as pd
import pytest

from app.data_loader import ISO3_TO_EN, RAW_CSV, SPANISH_TO_ISO3, preprocess, summary


def test_shape_and_period(df):
    assert len(df) == 180_519
    assert df["order_date"].min() == pd.Timestamp("2015-01-01 00:00")
    assert df["order_date"].max().strftime("%Y-%m") == "2018-01"


def test_every_country_has_iso3_and_english_name(df):
    assert df["country_iso3"].notna().all()
    assert set(SPANISH_TO_ISO3.values()) <= set(ISO3_TO_EN)
    assert df["country_en"].notna().all()
    assert df["order_country"].nunique() == 164


def test_headline_numbers(df):
    s = summary(df)
    assert s["valid_rows"] == 172_765
    assert s["orders"] == 62_897
    assert s["net_revenue"] == pytest.approx(31_644_665, abs=5)
    assert s["margin"] == pytest.approx(0.1203, abs=5e-4)
    assert s["late_rate"] == pytest.approx(0.5729, abs=5e-4)
    assert s["canceled_or_fraud_share"] == pytest.approx(0.0430, abs=5e-4)
    assert s["countries_under_100_lines"] == 68


def test_late_flag_matches_shipping_days(df):
    shipped = df[df["is_shipped"]]
    assert (shipped["is_late"] == (shipped["days_real"] > shipped["days_scheduled"])).all()
    # Cancelled shipments are exactly the cancelled / fraud orders.
    assert ((~df["is_shipped"]) == df["is_canceled_or_fraud"]).all()


@pytest.mark.skipif(not RAW_CSV.exists(), reason="raw CSV not available")
def test_preprocess_uses_net_revenue_after_discount():
    raw = pd.read_csv(RAW_CSV, encoding="latin-1", nrows=2000)
    out = preprocess(raw)
    assert np.allclose(out["net_revenue"], raw["Order Item Total"])
    assert np.allclose(raw["Sales"] - raw["Order Item Discount"], raw["Order Item Total"], atol=0.01)
    assert "Customer Email" not in out.columns and "Customer Password" not in out.columns


# --- The "Key findings" panel must stay true ---------------------------------

def test_finding_v1_revenue_concentration_and_similar_margins(valid):
    c = valid.groupby("country_en", observed=True).agg(rev=("net_revenue", "sum"), p=("profit", "sum"),
                                                       n=("order_id", "size"))
    top4 = c["rev"].nlargest(4)
    assert set(top4.index) == {"United States", "France", "Mexico", "Germany"}
    assert top4.sum() / c["rev"].sum() == pytest.approx(1 / 3, abs=0.02)
    big = c[c["n"] >= 1000]
    margins = big["p"] / big["rev"]
    assert margins.min() > 0.09 and margins.max() < 0.155


def test_finding_v2_break_in_october_2017(valid):
    m = valid.groupby("order_month").agg(rev=("net_revenue", "sum"), lines=("order_id", "size"),
                                         orders=("order_id", "nunique"))
    lpo = m["lines"] / m["orders"]
    assert lpo.loc[:"2017-09"].min() > 2.5
    assert lpo.loc["2017-11":].max() < 1.1
    change = m.loc["2018-01", "rev"] / m.loc[:"2017-09", "rev"].mean() - 1
    assert -0.72 < change < -0.62          # "fell by two thirds"


def test_finding_v3_eight_categories(valid):
    c = valid.groupby("category_name", observed=True)["net_revenue"].sum().sort_values(ascending=False)
    assert len(c) == 50
    assert c.iloc[:8].sum() / c.sum() == pytest.approx(0.85, abs=0.01)


def test_finding_v4_discounts_do_not_explain_losses(valid):
    from app.figures.discount_scatter import discount_stats
    s = discount_stats(valid)
    assert abs(s["r"]) < 0.01
    assert s["loss_share"] == pytest.approx(0.187, abs=0.003)
    assert s["loss_vs_gain"] == pytest.approx(0.49, abs=0.01)
    assert s["levels"]["loss_share"].between(0.17, 0.21).all()   # about 1 in 5 at EVERY level


def test_finding_v5_lateness_by_mode(valid):
    from app.figures.delivery_rate import delivery_table
    t = delivery_table(valid, "mode").set_index("group")
    assert t.loc["First Class", "late_rate"] == 1.0
    assert t.loc["Second Class", "late_rate"] == pytest.approx(0.80, abs=0.01)
    assert t.loc["Second Class", "actual"] == pytest.approx(t.loc["Standard Class", "actual"], abs=0.1)
    regions = delivery_table(valid, "region")
    region_spread = regions["late_rate"].max() - regions["late_rate"].min()    # 52 % .. 60 %
    mode_spread = t["late_rate"].max() - t["late_rate"].min()                  # 40 % .. 100 %
    assert region_spread < 0.1 and mode_spread > 0.5


def test_finding_q3_no_category_loses_money(valid):
    c = valid.groupby("category_name", observed=True).agg(rev=("net_revenue", "sum"), p=("profit", "sum"))
    assert (c["p"] > 0).all()
    margins = c["p"] / c["rev"]
    big = c["rev"].nlargest(8).index
    assert margins[big].between(0.10, 0.13).all()
