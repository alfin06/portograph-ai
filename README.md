# PortoGraph AI

A personal market research app for Indonesian stocks (IDX), US stocks and ETFs, and crypto (in rupiah), run from your own PC through a Telegram bot, a daily digest and a local web dashboard. Free data only (Yahoo Finance, Indodax's public prices, alternative.me); no paid AI unless you switch it on. Research only, not investment advice.

Overview
- **Daily digests** for IDX, US and crypto: prices, signals, mood score, buy zones, screens, your portfolio, dividends and market events coming up.
- **Your portfolio**: a ledger of buys, sales and dividends with profit in rupiah, concentration warnings, dividend calendar and a comparison with IHSG and the S&P 500.
- **Research tools**: valuation against a stock's own history, fundamentals, ETF details and overlap, returns in IDR and USD, screens, position sizing.
- **Where**: Telegram commands (list below, or `/help` in the bot) and the dashboard at http://127.0.0.1:8000.

Folder structure
- **app/**: the app (IDX, US stocks and ETFs, crypto)
  - `app/providers/`: data sources (`yahoo*.py` prices, fundamentals, dividends; `crypto_feeds.py` Indodax and Fear & Greed)
  - `app/jobs/`: jobs (`update_prices.py`, `update_fundamentals.py`, `digest.py`)
  - `app/analytics/`: shared numbers (returns, signals, screener, mood, ETF overlap, currency-adjusted returns, valuation bands, buy zones, position sizing, portfolio, dividends, benchmark, crypto) used by the bot, jobs and dashboard
  - `app/commands.py`: logic behind the Telegram commands (testable without Telegram); `app/help.py`: the command list behind `/help` and the bot's menu
  - `app/reference/calendar.json`: rate decisions, data releases and holidays, updated by hand once a year
  - `app/reports/`: message formatting; `app/notify/`: Telegram push
  - `app/worker.py`: scheduler that sends the daily close digests, catches up after sleep, backs up the DB
  - `app/web/`: the web dashboard (FastAPI + Jinja2 + HTMX, charts with TradingView Lightweight Charts, vendored in `app/web/static/vendor`)
  - `app/run.py`: starts and supervises the bot, worker and dashboard (same entry point on your PC and in Docker)
  - `app/symbols.py`: symbol mapping (BBCA -> BBCA.JK, FX pairs)
- **agents/**: Critic Agent behind the old `/reflect` (paid AI, off by default)
- **core/**: config and the Telegram bot ([core/telegram_bot.py](core/telegram_bot.py))
- **data_pipeline/**: technical indicators and the legacy IDX scraper
- **database/**: DB manager and schema ([database/schema.sql](database/schema.sql)); SQLite in WAL mode
- **modules/crypto/**: the old AI crypto swing-trade module (paid AI, off by default; not needed for the crypto digest)
- **tests/**: pytest suite (no network or credentials needed)

Quickstart
1. Create and activate a virtual environment

Windows (PowerShell):

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

2. Install dependencies

```bash
pip install -r requirements.txt
```

3. Copy `.env.example` to `.env` and fill in the Telegram bot token (the Forge AI keys are only for the old, switched-off AI tools). Send `/start` to your bot to get your chat ID; until `TELEGRAM_CHAT_ID` is set every command is off.

4. Run everything **from the project root with `python -m`**:

```bash
python -m pytest                                 # tests
python -m app.jobs.update_prices                 # fetch 2y of prices for the watchlist + USD/IDR
python -m app.jobs.update_prices --period 1mo    # daily refresh
python -m app.run                               # bot + digest worker together (keep running)
```

Web dashboard
- Open **http://127.0.0.1:8000** while PortoGraph is running. Pages:
  - Overview: IDX, US and crypto watchlists, mood, buy zones hit, screen matches, a portfolio summary.
  - Portfolio: holdings, profit in rupiah, allocation, value history, against the market, forms to record trades and dividends.
  - Calendar: this month's rate decisions, data releases, holidays and your ex-dividend dates; the 12-month dividend estimate next to the dividends you received, by month.
  - Stock (click a symbol): candle chart with 50/200-day averages, the valuation band prices (P/B, P/E or yield) and your buy zones drawn on, valuation table, fundamentals (for a coin: its high and volatility), add/delete zones, position-size calculator.
  - Screens (try, save, delete rules), Compare (returns in IDR/USD/own currency with a growth chart), ETFs (profile and overlap), Status.
- Pages read the database only, so they load fast and work while Yahoo is unreachable. "Build/Rebuild from Yahoo" on a stock page and the ETF page are the only parts that call Yahoo.
- Only the PC it runs on can open it. To use it from your phone on home Wi-Fi, set `WEB_HOST=0.0.0.0` and `WEB_PASSWORD` in `.env`; it refuses to listen beyond your PC without a password. `WEB_ENABLED=false` turns it off. On its own: `python -m app.web`.
- Security: forms only accept requests from the dashboard's own pages, other websites can't load or embed it, and wrong passwords lock you out for 15 minutes after 10 tries. Details and limits in [SECURITY.md](SECURITY.md).
- Lock `.env`, the database and logs to your Windows account: `powershell -ExecutionPolicy Bypass -File scripts\windows\lock-down-files.ps1`

Running it on your PC
- `python -m app.run` starts the Telegram bot, the digest worker and the web dashboard as separate processes, restarts any that crashes, and writes `logs/bot.log`, `logs/worker.log`, `logs/web.log`, `logs/run.log`. `--status` shows what's running; `--stop` shuts it down cleanly. It refuses to start a second copy.
- Start automatically at logon, hidden, no admin needed:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\windows\install-autostart.ps1 -StartNow
```

  Remove with `scripts\windows\uninstall-autostart.ps1`.
- Sleep and shutdown: digests only go out while the PC is on. After it wakes or boots, the worker sends a digest it missed if it is under 20 hours late (`CATCHUP_HOURS`), and never sends one twice. The US digest is due around 05:00 WIB, so if the PC sleeps overnight it arrives when you wake it.
- The worker backs up the database every day at 03:15 to `database/backups/` (keeps 14). Make one any time with `python -m app.backup`.
- `/status` in Telegram shows the last digest per market, the newest stored prices and the last backup.

Running it on a Mac
1. Install Python 3.11 (python.org or `brew install python@3.11`) and clone the repo into your home folder. Avoid Desktop, Documents and Downloads: macOS blocks background apps from reading them.
2. With PortoGraph stopped on the old computer, copy its `database` folder and `.env` into the project folder. Don't copy `.venv`.
3. In Terminal, from the project folder:

```bash
python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
bash scripts/mac/install-autostart.sh
```

  This starts it now and at every login, and restarts it after a crash. Check with `.venv/bin/python -m app.run --status`; start it again after `--stop` with `launchctl kickstart gui/$(id -u)/com.portograph.ai`; remove with `bash scripts/mac/uninstall-autostart.sh`.
4. Keep the Mac awake so digests go out on time: in System Settings > Energy, prevent automatic sleeping when the display is off.
5. Run it on one computer at a time: two bots with the same token conflict. On the old Windows PC, run `scripts\windows\uninstall-autostart.ps1`.

Moving to a server later
1. On your PC: `python -m app.backup --out <folder>`, then `scripts\windows\uninstall-autostart.ps1` so two bots don't run at once.
2. On the server (Linux with Docker): clone the repo, copy `.env` next to `docker-compose.yml`, and copy the backup to `data/portograph.db`.
3. Add `WEB_PASSWORD` to `.env` (the container's dashboard won't start without one).
4. `docker compose up -d --build`. Same code, same command (`python -m app.run`); the database, backups and logs live in `data/`. Logs: `docker compose logs -f`.
5. The dashboard is published on the server's own localhost only. Open it through an SSH tunnel: `ssh -L 8000:127.0.0.1:8000 you@server`, then http://127.0.0.1:8000 on your PC.

Daily digests
- The worker sends an **IDX close digest** at 16:30 WIB and a **US close digest** at 17:00 New York time (about 05:00 WIB), Mon-Fri, and a **crypto digest** every day at 07:45 WIB. Change the times with `DIGEST_IDX_TIME` / `DIGEST_US_TIME` / `DIGEST_CRYPTO_TIME`.
- Each digest has a price table (holdings marked •), best/worst movers, signals (±5% day, RSI ≤30 / ≥70, volume ≥2× the 5-day average, new 52-week high/low) and USD/IDR.
- If the closing bar isn't available yet, the worker retries 3 times, 20 minutes apart, then sends a one-line notice (holiday or late feed).
- Preview without sending: `python -m app.jobs.digest --market IDX --dry-run`. On demand from Telegram: `/digest idx` or `/digest us`.
- `python -m app.worker --list` shows the next run times.

Fundamentals and screens
- Ratios come from Yahoo and are refreshed weekly per symbol (the digest fetches any that are older than 7 days, and new symbols right away). Manual refresh: `python -m app.jobs.update_fundamentals --all`.
- Units: ROE, margins, growth and dividend yield in percent (15 = 15%); `der` is a ratio (0.8 = 0.8x). When a company reports in another currency than it trades in (e.g. ITMG reports in USD), P/B is recomputed with USD/IDR because Yahoo's own value is wrong.
- A screen is a rule such as `pe < 12 and pb < 2 and roe > 15`. Rules accept comparisons joined by `and` / `or`; a missing value (banks have no D/E) never matches. Fields: `close chg_1d chg_5d chg_1m rsi vol_surge from_52w_high holding pe forward_pe pb roe roa der div_yield net_margin rev_growth eps_growth market_cap_usd_bn`.
- Every digest lists each screen's matches for that market; symbols that just started matching are marked 🆕. `--dry-run` never consumes the 🆕 markers.
- Starter screens: `value_idx`, `dividend`, `oversold_quality`. Screens only look at symbols on your watchlist, so add candidates with `/watch`.

Market mood (fear & greed)
- Every digest opens with a 0-100 mood score for that market (0 = extreme fear, 100 = extreme greed, CNN's bands), last week's value, and the inputs pushing it most. `/sentiment` shows every input.
- It is our own estimate from free Yahoo data (CNN's index blocks automated access). Each input is ranked against its own past year, flipped where high means fear, then averaged:
  - US: S&P 500 vs its 125-day average, VIX vs its 50-day average, stocks vs Treasuries (SPY-IEF, 20d), high-yield vs Treasuries (HYG-IEF, 20d)
  - IDX: IHSG vs its 125-day average, IHSG 20-day volatility, USD/IDR 20-day change, EIDO vs S&P 500 (20d) as a proxy for foreign appetite for Indonesia
- Per-stock foreign buy/sell is not included: IDX blocks automated access and the API providers that resell it are paid.

ETFs and currency
- `/etf VOO`: expense ratio with its cost in rupiah (per Rp 100 juta a year, and over 10 years vs a zero-fee fund at 7%), AUM, yield, turnover, top 10 holdings and sector mix. Works for any US-listed ETF; profiles are cached for 7 days.
- `/overlap VOO QQQM`: how similar two ETFs are, three ways: daily-return correlation over the last year, sector overlap (whole fund) and top-holdings overlap. Yahoo only lists the top 10 holdings and most issuers block automated holdings downloads, so the holdings figure is a lower bound.
- `/compare BBCA VOO QQQM 1y`: returns in the asset's own currency, in IDR and in USD, plus how much of a US asset's IDR return came from the rupiah moving. Periods: 1m, 3m, 6m, 1y, 2y, ytd. Prices are dividend-adjusted, and every row uses the same end date and currency move so IDX and US rows compare fairly.

Valuation, buy zones and position size
- `/value BBCA`: is the stock cheap or expensive versus **its own** last ~5 years? Daily P/E, P/B and dividend yield are rebuilt from unadjusted closes and the book value, earnings and dividends the company had published at the time (figures count from 90 days after a year end, 45 after a quarter end; reporting-currency figures such as ITMG's USD are converted at that day's USD/IDR). Shows today's rank (% of past days lower), the 10th/median/90th percentile, the prices that match the cheap boundary and the typical level, and the ROE trend, with a warning when ROE is falling (cheap because the business is weaker). Bands are cached for 7 days. Stocks only; for ETFs use `/etf`.
- `/zone BBCA 5500 5950 [note]`: a buy zone. Each digest has a 🎯 section listing stocks that closed inside a zone, or fell through one, and marks 🆕 the first time. `/zones` lists them with the distance from the last close; `/delzone ID` deletes. `/value` suggests a zone from the stock's cheapest quarter.
- `/capital 150jt` then `/size BBCA 5800 5400 [1%] [10%]`: lots to buy so that hitting the stop loses at most the risk % of capital (default 1%), capped at the max position % (default 10%). IDX rounds to lots of 100 shares; US amounts are converted with USD/IDR, with a fractional-share figure when not even one share fits. `now` uses the last close as the entry. Fees and gaps through the stop are not included.
- Numbers accept `5500`, `5,500`, `5.500`, `150jt`, `1.5m`, `2b`.

Portfolio tracking
- Record what you actually bought and sold: `/buy BBCA 10 8950 20/11` (IDX quantity in lots), `/buy VOO 1.5 540.20 2026-11-20 fee=0` (US in shares, fractions OK), `/sell ...` the same way, `/div BBRI 1.25jt` for dividend cash received. The date defaults to today. Without `fee=`, IDX fees are estimated at 0.15% on buys and 0.25% on sells (including the 0.1% sales tax).
- `/portfolio`: value, today's change, unrealised and realised profit and dividends, all in IDR; a per-holding table (quantity, average cost, last close, profit %, weight); allocation by sector and currency; warnings when one stock is over 20% of the portfolio (ETFs excluded) or one sector over 40%.
- Average-cost method, as IDX brokers report it. Cost in IDR uses the USD/IDR rate on each buy day and value uses today's, so for US holdings you also see how much of the IDR profit came from the rupiah.
- `/txns [SYM]` lists transactions with their IDs, `/deltxn ID` deletes one. A sale larger than what you held on that day is refused, and so is deleting a buy that a later sale depends on.
- `/price BBCA`: latest close and daily change, 52-week range, the nearest buy zone and your position.
- The dashboard's Portfolio page shows the same, with positions split into IDX, crypto and US tables that each end in a total, and forms to record trades and dividends; the Overview page shows a one-line summary.
- Stocks already marked as holdings (`hold`) but with no transactions are listed so you can add their buys. Recording trades keeps the holding flag in step.
- Each market digest has a 💼 Portfolio section: total value, how that market's holdings did in the session, the change over the past week (new buys and sales are taken out, so only gains count), unrealised profit, a 📈/📉 line for any holding that moved 5% or more, and concentration warnings, shown once when they appear and again when they clear.
- Each digest also saves the day's portfolio value (one row per date; the US digest updates the same date later). The dashboard's Portfolio page charts value against cost once there are two days of history.

Dividend and market calendar
- `/dividends`: ex-dividend dates for your holdings in the next 45 days, with the cash you'd get for the shares you hold (before and after tax), the last day to own the shares, and ex-dates that passed while you held them with a ready `/div` command to record the cash when it arrives. Also an estimate of the next 12 months' dividends if you keep what you hold: the shares you hold now times each stock's dividends per share over the last 12 months. A dividend Yahoo doesn't list is worked out from the cash you recorded with `/div`, and a dividend that repeats a year on is counted once.
- Dates come from Yahoo: announced IDX ex-dates (with the amount once published) and past payments. With no announcement yet, last year's date and amount are shown as an estimate (`~`). Yahoo has no IDX payment dates; the cash usually arrives 2-4 weeks after the ex-date.
- Tax shown: 10% on IDX dividends, 15% on US ETF dividends with a W-8BEN form at your broker (30% without). IDX dividends you reinvest in Indonesia are tax-free; set `DIVIDEND_TAX_IDX_PCT=0` in `.env` if that's you.
- `/calendar [days]`: rate decisions (Fed, Bank Indonesia), US CPI and jobs reports, IDX and NYSE holidays, and your ex-dividend dates. The macro dates are in `app/reference/calendar.json`, copied from the official schedules (sources are in the file); update it once a year. Bank Indonesia's 2027 dates weren't published yet when it was written. `/calendar` and the digests warn a month before it runs out.
- Each digest lists that market's holdings going ex in the next 7 days, a "went ex today" line with the `/div` command, and macro events in the next 3 days. Dividends are refreshed from Yahoo once a day, for holdings only.
- The dashboard's Calendar page shows the current month's calendar (ex-dividend dates with the cash you'd get and the last day to own the shares), dividends waiting to be recorded with a form for each, and side by side the 12-month estimate and the dividends you received, grouped by month with lots and per-share amounts.

Portfolio vs the market
- `/benchmark`: your returns in rupiah over 1m, 3m, 6m, YTD and 1y next to the IHSG, the S&P 500 (SPY, converted at USD/IDR) and a blend of the two in your current IDX/US split.
- Those period returns are for what you hold now, in today's quantities: hindsight that ignores when you bought, but available from day one.
- Your actual record comes from the value history the digests store, with buys, sales and dividends taken out (a time-weighted return), against the benchmarks over the same dates. It becomes the fairer comparison after a few weeks.
- Holdings and SPY are dividend-adjusted; the IHSG index isn't, which favours your IDX holdings by about the index's dividend yield (2-3% a year). Both index series are already stored for the mood score.
- Friday's US digest has a 📏 line with the month and year; the dashboard's Portfolio page has a chart of the past year and the full table.
- Once you hold coins, Bitcoin joins the benchmarks and the blend at your crypto share.

Crypto
- Bitcoin (BTC), Ethereum (ETH) and Hyperliquid (HYPE) are on the watchlist as a third market, `CRYPTO`, priced in rupiah like on Indodax: Yahoo's USD daily close at that day's USD/IDR rate (Friday's rate over the weekend). Add another coin with `/watch SOL crypto [hold]`; stop one with `/unwatch HYPE`.
- A coin's day is the UTC day (it ends at 07:00 WIB). The **crypto digest** goes out every day, weekends too, at 07:45 WIB (`DIGEST_CRYPTO_TIME`): prices and changes, the Crypto Fear & Greed Index, signals, how far each coin is below its high in rupiah, its 30-day volatility, and the Indodax price at that moment. The portfolio part appears once you hold a coin. With every coin unwatched, no crypto digest is sent.
- `/price BTC` adds the distance from the high, volatility and the Indodax price now; `/sentiment crypto` shows the Fear & Greed score; `/compare BTC VOO 1y`, buy zones and `/addscreen name crypto RULE` work as for stocks (price fields only: coins have no fundamentals, valuation bands or dividends).
- Record Indodax trades in coins and rupiah: `/buy BTC 0.005 1120000000`. In coin amounts a dot is always a decimal point. Without a fee the ledger assumes 0.3% a side, a rough Indodax figure; the fee on your receipt is better.
- Sources, all free with no account: Yahoo (history back to 2014 for BTC, 2017 ETH, Nov 2024 HYPE), Indodax's public ticker and alternative.me's Fear & Greed Index. Hyperliquid's short history is flagged wherever long-run figures appear.

Telegram commands

Send `/help` (or `/start`) for this list in the bot; typing `/` shows a menu. `SYM` is a symbol on your watchlist (BBCA, VOO, BTC); arguments in `[brackets]` are optional. Amounts take `150jt`, `1.5m`, `7.500` (Indonesian thousands) or `0.005` (coins).

📬 Daily digests

| Command | What it does |
|---|---|
| `/digest idx\|us\|crypto` | Today's close digest, built now (e.g. `/digest crypto`) |
| `/status` | Is everything running? Last digests, newest prices, last backup |

💼 Your portfolio

| Command | What it does |
|---|---|
| `/portfolio` | Holdings, profit in rupiah, allocation and concentration warnings |
| `/buy SYM QTY PRICE [DATE]` | Record a buy. IDX in lots, US in shares, coins in coins: `/buy BBCA 10 7500`, `/buy BTC 0.005 1120000000` |
| `/sell SYM QTY PRICE [DATE]` | Record a sale: `/sell VOO 1 640.5 2026-11-20` |
| `/div SYM AMOUNT [DATE]` | Record a dividend received, the cash after tax: `/div BBCA 31500` |
| `/txns [SYM]` · `/deltxn ID` | List transactions with their IDs · delete one |
| `/benchmark` | Your portfolio against IHSG, the S&P 500 (and Bitcoin once you hold coins) |

🔎 Prices and research

| Command | What it does |
|---|---|
| `/price SYM` | Latest close, 52-week range, nearest buy zone, your position; for a coin also its high and the Indodax price now |
| `/fund SYM` | Fundamentals: P/E, P/B, ROE, dividend yield |
| `/value SYM` | Cheap or expensive against its own 5 years (P/B, P/E or yield) |
| `/compare SYM SYM [1m\|3m\|6m\|1y\|2y\|ytd]` | Returns side by side in IDR and USD: `/compare BTC VOO 1y` |
| `/etf SYM` · `/overlap ETF ETF` | ETF fees, holdings, sectors · how much two ETFs hold the same things |
| `/sentiment [idx\|us\|crypto]` | Fear & greed score and what drives it |

💰 Dividends and calendar

| Command | What it does |
|---|---|
| `/dividends` | Upcoming ex-dates with the cash you'd get, and dividends waiting to be recorded |
| `/calendar [DAYS]` | Rate decisions, US data, market holidays and your ex-dates (14 days, or e.g. `/calendar 30`) |

👀 Watchlist and buy zones

| Command | What it does |
|---|---|
| `/watch SYM idx\|us\|crypto [etf] [hold]` | Start tracking a symbol: `/watch BBNI idx`, `/watch SOL crypto` |
| `/unwatch SYM` | Stop tracking it |
| `/zone SYM LOW HIGH [note]` | A digest line when the price closes in this range: `/zone BBCA 5500 5950` |
| `/zones` · `/delzone ID` | List your buy zones · delete one |

🧮 Screens

| Command | What it does |
|---|---|
| `/screens` | Saved screens and the fields rules can use |
| `/screen NAME\|RULE` | Run one now: `/screen roe > 15 and pb < 2` |
| `/addscreen NAME [idx\|us\|crypto] RULE` | Save one; its matches show in the digest: `/addscreen cheap_banks idx pb < 1.5` |
| `/delscreen NAME` | Delete one |

📐 Position size

| Command | What it does |
|---|---|
| `/capital AMOUNT` | Your capital for sizing: `/capital 150jt` |
| `/size SYM ENTRY STOP [RISK%] [MAX%]` | How much to buy so hitting the stop loses only your risk %: `/size BBCA 7500 7000` |

🗄 Old swing-trade tools (kept, not in the menu)

| Command | What it does |
|---|---|
| `/pending` | Old AI trade suggestions waiting for a decision |
| `/portofolio` | Old AI swing trades that are active (note the spelling) |
| `/reflect` | Critic Agent review; paid AI, off unless `AI_ENABLED=true` |

The list lives in `app/help.py`; a test fails if a bot command is missing from it or from this README.

Old AI crypto swing-trade module (paid AI, off by default; the crypto digest doesn't need it):

```bash
python -m modules.crypto.run_daily_scan
python -m modules.crypto.price_watcher
```

Notes
- Paid AI calls are switched off by default. `/reflect` and the crypto screener (`modules/crypto`) are the only parts that call the AI model (Forge / TensorBlock); they refuse to run until you set `AI_ENABLED=true` in `.env` and restart. Everything else (digests, portfolio, dashboard, other commands) uses no AI model.
- Once `TELEGRAM_CHAT_ID` is set, the bot ignores every other chat.

Troubleshooting
- If the bot doesn't connect: check `TELEGRAM_BOT_TOKEN` and that the PC can reach Telegram.
- If the chat ID is missing: start the bot and send it `/start`; it replies with your chat ID.
- Missing dependencies: re-run `pip install -r requirements.txt` with the virtual environment active.

Disclaimer
- For personal research only, not investment advice and not for commercial use. Investing carries risk.
