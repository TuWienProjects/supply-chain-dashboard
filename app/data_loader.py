"""
data_loader.py - Reads the raw DataCo CSV once, cleans it and caches a small
cache file that the dashboard loads at start-up.

The cache is a pandas pickle (not Parquet): reading Parquet needs the pyarrow package,
which would add about 70 MB to the .exe. The pickle is written by this script only and
read only by our own app, so the usual "never unpickle untrusted files" warning does not
apply here.

Run directly to rebuild the cache and print the headline numbers:
    python app/data_loader.py

Cleaning decisions:
- Net revenue = "Order Item Total" (after discount). "Sales" is before discount.
- Margin = profit / net revenue.
- CANCELED and SUSPECTED_FRAUD lines still carry revenue in the raw data; they
  are flagged here and excluded from the metrics by default.
- Country names are Spanish; we map them to ISO-3 codes (for the map) and to
  English names (for labels). "Latitude/Longitude" are store locations, so we
  do not use them.
- Personal data (names, e-mail, password, street) is never read.
"""

from __future__ import annotations

import logging
import sys
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

# pandas 3 stores text with pyarrow when it is installed. Force the plain-Python storage,
# so the cache can be read by the .exe, which does not contain pyarrow.
pd.set_option("mode.string_storage", "python")

log = logging.getLogger(__name__)


def get_base_dir() -> Path:
    """Project root - or PyInstaller's temporary unpack folder inside the .exe."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parent.parent


BASE_DIR = get_base_dir()
RAW_CSV = BASE_DIR / "data" / "raw" / "DataCoSupplyChainDataset.csv"
CLEAN_CACHE = BASE_DIR / "data" / "processed" / "clean_data.pkl"

# Spanish country name (as in the CSV) -> ISO-3 code. Covers all 164 countries.
SPANISH_TO_ISO3: dict[str, str] = {
    "Afganistán": "AFG", "Albania": "ALB", "Alemania": "DEU", "Angola": "AGO",
    "Arabia Saudí": "SAU", "Argelia": "DZA", "Argentina": "ARG", "Armenia": "ARM",
    "Australia": "AUS", "Austria": "AUT", "Azerbaiyán": "AZE", "Bangladés": "BGD",
    "Barbados": "BRB", "Baréin": "BHR", "Belice": "BLZ", "Benín": "BEN",
    "Bielorrusia": "BLR", "Bolivia": "BOL", "Bosnia y Herzegovina": "BIH", "Botsuana": "BWA",
    "Brasil": "BRA", "Bulgaria": "BGR", "Burkina Faso": "BFA", "Burundi": "BDI",
    "Bután": "BTN", "Bélgica": "BEL", "Camboya": "KHM", "Camerún": "CMR",
    "Canada": "CAN", "Chad": "TCD", "Chile": "CHL", "China": "CHN",
    "Chipre": "CYP", "Colombia": "COL", "Corea del Sur": "KOR", "Costa Rica": "CRI",
    "Costa de Marfil": "CIV", "Croacia": "HRV", "Cuba": "CUB", "Dinamarca": "DNK",
    "Ecuador": "ECU", "Egipto": "EGY", "El Salvador": "SLV", "Emiratos Árabes Unidos": "ARE",
    "Eritrea": "ERI", "Eslovaquia": "SVK", "Eslovenia": "SVN", "España": "ESP",
    "Estados Unidos": "USA", "Estonia": "EST", "Etiopía": "ETH", "Filipinas": "PHL",
    "Finlandia": "FIN", "Francia": "FRA", "Gabón": "GAB", "Georgia": "GEO",
    "Ghana": "GHA", "Grecia": "GRC", "Guadalupe": "GLP", "Guatemala": "GTM",
    "Guayana Francesa": "GUF", "Guinea": "GIN", "Guinea Ecuatorial": "GNQ", "Guinea-Bissau": "GNB",
    "Guyana": "GUY", "Haití": "HTI", "Honduras": "HND", "Hong Kong": "HKG",
    "Hungría": "HUN", "India": "IND", "Indonesia": "IDN", "Irak": "IRQ",
    "Irlanda": "IRL", "Irán": "IRN", "Israel": "ISR", "Italia": "ITA",
    "Jamaica": "JAM", "Japón": "JPN", "Jordania": "JOR", "Kazajistán": "KAZ",
    "Kenia": "KEN", "Kirguistán": "KGZ", "Kuwait": "KWT", "Laos": "LAO",
    "Lesoto": "LSO", "Liberia": "LBR", "Libia": "LBY", "Lituania": "LTU",
    "Luxemburgo": "LUX", "Líbano": "LBN", "Macedonia": "MKD", "Madagascar": "MDG",
    "Malasia": "MYS", "Mali": "MLI", "Marruecos": "MAR", "Martinica": "MTQ",
    "Mauritania": "MRT", "Moldavia": "MDA", "Mongolia": "MNG", "Montenegro": "MNE",
    "Mozambique": "MOZ", "Myanmar (Birmania)": "MMR", "México": "MEX", "Namibia": "NAM",
    "Nepal": "NPL", "Nicaragua": "NIC", "Nigeria": "NGA", "Noruega": "NOR",
    "Nueva Zelanda": "NZL", "Níger": "NER", "Omán": "OMN", "Pakistán": "PAK",
    "Panamá": "PAN", "Papúa Nueva Guinea": "PNG", "Paraguay": "PRY", "Países Bajos": "NLD",
    "Perú": "PER", "Polonia": "POL", "Portugal": "PRT", "Qatar": "QAT",
    "Reino Unido": "GBR", "República Centroafricana": "CAF", "República Checa": "CZE",
    "República Democrática del Congo": "COD", "República Dominicana": "DOM", "República de Gambia": "GMB",
    "República del Congo": "COG", "Ruanda": "RWA", "Rumania": "ROU", "Rusia": "RUS",
    "Senegal": "SEN", "Serbia": "SRB", "Sierra Leona": "SLE", "Singapur": "SGP",
    "Siria": "SYR", "Somalia": "SOM", "Sri Lanka": "LKA", "Suazilandia": "SWZ",
    "SudAfrica": "ZAF", "Sudán": "SDN", "Sudán del Sur": "SSD", "Suecia": "SWE",
    "Suiza": "CHE", "Surinam": "SUR", "Sáhara Occidental": "ESH", "Tailandia": "THA",
    "Taiwán": "TWN", "Tanzania": "TZA", "Tayikistán": "TJK", "Togo": "TGO",
    "Trinidad y Tobago": "TTO", "Turkmenistán": "TKM", "Turquía": "TUR", "Túnez": "TUN",
    "Ucrania": "UKR", "Uganda": "UGA", "Uruguay": "URY", "Uzbekistán": "UZB",
    "Venezuela": "VEN", "Vietnam": "VNM", "Yemen": "YEM", "Yibuti": "DJI",
    "Zambia": "ZMB", "Zimbabue": "ZWE",
}

# ISO-3 code -> English name, used in tooltips and the selection chips.
ISO3_TO_EN: dict[str, str] = {
    "AFG": "Afghanistan", "ALB": "Albania", "DEU": "Germany", "AGO": "Angola",
    "SAU": "Saudi Arabia", "DZA": "Algeria", "ARG": "Argentina", "ARM": "Armenia",
    "AUS": "Australia", "AUT": "Austria", "AZE": "Azerbaijan", "BGD": "Bangladesh",
    "BRB": "Barbados", "BHR": "Bahrain", "BLZ": "Belize", "BEN": "Benin",
    "BLR": "Belarus", "BOL": "Bolivia", "BIH": "Bosnia and Herzegovina", "BWA": "Botswana",
    "BRA": "Brazil", "BGR": "Bulgaria", "BFA": "Burkina Faso", "BDI": "Burundi",
    "BTN": "Bhutan", "BEL": "Belgium", "KHM": "Cambodia", "CMR": "Cameroon",
    "CAN": "Canada", "TCD": "Chad", "CHL": "Chile", "CHN": "China",
    "CYP": "Cyprus", "COL": "Colombia", "KOR": "South Korea", "CRI": "Costa Rica",
    "CIV": "Côte d'Ivoire", "HRV": "Croatia", "CUB": "Cuba", "DNK": "Denmark",
    "ECU": "Ecuador", "EGY": "Egypt", "SLV": "El Salvador", "ARE": "United Arab Emirates",
    "ERI": "Eritrea", "SVK": "Slovakia", "SVN": "Slovenia", "ESP": "Spain",
    "USA": "United States", "EST": "Estonia", "ETH": "Ethiopia", "PHL": "Philippines",
    "FIN": "Finland", "FRA": "France", "GAB": "Gabon", "GEO": "Georgia",
    "GHA": "Ghana", "GRC": "Greece", "GLP": "Guadeloupe", "GTM": "Guatemala",
    "GUF": "French Guiana", "GIN": "Guinea", "GNQ": "Equatorial Guinea", "GNB": "Guinea-Bissau",
    "GUY": "Guyana", "HTI": "Haiti", "HND": "Honduras", "HKG": "Hong Kong",
    "HUN": "Hungary", "IND": "India", "IDN": "Indonesia", "IRQ": "Iraq",
    "IRL": "Ireland", "IRN": "Iran", "ISR": "Israel", "ITA": "Italy",
    "JAM": "Jamaica", "JPN": "Japan", "JOR": "Jordan", "KAZ": "Kazakhstan",
    "KEN": "Kenya", "KGZ": "Kyrgyzstan", "KWT": "Kuwait", "LAO": "Laos",
    "LSO": "Lesotho", "LBR": "Liberia", "LBY": "Libya", "LTU": "Lithuania",
    "LUX": "Luxembourg", "LBN": "Lebanon", "MKD": "North Macedonia", "MDG": "Madagascar",
    "MYS": "Malaysia", "MLI": "Mali", "MAR": "Morocco", "MTQ": "Martinique",
    "MRT": "Mauritania", "MDA": "Moldova", "MNG": "Mongolia", "MNE": "Montenegro",
    "MOZ": "Mozambique", "MMR": "Myanmar", "MEX": "Mexico", "NAM": "Namibia",
    "NPL": "Nepal", "NIC": "Nicaragua", "NGA": "Nigeria", "NOR": "Norway",
    "NZL": "New Zealand", "NER": "Niger", "OMN": "Oman", "PAK": "Pakistan",
    "PAN": "Panama", "PNG": "Papua New Guinea", "PRY": "Paraguay", "NLD": "Netherlands",
    "PER": "Peru", "POL": "Poland", "PRT": "Portugal", "QAT": "Qatar",
    "GBR": "United Kingdom", "CAF": "Central African Republic", "CZE": "Czech Republic",
    "COD": "DR Congo", "DOM": "Dominican Republic", "GMB": "Gambia",
    "COG": "Republic of the Congo", "RWA": "Rwanda", "ROU": "Romania", "RUS": "Russia",
    "SEN": "Senegal", "SRB": "Serbia", "SLE": "Sierra Leone", "SGP": "Singapore",
    "SYR": "Syria", "SOM": "Somalia", "LKA": "Sri Lanka", "SWZ": "Eswatini",
    "ZAF": "South Africa", "SDN": "Sudan", "SSD": "South Sudan", "SWE": "Sweden",
    "CHE": "Switzerland", "SUR": "Suriname", "ESH": "Western Sahara", "THA": "Thailand",
    "TWN": "Taiwan", "TZA": "Tanzania", "TJK": "Tajikistan", "TGO": "Togo",
    "TTO": "Trinidad and Tobago", "TKM": "Turkmenistan", "TUR": "Turkey", "TUN": "Tunisia",
    "UKR": "Ukraine", "UGA": "Uganda", "URY": "Uruguay", "UZB": "Uzbekistan",
    "VEN": "Venezuela", "VNM": "Vietnam", "YEM": "Yemen", "DJI": "Djibouti",
    "ZMB": "Zambia", "ZWE": "Zimbabwe",
}

# Only the raw columns we actually need (keeps memory low and skips personal data).
_RAW_COLUMNS = [
    "Order Id", "order date (DateOrders)", "Market", "Order Region", "Order Country",
    "Customer Segment", "Category Name", "Shipping Mode",
    "Days for shipping (real)", "Days for shipment (scheduled)", "Delivery Status",
    "Late_delivery_risk", "Order Status", "Type", "Order Item Total",
    "Order Profit Per Order", "Order Item Profit Ratio", "Order Item Discount Rate",
]


def preprocess(raw: pd.DataFrame) -> pd.DataFrame:
    """Turn the raw DataCo table into the tidy table used by the dashboard."""
    df = pd.DataFrame(index=raw.index)

    # Time -----------------------------------------------------------------
    dates = pd.to_datetime(raw["order date (DateOrders)"], format="%m/%d/%Y %H:%M")
    df["order_id"] = raw["Order Id"].astype("int32")
    df["order_date"] = dates
    df["order_year"] = dates.dt.year.astype("int16")
    df["order_month"] = dates.dt.strftime("%Y-%m")           # e.g. "2017-10"
    df["order_quarter"] = dates.dt.to_period("Q").astype(str)  # e.g. "2017Q4"

    # Geography ------------------------------------------------------------
    df["market"] = raw["Market"].astype("category")
    df["order_region"] = raw["Order Region"].str.split().str.join(" ").astype("category")  # "South of  USA " -> "South of USA"
    df["order_country"] = raw["Order Country"].astype("category")
    iso3 = raw["Order Country"].map(SPANISH_TO_ISO3)
    missing = sorted(raw.loc[iso3.isna(), "Order Country"].unique())
    if missing:
        raise ValueError(f"Country names without ISO-3 code: {missing}")
    df["country_iso3"] = iso3.astype("category")
    df["country_en"] = iso3.map(ISO3_TO_EN).astype("category")

    # Product and customer -------------------------------------------------
    df["customer_segment"] = raw["Customer Segment"].astype("category")
    df["category_name"] = raw["Category Name"].astype("category")

    # Delivery -------------------------------------------------------------
    # Late_delivery_risk is 1 exactly when actual days > scheduled days, except for
    # cancelled shipments, which were never delivered (flag = 0 for them).
    df["shipping_mode"] = raw["Shipping Mode"].astype("category")
    df["days_real"] = raw["Days for shipping (real)"].astype("int8")
    df["days_scheduled"] = raw["Days for shipment (scheduled)"].astype("int8")
    df["delivery_status"] = raw["Delivery Status"].astype("category")
    df["is_late"] = raw["Late_delivery_risk"].astype(bool)
    # In this dataset "Shipping canceled" happens exactly for the CANCELED / SUSPECTED_FRAUD
    # orders, so is_shipped only matters when the user includes those orders.
    df["is_shipped"] = raw["Delivery Status"].ne("Shipping canceled")

    # Order status -------------------------------------------------------------
    df["order_status"] = raw["Order Status"].astype("category")
    df["is_canceled_or_fraud"] = raw["Order Status"].isin(["CANCELED", "SUSPECTED_FRAUD"])
    df["payment_type"] = raw["Type"].astype("category")

    # Money (float64 so that sums over 180k rows stay exact to the cent) --------
    df["net_revenue"] = raw["Order Item Total"].astype("float64")
    df["profit"] = raw["Order Profit Per Order"].astype("float64")
    df["profit_ratio"] = raw["Order Item Profit Ratio"].astype("float64")
    df["discount_rate"] = raw["Order Item Discount Rate"].round(2).astype("float64")
    df["is_loss"] = df["profit"] < 0

    return df


def build_cache() -> pd.DataFrame:
    """Read the raw CSV, clean it and write data/processed/clean_data.pkl."""
    if not RAW_CSV.exists():
        raise FileNotFoundError(
            f"Raw dataset not found at {RAW_CSV}. Download DataCoSupplyChainDataset.csv "
            "from Kaggle and put it into data/raw/ (link in the README)."
        )
    log.info("Reading %s ...", RAW_CSV)
    raw = pd.read_csv(RAW_CSV, encoding="latin-1", usecols=_RAW_COLUMNS)
    df = preprocess(raw)
    CLEAN_CACHE.parent.mkdir(parents=True, exist_ok=True)
    df.to_pickle(CLEAN_CACHE)
    log.info("Wrote %s (%.1f MB)", CLEAN_CACHE, CLEAN_CACHE.stat().st_size / 1e6)
    return df


def load_data(force_reload: bool = False) -> pd.DataFrame:
    """Load the cleaned table (from the cache if it exists)."""
    if CLEAN_CACHE.exists() and not force_reload:
        return pd.read_pickle(CLEAN_CACHE)
    return build_cache()


@lru_cache(maxsize=1)
def get_data() -> pd.DataFrame:
    """The table shared by the layout and the callbacks (loaded only once)."""
    return load_data()


def summary(df: pd.DataFrame) -> dict:
    """Headline numbers used to check the pipeline (and quoted in the README)."""
    valid = df[~df["is_canceled_or_fraud"]]
    country_lines = valid.groupby("order_country", observed=True).size()
    return {
        "rows": len(df),
        "valid_rows": len(valid),
        "canceled_or_fraud_share": float(df["is_canceled_or_fraud"].mean()),
        "orders": int(valid["order_id"].nunique()),
        "net_revenue": float(valid["net_revenue"].sum()),
        "profit": float(valid["profit"].sum()),
        "margin": float(valid["profit"].sum() / valid["net_revenue"].sum()),
        "late_rate": float(valid["is_late"].mean()),
        "loss_line_share": float(valid["is_loss"].mean()),
        "countries": int(df["order_country"].nunique()),
        "countries_under_100_lines": int((country_lines < 100).sum()),
        "first_date": str(df["order_date"].min().date()),
        "last_date": str(df["order_date"].max().date()),
    }


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    data = build_cache()
    print("\nHeadline numbers (cancelled / fraud lines excluded):")
    for key, value in summary(data).items():
        if isinstance(value, float) and ("share" in key or "rate" in key or key == "margin"):
            value = f"{value:.2%}"
        elif isinstance(value, float):
            value = f"{value:,.2f}"
        print(f"  {key:28s} {value}")
