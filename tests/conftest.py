"""Shared fixtures. Tests use the data cache (run `python app/data_loader.py` once)."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


@pytest.fixture(scope="session")
def df():
    from app.data_loader import get_data
    return get_data()


@pytest.fixture(scope="session")
def valid(df):
    return df[~df["is_canceled_or_fraud"]]
