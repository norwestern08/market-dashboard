# Capital flow & market regime dashboard — live data pipeline

A daily, scheduled pipeline that fetches market data, computes a regime
score, sector relative-strength rankings, an RRG, breadth metrics, and a
tactical allocation model, then emails you a report and writes a JSON
file for the dashboard artifact.

## What it does

1. Pulls daily OHLC data for ~46 tickers (equity indices, sector ETFs,
   bonds, credit proxies, commodities, Mag7, theme baskets) via
   `yfinance` (free, no API key).
2. Pulls a ~60-stock breadth proxy basket for % above DMA, A/D line,
   and new highs/lows (see note on breadth below).
3. Computes:
   - Market regime score and bias (1-5 day / 1-4 week)
   - Sector relative strength vs SPY (5d / 20d / 60d)
   - RRG quadrants (Leading / Improving / Weakening / Lagging)
   - Credit spread signals (HYG/TLT, HYG/LQD, JNK/IEF)
   - Dollar & gold/copper regime reads
   - Magnificent 7 leadership table
   - Theme baskets (AI, Industrials, Financials, Energy)
   - Tactical allocation model -> suggested sector weights
4. Writes `output/dashboard_data.json` (full structured data) and
   `output/report.md` (human-readable summary).
5. Emails `report.md` to you via SMTP.
6. Commits the updated JSON back to the repo so the dashboard artifact
   can fetch the latest data from the raw GitHub URL.

## Setup (GitHub Actions — free, no server needed)

1. **Create a new GitHub repo** (private is fine) and push this folder
   to it.

2. **Add repo secrets** (Settings → Secrets and variables → Actions →
   New repository secret):

   | Secret | Example value | Notes |
   |---|---|---|
   | `SMTP_HOST` | `smtp.gmail.com` | or your provider's SMTP host |
   | `SMTP_PORT` | `587` | standard TLS port |
   | `SMTP_USER` | `youraddress@gmail.com` | sending account |
   | `SMTP_PASSWORD` | `xxxx xxxx xxxx xxxx` | **app password**, not your real password |
   | `REPORT_TO` | `youraddress@gmail.com` | where the report goes (comma-separate multiple) |

   **Gmail users:** enable 2-Step Verification, then create an
   "App password" at myaccount.google.com/apppasswords — use that as
   `SMTP_PASSWORD`. Other providers (Outlook, Fastmail, etc.) have
   equivalent app-password mechanisms.

3. **The workflow runs automatically** at 21:30 UTC (4:30pm ET) on
   weekdays — see `.github/workflows/daily_dashboard.yml`. Adjust the
   cron schedule if you're in a different timezone.

4. **Test it manually**: go to the Actions tab → "Daily market dashboard"
   → "Run workflow" to trigger it on demand without waiting for the
   schedule.

## Tuning the allocation model

Edit `config.py`:

```python
ALLOCATION_WEIGHTS = {
    "relative_strength": 0.40,
    "breadth": 0.25,
    "macro_tailwind": 0.20,
    "momentum": 0.15,
}
```

These must sum to 1.0 (`validate_weights()` will raise if not). Increase
`relative_strength` to lean more momentum/trend-following, increase
`macro_tailwind` to lean more on the credit/dollar/bonds regime read,
etc.

Other tunable knobs in `config.py`:
- `MIN_CASH_WEIGHT` — floor on cash allocation (default 10%)
- `MAX_SECTOR_WEIGHT` — cap on any single sector (default 35%)
- `TOP_N_SECTORS` — how many sectors receive an allocation (default 4)
- `RS_WINDOWS`, `RRG_RS_WINDOW`, `RRG_MOMENTUM_WINDOW` — lookback periods

## Important caveats

**Breadth is a proxy, not official NYSE/S&P breadth.** True breadth
(% of all 500 S&P constituents above their DMA, full A/D line, NYSE
new highs/lows) requires a paid data feed. This pipeline uses a ~60-name
representative basket (`breadth.py: BREADTH_UNIVERSE`) spanning all 11
sectors as a free directional proxy. It will correctly identify
broad expansions/contractions but won't match official figures exactly.
If you get access to a breadth data feed later, swap the universe list
and everything else updates automatically.

**TradingView data is not used.** TradingView doesn't offer a public API
for pulling arbitrary OHLCV data into external scripts — your
subscription covers their charting UI/alerts, not a queryable data feed.
`yfinance` (free, Yahoo Finance) is used instead and covers every ticker
in this spec.

**DXY ticker reliability.** `DX-Y.NYB` sometimes has gaps on Yahoo
Finance. The pipeline automatically falls back to `UUP` (a dollar
bullish ETF) if the primary symbol's data looks unreliable.

## Viewing the dashboard as a webpage (GitHub Pages)

The `site/index.html` file is a standalone webpage that fetches
`output/dashboard_data.json` and renders the full dashboard (decision
box, regime, capital flows, macro, breadth, leadership, allocation).

To get a clickable link:

1. Push this whole folder (including `site/`) to your repo —
   `norwestern08/market-dashboard` (or whatever you name it).
2. In the repo, go to **Settings → Pages**.
3. Under "Build and deployment", set **Source** to "Deploy from a
   branch", branch `main`, folder `/site` (or `/ (root)` if you move
   `index.html` to the repo root — your choice).
4. Save. After a minute or two, GitHub gives you a URL like:

   ```
   https://norwestern08.github.io/market-dashboard/
   ```

   That's your link — bookmark it. It re-fetches the JSON every time
   you load the page, so once the daily workflow has run and committed
   updated data, refreshing the page shows the latest numbers.

5. `site/index.html` has the data URL hardcoded near the top of the
   `<script>` block:

   ```js
   const DATA_URL = 'https://raw.githubusercontent.com/norwestern08/market-dashboard/main/output/dashboard_data.json';
   ```

   Update the username/repo/branch if any of those differ from what
   you actually use.

**Until the pipeline has run at least once**, the page shows a
"No data yet" message with instructions — this is expected on first
deploy.

## Local testing

```bash
pip install -r requirements.txt
python main.py        # writes output/dashboard_data.json and report.md
python send_email.py  # requires SMTP env vars set locally
```

## Files

- `config.py` — ticker universe, lookback windows, allocation weights (edit this to tune)
- `data_fetch.py` — price history fetching via yfinance
- `breadth.py` — breadth proxy basket and metrics
- `analytics.py` — all calculations (regime, RS, RRG, credit, allocation model)
- `main.py` — orchestration, JSON + markdown output
- `send_email.py` — SMTP email sender
- `mock_data.py` — synthetic data generator for testing without network access
- `.github/workflows/daily_dashboard.yml` — scheduled GitHub Actions workflow
- `site/index.html` — standalone dashboard webpage (deploy via GitHub Pages)
