"""Free public crypto feeds, no account or key needed:
- Indodax's public ticker (https://indodax.com/api/ticker/btcidr): the rupiah price you
  trade at, right now.
- alternative.me's Crypto Fear & Greed Index (https://api.alternative.me/fng/): a daily
  0-100 crypto mood score built from volatility, momentum, social media and Bitcoin dominance.
Both are read with a plain client name; nothing about you is sent."""
import logging
from datetime import datetime, timezone

import pandas as pd

log = logging.getLogger(__name__)

HEADERS = {"User-Agent": "PortoGraph/1.0 (personal research app)"}
TIMEOUT = 15
INDODAX_TICKER = "https://indodax.com/api/ticker/{pair}"
FNG_URL = "https://api.alternative.me/fng/"


def _get(url: str, params: dict | None = None):
    import requests
    r = requests.get(url, params=params, headers=HEADERS, timeout=TIMEOUT)
    r.raise_for_status()
    return r.json()


class Indodax:
    name = "indodax"

    def __init__(self, getter=None):
        self._get = getter or _get

    def last_prices(self, symbols: list[str]) -> dict[str, float]:
        """symbol -> last traded price in IDR; symbols Indodax doesn't list are left out."""
        out = {}
        for sym in symbols:
            try:
                data = self._get(INDODAX_TICKER.format(pair=f"{sym.lower()}idr"))
                last = float(data["ticker"]["last"])
                if last > 0:
                    out[sym.upper()] = last
            except Exception as e:   # one coin failing shouldn't hide the others
                log.warning("Indodax price for %s failed: %s", sym, e)
        return out


class FearGreed:
    name = "alternative.me"

    def __init__(self, getter=None):
        self._get = getter or _get

    def history(self, days: int = 400) -> pd.Series:
        """Daily index values (0-100), oldest first, indexed by UTC date."""
        data = self._get(FNG_URL, {"limit": days, "format": "json"})
        rows = {}
        for item in data.get("data", []):
            try:
                day = datetime.fromtimestamp(int(item["timestamp"]), tz=timezone.utc).date()
                v = float(item["value"])
            except (KeyError, ValueError, TypeError):
                continue
            if 0 <= v <= 100:
                rows[pd.Timestamp(day)] = v
        return pd.Series(rows, dtype=float).sort_index()
