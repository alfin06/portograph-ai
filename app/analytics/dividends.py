"""Dividend calendar for what you hold.

  - announced: an upcoming ex-date the company published (Yahoo), with the amount when known
  - expected:  no announcement yet, but the stock or ETF went ex around this time last
               year; the date and amount are last year's, so treat them as a rough guide
  - to record: an ex-date that passed while you held the stock, with no dividend recorded
               since; the cash usually arrives 2-4 weeks later (IDX), then /div records it

To get a dividend you must own the shares at the close of the trading day BEFORE the
ex-date. Amounts are before tax: Indonesia withholds 10% on IDX dividends for individuals
unless they are reinvested in Indonesia (DIVIDEND_TAX_IDX_PCT sets which), and the US withholds 15% on US ETF dividends for Indonesian residents with a W-8BEN form
on file at the broker (30% without one).
"""
from dataclasses import dataclass
from datetime import date, timedelta

from app.analytics import portfolio as pf
from core import config

TAX_PCT = {"IDR": config.DIVIDEND_TAX_IDX_PCT, "USD": 15.0}
LOOKAHEAD_DAYS = 45
RECORD_WINDOW_DAYS = 60       # how long a passed ex-date waits for its /div
MATCH_DAYS = 25               # an announced date this close to last year's replaces the estimate
REFRESH_DAYS = 1


@dataclass
class DividendEvent:
    symbol: str
    market: str
    currency: str
    ex_date: date
    per_share: float | None
    status: str                 # announced | expected | to_record
    shares: float
    basis: str = ""             # e.g. "last year 30 Dec"

    @property
    def gross(self) -> float | None:
        return None if self.per_share is None else self.per_share * self.shares

    @property
    def net(self) -> float | None:
        g = self.gross
        return None if g is None else g * (1 - TAX_PCT.get(self.currency, 0) / 100)

    @property
    def cum_date(self) -> date:
        """Last day to own it: the weekday before the ex-date (holidays not checked)."""
        d = self.ex_date - timedelta(days=1)
        while d.weekday() >= 5:
            d -= timedelta(days=1)
        return d

    @property
    def lots(self) -> float:
        return self.shares / pf.LOT.get(self.market, 1)


# --- refreshing --------------------------------------------------------------------------
def refresh(db, market: str | None = None, provider=None, today: date | None = None,
            force: bool = False) -> list[str]:
    """Fetch dividends for the holdings (in one market, or all) not fetched today.
    Returns the symbols that failed; one failure never stops the others."""
    from app.symbols import Instrument

    today = today or date.today()
    if provider is None:
        from app.providers.yahoo_dividends import YahooDividends
        provider = YahooDividends()
    failed = []
    for i in db.get_instruments(market=market):
        if not i["is_holding"]:
            continue
        last = db.get_setting(f"dividends_fetched:{i['symbol']}")
        if not force and last and (today - date.fromisoformat(last)).days < REFRESH_DAYS:
            continue
        inst = Instrument(i["symbol"], i["market"], i["asset_type"], i["currency"])
        try:
            rows = provider.get(inst.yahoo, today)
        except Exception:
            failed.append(i["symbol"])
            continue
        db.save_dividends(i["symbol"], rows, "yahoo", today.isoformat())
    return failed


# --- reading -----------------------------------------------------------------------------
def _held_on(txns: list[dict], day: date, usdidr) -> float:
    """Shares held at the close before `day` (the ex-date)."""
    before = [t for t in txns if t["date"] < day.isoformat()]
    if not before:
        return 0.0
    p = pf.replay(before, usdidr).get(txns[0]["symbol"])
    return p.shares if p else 0.0


def _recorded_since(txns: list[dict], day: date) -> bool:
    return any(t["kind"] == "DIV" and t["date"] >= day.isoformat() for t in txns)


def calendar(db, today: date | None = None, days: int = LOOKAHEAD_DAYS,
             market: str | None = None) -> dict[str, list[DividendEvent]]:
    """{'upcoming': announced + expected in the next `days`, 'to_record': passed ex-dates
    awaiting a /div}, for holdings only, each sorted by ex-date."""
    today = today or date.today()
    usdidr = db.get_latest_fx("USDIDR")
    port = pf.replay(db.get_transactions(), usdidr)
    insts = {i["symbol"]: i for i in db.get_instruments(active_only=False)}
    upcoming, to_record = [], []
    horizon = today + timedelta(days=days)
    for sym, inst in insts.items():
        if market and inst["market"] != market:
            continue
        txns = db.get_transactions(sym)
        pos = port.get(sym)
        held_now = pos.shares if pos and pos.open else 0.0
        if held_now <= 0 and not txns:
            continue
        rows = db.get_dividends(sym)
        mk = lambda d, amt, status, shares, basis="": DividendEvent(
            sym, inst["market"], inst["currency"], d, amt, status, shares, basis)

        announced = [(date.fromisoformat(r["ex_date"]), r["amount"]) for r in rows
                     if today <= date.fromisoformat(r["ex_date"]) <= horizon]
        if held_now > 0:
            for d, amt in announced:
                upcoming.append(mk(d, amt, "announced", held_now))
            # last year's ex-dates that fall in the window a year on, not yet announced
            for r in rows:
                past = date.fromisoformat(r["ex_date"])
                try:
                    guess = past.replace(year=past.year + 1)
                except ValueError:               # 29 Feb
                    guess = past + timedelta(days=365)
                if not today <= guess <= horizon:
                    continue
                if any(abs((d - guess).days) <= MATCH_DAYS for d, _ in announced):
                    continue
                if any(abs((date.fromisoformat(x["ex_date"]) - guess).days) <= MATCH_DAYS
                       for x in rows if date.fromisoformat(x["ex_date"]) > past + timedelta(days=MATCH_DAYS)
                       and date.fromisoformat(x["ex_date"]) < today):
                    continue                     # this year's payment already happened early
                upcoming.append(mk(guess, r["amount"], "expected", held_now, f"last year {past:%d %b %Y}"))

        # passed ex-dates while you held it, nothing recorded since
        for r in rows:
            d = date.fromisoformat(r["ex_date"])
            if not today - timedelta(days=RECORD_WINDOW_DAYS) <= d < today:
                continue
            shares = _held_on(txns, d, usdidr) if txns else 0.0
            if shares > 0 and not _recorded_since(txns, d):
                to_record.append(mk(d, r["amount"], "to_record", shares))
    upcoming.sort(key=lambda e: (e.ex_date, e.symbol))
    to_record.sort(key=lambda e: (e.ex_date, e.symbol))
    return {"upcoming": upcoming, "to_record": to_record}


def dividend_basis(db, symbol: str, paid: date, amount: float, currency: str = "IDR") -> tuple[float, float]:
    """(shares, dividend per share before tax) behind a dividend payment of `amount`
    (cash after tax) received on `paid`. Uses Yahoo's ex-date just before the payment when
    there is one: the shares held then or now, whichever matches the cash, else the
    shares the cash works out to. Without a Yahoo ex-date: the shares held, and the per
    share amount the cash works out to. (0, 0) when nothing fits."""
    keep = 1 - TAX_PCT.get(currency, 0) / 100
    if amount <= 0 or keep <= 0:
        return 0.0, 0.0
    gross = amount / keep
    usdidr = db.get_latest_fx("USDIDR")
    txns = db.get_transactions(symbol)
    now = pf.replay(txns, usdidr).get(symbol.upper()) if txns else None
    held_now = now.shares if now else 0.0
    exs = [(date.fromisoformat(r["ex_date"]), r["amount"] or 0.0) for r in db.get_dividends(symbol)]
    exs = [(d, a) for d, a in exs if paid - timedelta(days=MATCH_PAY_DAYS) <= d <= paid and a > 0]
    if exs:
        ex, per_share = exs[-1]
        for shares in (_held_on(txns, ex, usdidr) if txns else 0.0, held_now):
            if shares > 0 and abs(gross / shares - per_share) <= per_share * 0.03:
                return shares, gross / shares
        lot = pf.LOT.get((db.get_instrument(symbol) or {}).get("market"), 1)
        shares = max(1, round(gross / per_share / lot)) * lot
        return float(shares), per_share
    shares = (_held_on(txns, paid, usdidr) if txns else 0.0) or held_now
    return (shares, gross / shares) if shares > 0 else (0.0, 0.0)


def received_by_year(db) -> dict[int, dict]:
    """Dividends recorded with /div, grouped by the year the cash arrived, newest year
    first: {year: {"rows": [...oldest first], "months": [{"month", "rows", "total_idr"}],
    "total_idr", "by_symbol": [(sym, idr)]}}. Each row has the shares and per-share
    dividend stored with the payment (0 when unknown).
    US amounts are converted at the USD/IDR rate stored with each payment."""
    out: dict[int, dict] = {}
    for t in db.get_transactions():
        if t["kind"] != "DIV":
            continue
        day = date.fromisoformat(t["date"])
        amount = t["amount"] or 0.0
        idr = amount * (1.0 if (t.get("currency") or "IDR") == "IDR" else (t.get("fx_idr") or 0.0))
        y = out.setdefault(day.year, {"rows": [], "total_idr": 0.0, "by_symbol": {}})
        y["rows"].append({"id": t["id"], "date": day, "symbol": t["symbol"], "currency": t.get("currency") or "IDR",
                          "market": t.get("market") or "IDX", "shares": t["shares"] or 0.0,
                          "per_share": t["price"] or 0.0, "amount": amount, "amount_idr": idr})
        y["total_idr"] += idr
        y["by_symbol"][t["symbol"]] = y["by_symbol"].get(t["symbol"], 0.0) + idr
    for y in out.values():
        y["by_symbol"] = sorted(y["by_symbol"].items(), key=lambda kv: -kv[1])
        months: dict[date, dict] = {}
        for r in y["rows"]:
            m = months.setdefault(r["date"].replace(day=1), {"month": r["date"].replace(day=1), "rows": [], "total_idr": 0.0})
            m["rows"].append(r)
            m["total_idr"] += r["amount_idr"]
        y["months"] = list(months.values())
    return dict(sorted(out.items(), reverse=True))


ESTIMATE_DAYS = 365
PAY_LAG_DAYS = 14             # a recorded payment Yahoo lacks: its ex-date, assumed this much earlier
MATCH_PAY_DAYS = 60           # a Yahoo ex-date this close before a payment is that payment's
SAME_CYCLE_DAYS = (300, 366)  # two ex-dates this far apart are the same dividend a year on


def _payments_per_share(db, sym: str, txns: list[dict], shares_now: float, today: date) -> list[dict]:
    """Per-share dividends for `sym` over the last year: Yahoo's ex-dates, plus recorded
    payments with no Yahoo ex-date just before them (per share = cash before tax / shares
    held then, or held now when the ledger shows none). When a dividend repeats a year on
    (same cycle), only the newer one counts, so a 12-month window never counts it twice."""
    since = today - timedelta(days=ESTIMATE_DAYS)
    yahoo = [(date.fromisoformat(r["ex_date"]), r["amount"] or 0.0) for r in db.get_dividends(sym)]
    out = [{"ex_date": d, "per_share": a, "source": "yahoo"} for d, a in yahoo if since < d <= today]
    ccy = txns[0].get("currency") if txns else "IDR"
    keep = 1 - TAX_PCT.get(ccy or "IDR", 0) / 100
    for t in txns:
        if t["kind"] != "DIV" or not t["amount"]:
            continue
        paid = date.fromisoformat(t["date"])
        if any(paid - timedelta(days=MATCH_PAY_DAYS) <= d <= paid for d, _ in yahoo):
            continue                                        # Yahoo has it already
        ex = paid - timedelta(days=PAY_LAG_DAYS)
        if not since < ex <= today:
            continue
        if t.get("price"):                                  # per share stored with the payment
            out.append({"ex_date": ex, "per_share": t["price"], "source": "recorded"})
            continue
        held = _held_on(txns, paid, db.get_latest_fx("USDIDR")) or shares_now
        if held > 0 and keep > 0:
            out.append({"ex_date": ex, "per_share": t["amount"] / keep / held, "source": "recorded"})
    out.sort(key=lambda r: r["ex_date"])
    newer = [r for r in out if not any(SAME_CYCLE_DAYS[0] <= (o["ex_date"] - r["ex_date"]).days <= SAME_CYCLE_DAYS[1]
                                       for o in out)]
    return newer


def estimate_income(db, today: date | None = None) -> list[dict]:
    """Per holding: a year's dividends if you keep what you hold now. Shares held now x
    dividends per share over the last 12 months (Yahoo, gaps filled from your recorded
    payments), in IDR, and as a % of what you paid (yield on cost). Past payouts, not a
    forecast."""
    today = today or date.today()
    usdidr = db.get_latest_fx("USDIDR") or 0.0
    txns_all = db.get_transactions()
    out = []
    for sym, p in pf.replay(txns_all, usdidr).items():
        if not p.open:
            continue
        txns = [t for t in txns_all if t["symbol"] == sym]
        pays = _payments_per_share(db, sym, txns, p.shares, today)
        per_share = sum(r["per_share"] for r in pays)
        fx = 1.0 if p.currency == "IDR" else usdidr
        gross_idr = per_share * p.shares * fx
        out.append({"symbol": sym, "currency": p.currency, "per_share": per_share, "payments": pays,
                    "filled": any(r["source"] == "recorded" for r in pays), "gross_idr": gross_idr,
                    "net_idr": gross_idr * (1 - TAX_PCT.get(p.currency, 0) / 100),
                    "yield_on_cost": gross_idr / p.cost_idr * 100 if p.cost_idr > 0 else None})
    return sorted(out, key=lambda r: -r["gross_idr"])
