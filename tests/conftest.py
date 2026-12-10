import pytest
from core.config import SCHEMA_PATH
from database.db_manager import DBManager


@pytest.fixture(autouse=True)
def default_dividend_tax(monkeypatch):
    """Tests expect the default 10% IDX dividend tax, whatever this PC's .env says."""
    from app.analytics import dividends as dv
    monkeypatch.setitem(dv.TAX_PCT, "IDR", 10.0)


@pytest.fixture
def db(tmp_path):
    """Fresh database per test; never touches database/portograph.db."""
    return DBManager(db_path=str(tmp_path / "test.db"), schema_path=SCHEMA_PATH)
