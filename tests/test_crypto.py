"""Crypto: coins on the watchlist in rupiah, the daily digest on the UTC day, the Fear &
Greed mood, Indodax prices, the ledger in coins and the dashboard. No network."""
import sqlite3
from datetime import date, datetime, timezone

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app import commands as c
from app.analytics import crypto
from app.jobs import digest, update_prices
from app.providers.crypto_feeds import FearGreed, Indodax
from app.providers.yahoo import clean_fx
from app.symbols import Instrument, from_yahoo, to_yahoo
from app.web.server import create_app
from app.worker import due_session
from database.db_manager import DBManager
from tests.conftest import SCHEMA_PATH

UTC = timezone.utc


def usd_bars(closes, end="2026-11-28"):
    idx = pd.date_range(end=end, periods=len(closes), freq="D")
    return pd.DataFrame({"Open": closes, "High": closes, "Low": closes, "Close": closes,
                         "Volume": [1.0] * len(closes)}, index=idx)


class FakeYahoo:
    """Coins in USD, USD/IDR flat at 16,000 on weekdays."""
    def __init__(self, closes):
        self.closes = closes

    def get_history(self, instruments, period="1y"):
        return {i.symbol: usd_bars(self.closes[i.symbol]) for i in instruments if i.symbol in self.closes}

    def get_fx(self, pair, period="1y"):
        idx = pd.bdate_range(end="2026-11-27", periods=400)
        return pd.Series(16000.0, index=idx, name="USDIDR")


class FakeFng:
    def history(self, days=400):
        idx = pd.date_range(end="2026-11-28", periods=10, freq="D")
        return pd.Series([50, 45, 40, 30, 25, 20, 15, 12, 11, 10], index=idx, dtype=float)


class FakeIndodax:
    def __init__(self, prices):
        self.prices = prices

    def last_prices(self, symbols):
        return {s: self.prices[s] for s in symbols if s in self.prices}


class Sent:
    def __init__(self):
        self.texts = []

    def send(self, text, parse_mode="HTML"):
        self.texts.append(text)


@pytest.fixture
def cdb(db):
    """The starter coins with 400 days of prices: BTC from 100,000 down to 60,000 USD."""
    closes = {"BTC": [100_000 - 100 * i for i in range(400)], "ETH": [3000.0] * 400, "HYPE": [50.0] * 400}
    update_prices.run(period="max", provider=FakeYahoo(closes), db=db, market="CRYPTO")
    return db


# --- symbols and storage ------------------------------------------------------------------
def test_coin_symbols_on_yahoo():
    assert to_yahoo("BTC", "CRYPTO") == "BTC-USD"
    assert to_yahoo("HYPE", "CRYPTO") == "HYPE32196-USD"
    assert from_yahoo("HYPE32196-USD") == "HYPE" and from_yahoo("BTC-USD") == "BTC-USD".replace("-", ".")


def test_starter_coins_and_old_database_migration(tmp_path):
    path = tmp_path / "old.db"
    with sqlite3.connect(path) as conn:      # the table as it was before coins
        conn.executescript("""
            CREATE TABLE instruments (symbol TEXT PRIMARY KEY,
                market TEXT NOT NULL CHECK(market IN ('IDX', 'US')),
                asset_type TEXT NOT NULL CHECK(asset_type IN ('STOCK', 'ETF')),
                currency TEXT NOT NULL CHECK(currency IN ('IDR', 'USD')),
                is_holding INTEGER NOT NULL DEFAULT 0, active INTEGER NOT NULL DEFAULT 1,
                added_at TEXT NOT NULL DEFAULT (datetime('now')));
            INSERT INTO instruments (symbol, market, asset_type, currency, is_holding) VALUES ('BBCA','IDX','STOCK','IDR',1);
            CREATE TABLE screens (name TEXT PRIMARY KEY, rule TEXT NOT NULL,
                market TEXT CHECK(market IN ('IDX', 'US') OR market IS NULL),
                active INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL DEFAULT (datetime('now')));
            INSERT INTO screens (name, rule) VALUES ('cheap', 'pb < 1');
        """)
    db = DBManager(str(path), SCHEMA_PATH)
    assert db.get_instrument("BBCA")["is_holding"] == 1                 # kept
    assert [i["symbol"] for i in db.get_instruments(market="CRYPTO")] == ["BTC", "ETH", "HYPE"]
    db.save_screen("coin_rsi", "rsi < 30", "CRYPTO")
    assert {"cheap", "coin_rsi"} <= {s["name"] for s in db.get_screens()}
    db.set_instrument_active("HYPE", False)
    DBManager(str(path), SCHEMA_PATH)                                     # reopening doesn't re-add it
    assert "HYPE" not in [i["symbol"] for i in db.get_instruments(market="CRYPTO")]


def test_coins_are_stored_in_rupiah_with_weekend_bars(cdb):
    h = cdb.get_price_history("BTC")
    assert h.index[-1] == pd.Timestamp("2026-11-28")                     # a Saturday
    assert h["Close"].iloc[-1] == pytest.approx((100_000 - 100 * 399) * 16000)   # Friday's rate carried
    assert len(h) == 400


def test_coin_session_is_the_utc_day_that_ended():
    at = datetime(2026, 11, 30, 0, 45, tzinfo=UTC)                       # 07:45 in Jakarta
    assert update_prices.last_closed_session("CRYPTO", at) == date(2026, 11, 29)   # Sunday counts
    assert update_prices.last_closed_session("CRYPTO", datetime(2026, 11, 30, 0, 10, tzinfo=UTC)) == date(2026, 11, 28)
    assert digest.market_today("CRYPTO", at) == date(2026, 11, 29)
    # the worker: due every day, for the UTC day before
    session, when = due_session("CRYPTO", datetime(2026, 11, 29, 1, 0, tzinfo=UTC))
    assert session == date(2026, 11, 28) and when.hour == 7 and when.minute == 45


def test_fx_spikes_and_weekend_rows_are_cleaned():
    s = pd.Series([18243.0, 17708.0, 18375.0, 18300.0],
                  index=pd.to_datetime(["2026-11-26", "2026-11-27", "2026-11-29", "2026-11-30"]))
    out = clean_fx(s)
    assert list(out.index.strftime("%a")) == ["Thu", "Fri", "Mon"]
    assert out["2026-11-27"] == 18243.0                                    # the dip replaced
    real = pd.Series([18000.0, 18100.0, 18500.0, 18600.0], index=pd.bdate_range("2026-11-23", periods=4))
    assert clean_fx(real).equals(real)                                    # a real move is kept


# --- numbers and feeds ----------------------------------------------------------------------
def test_coin_stats(cdb):
    s = {x.symbol: x for x in crypto.coin_stats(cdb, indodax=FakeIndodax({"BTC": 1e9}))}
    btc = s["BTC"]
    assert btc.from_high_pct == pytest.approx((60_100 / 100_000 - 1) * 100, abs=0.1)
    assert btc.indodax == 1e9 and s["ETH"].indodax is None
    assert btc.young and s["ETH"].vol_30d == pytest.approx(0, abs=1e-9)


def test_feeds_parse_public_json():
    ind = Indodax(getter=lambda url, params=None: {"ticker": {"last": "1123000000"}} if "btcidr" in url
                  else (_ for _ in ()).throw(ValueError("not listed")))
    assert ind.last_prices(["BTC", "XYZ"]) == {"BTC": 1_123_000_000.0}
    fg = FearGreed(getter=lambda url, params=None: {"data": [
        {"value": "11", "timestamp": "1795910400"}, {"value": "bad", "timestamp": "1"}, {"value": "12", "timestamp": "1795824000"}]})
    s = fg.history(3)
    assert list(s) == [12.0, 11.0] and s.index.is_monotonic_increasing


def test_mood_from_fear_and_greed(cdb):
    crypto.refresh_mood(cdb, FakeFng())
    m = crypto.mood_from_db(cdb)
    assert m.score == 10 and m.week_ago == 40 and m.label == "Extreme fear"     # 21 Nov


# --- digest, commands, ledger, dashboard -----------------------------------------------------
def test_crypto_digest(cdb):
    sent = Sent()
    r = digest.run("CRYPTO", sent, db=cdb, provider=FakeYahoo({"BTC": [60_000.0] * 5}), mood_provider=FakeFng(),
                   indodax=FakeIndodax({"BTC": 1_000_000_000.0}), session_date=date(2026, 11, 28))
    text = sent.texts[0]
    assert r.status == "sent" and "Crypto day close (UTC) · Sat 28 Nov 2026" in text
    assert "Crypto Fear &amp; Greed <b>10</b>" in text
    assert "960.0jt" in text                                             # 60,000 USD x 16,000 in juta
    assert "Indodax now Rp 1,000,000,000" in text and "below its high" in text
    assert "💼 Portfolio" not in text                                    # no coins held
    assert "only 1.1y of history" in text


def test_watch_and_record_a_coin(cdb):
    out = c.cmd_watch(cdb, ["SOL", "crypto"], provider=FakeYahoo({"SOL": [150.0] * 30}))
    assert "Added <b>SOL</b> (CRYPTO coin, watchlist)" in out
    assert cdb.get_price_history("SOL")["Close"].iloc[-1] == pytest.approx(150 * 16000)
    assert "Usage" in c.cmd_watch(cdb, ["SOL", "crypto", "etf"])
    tid, summary = c.record_transaction(cdb, "BUY", "BTC", "0.005", "1000000000", "2026-11-28", "",
                                        today=date(2026, 11, 28))
    t = cdb.get_transaction(tid)
    assert t["shares"] == 0.005 and t["fx_idr"] == 1.0
    assert t["fee"] == pytest.approx(0.005 * 1e9 * 0.003)                 # default Indodax-style fee
    port = c.cmd_portfolio(cdb)
    assert "BTC" in port and "0.005" in port
    assert c.parse_number("1.005", thousands=False) == 1.005 and c.parse_number("1.005") == 1005
    assert c.parse_number("0.005") == 0.005


def test_price_and_sentiment_for_coins(cdb):
    crypto.refresh_mood(cdb, FakeFng())
    text = c.cmd_price(cdb, ["BTC"], now=datetime(2026, 11, 29, 2, 0, tzinfo=UTC),
                       indodax=FakeIndodax({"BTC": 1_000_000_000.0}))
    assert "From its high" in text and "Indodax now: Rp 1,000,000,000" in text
    assert "Extreme fear" in c.cmd_sentiment(cdb, ["crypto"], mood_provider=FakeFng())


def test_dashboard_shows_coins(cdb):
    client = TestClient(create_app(db=cdb, extra_hosts=["testserver"]))
    r = client.get("/")
    assert r.status_code == 200 and "Crypto (in rupiah)" in r.text
    r = client.get("/stock/BTC")
    assert r.status_code == 200 and "From its high" in r.text and "Valuation vs its own history" not in r.text
