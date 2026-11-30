"""Crypto numbers that stocks don't need: how far each coin is below its high, how wild
it has been lately, the price on Indodax now, and the crypto mood score.

Coins are stored in rupiah (Yahoo's USD price at each day's USD/IDR rate), so the high
is the high in rupiah, which is what matters for money you put in from rupiah. Indodax
prices can sit a little above or below that conversion."""
from dataclasses import dataclass

import numpy as np
import pandas as pd

from app.analytics.sentiment import Sentiment

FNG_SYMBOL = "^CFNG"            # Crypto Fear & Greed history, stored with the price bars
VOL_DAYS = 30
DAYS_PER_YEAR = 365
YOUNG_YEARS = 3                 # less history than this gets a note


@dataclass
class CoinStats:
    symbol: str
    close: float                   # IDR, last stored daily close
    date: pd.Timestamp
    high: float                    # highest close stored, IDR
    high_date: pd.Timestamp
    from_high_pct: float           # 0 at the high, negative below it
    vol_30d: float | None          # annualised volatility of daily returns, percent
    years: float                   # history stored
    indodax: float | None = None   # IDR, now

    @property
    def young(self) -> bool:
        return self.years < YOUNG_YEARS


def stats(symbol: str, close: pd.Series) -> CoinStats | None:
    close = close.dropna()
    if close.empty:
        return None
    high_date = close.idxmax()
    rets = close.pct_change().dropna().tail(VOL_DAYS)
    vol = float(rets.std() * np.sqrt(DAYS_PER_YEAR) * 100) if len(rets) >= VOL_DAYS // 2 else None
    return CoinStats(symbol, float(close.iloc[-1]), close.index[-1], float(close.max()), high_date,
                     (float(close.iloc[-1]) / float(close.max()) - 1) * 100, vol,
                     (close.index[-1] - close.index[0]).days / 365.25)


def coin_stats(db, until: pd.Timestamp | None = None, indodax=None) -> list[CoinStats]:
    """For every watched coin. indodax: a provider with last_prices(), or None to skip."""
    out = []
    for inst in db.get_instruments(market="CRYPTO"):
        h = db.get_price_history(inst["symbol"])
        if h.empty:
            continue
        close = h["Close"] if until is None else h["Close"][h.index <= until]
        s = stats(inst["symbol"], close)
        if s is not None:
            out.append(s)
    if indodax is not None and out:
        try:
            now = indodax.last_prices([s.symbol for s in out])
        except Exception:
            now = {}
        for s in out:
            s.indodax = now.get(s.symbol)
    return out


# --- mood -------------------------------------------------------------------------------
def refresh_mood(db, provider=None, days: int = 400) -> int:
    """Store the Crypto Fear & Greed history; returns the rows written."""
    if provider is None:
        from app.providers.crypto_feeds import FearGreed
        provider = FearGreed()
    s = provider.history(days)
    if s.empty:
        return 0
    df = pd.DataFrame({"Open": s, "High": s, "Low": s, "Close": s, "Volume": 0.0})
    return db.upsert_price_bars(FNG_SYMBOL, df)


def mood_from_db(db, until: pd.Timestamp | None = None) -> Sentiment | None:
    h = db.get_price_history(FNG_SYMBOL)
    if h.empty:
        return None
    s = h["Close"] if until is None else h["Close"][h.index <= until]
    if s.empty:
        return None
    week = s[s.index <= s.index[-1] - pd.Timedelta(days=7)]
    return Sentiment("CRYPTO", s.index[-1], float(s.iloc[-1]), float(week.iloc[-1]) if not week.empty else None)
