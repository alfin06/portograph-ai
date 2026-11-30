"""The Telegram command list, in one place: /start and /help print it, and the bot's
command menu (the list Telegram shows when you type /) is built from it. A test checks
that every command the bot answers is listed here, so the help can't fall behind."""
from html import escape

# (command, arguments, what it does, example or "")
GROUPS: list[tuple[str, list[tuple[str, str, str, str]]]] = [
    ("📬 Daily digests", [
        ("digest", "idx|us|crypto", "Today's close digest, built now", "/digest crypto"),
        ("status", "", "Is everything running? Last digests, newest prices, last backup", ""),
    ]),
    ("💼 Your portfolio", [
        ("portfolio", "", "Holdings, profit in rupiah, allocation and warnings", ""),
        ("buy", "SYM QTY PRICE [DATE]", "Record a buy: IDX in lots, US in shares, coins in coins",
         "/buy BBCA 10 7500 · /buy BTC 0.005 1120000000"),
        ("sell", "SYM QTY PRICE [DATE]", "Record a sale", "/sell VOO 1 640.5 2026-11-20"),
        ("div", "SYM AMOUNT [DATE]", "Record a dividend received (cash after tax)", "/div BBCA 31500"),
        ("txns", "[SYM]", "List transactions with their IDs", ""),
        ("deltxn", "ID", "Delete a transaction", ""),
        ("benchmark", "", "Your portfolio vs IHSG, the S&P 500 and a blend", ""),
    ]),
    ("🔎 Prices and research", [
        ("price", "SYM", "Latest close, 52-week range, buy zone and your position", "/price BBRI"),
        ("fund", "SYM", "Fundamentals: P/E, P/B, ROE, dividend yield", ""),
        ("value", "SYM", "Cheap or expensive against its own 5 years", ""),
        ("compare", "SYM SYM [1m|3m|6m|1y|2y|ytd]", "Returns side by side, in IDR and USD", "/compare BTC VOO 1y"),
        ("etf", "SYM", "ETF fees, top holdings, sectors", "/etf QQQM"),
        ("overlap", "ETF ETF", "How much two ETFs hold the same things", "/overlap VOO QQQM"),
        ("sentiment", "[idx|us|crypto]", "Fear & greed score and what drives it", ""),
    ]),
    ("💰 Dividends and calendar", [
        ("dividends", "", "Upcoming ex-dates, cash you'd get, dividends to record", ""),
        ("calendar", "[DAYS]", "Rate decisions, US data, holidays, your ex-dates", "/calendar 30"),
    ]),
    ("👀 Watchlist and buy zones", [
        ("watch", "SYM idx|us|crypto [etf] [hold]", "Start tracking a symbol", "/watch BBNI idx · /watch SOL crypto"),
        ("unwatch", "SYM", "Stop tracking a symbol", ""),
        ("zone", "SYM LOW HIGH [note]", "Get a digest line when the price closes in this range",
         "/zone BBCA 5500 5950"),
        ("zones", "", "List your buy zones", ""),
        ("delzone", "ID", "Delete a buy zone", ""),
    ]),
    ("🧮 Screens", [
        ("screens", "", "Saved screens and the fields rules can use", ""),
        ("screen", "NAME|RULE", "Run a screen now", "/screen roe > 15 and pb < 2"),
        ("addscreen", "NAME [idx|us|crypto] RULE", "Save a screen; matches show in the digest",
         "/addscreen cheap_banks idx pb < 1.5"),
        ("delscreen", "NAME", "Delete a screen", ""),
    ]),
    ("📐 Position size", [
        ("capital", "AMOUNT", "Set your capital for sizing", "/capital 150jt"),
        ("size", "SYM ENTRY STOP [RISK%] [MAX%]", "How much to buy so a stop-out loses only your risk %",
         "/size BBCA 7500 7000"),
    ]),
    ("🗄 Old swing-trade tools", [
        ("pending", "", "Old AI trade suggestions waiting for a decision", ""),
        ("portofolio", "", "Old AI swing trades that are active", ""),
        ("reflect", "", "Critic Agent review (paid AI; off unless AI_ENABLED)", ""),
    ]),
]
HELP_ALIASES = ("start", "help")


def commands() -> list[str]:
    return [c for _, rows in GROUPS for c, *_ in rows]


def help_text() -> str:
    """The grouped list, as Telegram HTML."""
    parts = ["<b>🤖 PortoGraph</b>\nTap a command to run it. Arguments in [brackets] are optional."]
    for title, rows in GROUPS:
        lines = [f"<b>{title}</b>"]
        for cmd, args, what, example in rows:
            usage = f"/{cmd}" + (f" <code>{escape(args, quote=False)}</code>" if args else "")
            lines.append(f"{usage}\n  {escape(what, quote=False)}" + (f"\n  <i>e.g. {escape(example, quote=False)}</i>" if example else ""))
        parts.append("\n".join(lines))
    parts.append("<i>Research only, not investment advice. /help shows this list again.</i>")
    return "\n\n".join(parts)


def menu() -> list[tuple[str, str]]:
    """(command, short description) for Telegram's / menu, in group order; the old tools
    are left out of the menu but still work."""
    out = []
    for title, rows in GROUPS:
        if title.startswith("🗄"):
            continue
        for cmd, args, what, _ in rows:
            desc = f"{what} ({args})" if args else what
            out.append((cmd, desc[:256]))
    return [("help", "All commands, grouped, with examples")] + out
