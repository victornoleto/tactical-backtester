# Data

Nothing in `data/` is versioned except this file: every series comes from a public source or from your
own Alpaca account, and the scripts below rebuild the whole cache (about 1.2 GB). Most loaders also fetch
what is missing on first use, so you only need the explicit commands to prefetch, refresh, or work offline.

The study froze its data on **2026-11-27**. A fresh download extends the series to today and picks up
catalog changes on Composer, so new runs will differ slightly from the numbers in `reports/`.

## Credentials

Only Alpaca needs an account (free). Copy `.env.example` to `.env` at the repository root (it is git-ignored) and fill in:

```
ALPACA_API_KEY_ID=...
ALPACA_API_SECRET_KEY=...
```

Without it, daily OHLC comes from Yahoo Finance only (fine for most studies), and the 15:45 ET intraday
test (`scripts/robust/near_close.py`) can't be rebuilt. With a plan that lacks the SIP feed, the code falls back
to IEX.

## Sources and commands

Run from the repository root, in this order (each step skips files already cached).

| # | Source | What | Command | Writes |
|---|---|---|---|---|
| 1 | testfol.io | Simulated total-return SPY/QQQ/QLD/TQQQ since 1986 | `uv run python -m scripts.data.testfolio_index sim` | `prices.csv`, `stats_testfolio.csv`, `testfolio_raw.json` |
| 2 | testfol.io | Real ETFs used to check the Composer interpreter | `uv run python -m scripts.data.testfolio_index etf` | `composer/etf_prices.csv` |
| 3 | testfol.io | Long simulated series (bonds, gold, managed futures, sectors, leveraged ETFs, GDE, RSST) | `uv run python -m scripts.data.testfolio` | `testfolio/*.csv` |
| 4 | Composer (public Algolia index) | Public symphony catalog (~2,700 records) | `uv run python -m scripts.data.composer_catalog catalog` | `composer/catalog.json` |
| 5 | — (derived from 4) | Screening candidates, tiers 1 and 2 (rule in `01-full-study.md`, section 5.2) | `uv run python -m scripts.data.composer_catalog candidates` | `composer/candidates.json` |
| 6 | Composer public API | Decision tree of every symphony (~2,700 requests) | `uv run python -m scripts.data.composer_catalog trees` | `composer/<id>_symphony.json` |
| 7 | Alpaca (SIP) + Yahoo Finance | Adjusted daily OHLC: Alpaca from 2016, Yahoo before, rescaled at the splice | `uv run python -m scripts.data.fetch_ohlc symphonies` | `ohlc/<TICKER>.csv`, `ohlc_fails.json` |
| 8 | Alpaca | 15:45 ET price from 15-minute bars | `uv run python -m scripts.data.fetch_intraday` | `intraday/<TICKER>_near_close.csv` |
| 9 | Banco Central do Brasil (SGS) | PTAX (BRL/USD), CDI, IPCA, IMA-B | `uv run python -m scripts.data.bcb` | `bcb/sgs_<code>.csv` |
| 10 | ANBIMA | IMA-B after the BCB stopped republishing it (May 2023), weekly | `uv run python -m scripts.data.anbima` | `anbima/*.csv` |

Fetched automatically on first use (no command needed):

| Source | What | Loaded by | Writes |
|---|---|---|---|
| Composer public API | Official backtest of a symphony (daily curve and weights) | `scripts.composer.composer_manual`, `scripts.composer.composer_screen validate` | `composer/<id>_backtest.json` |
| Yahoo Finance | Unadjusted prices, dividends and splits (whole-share and dividend tests) | `tbt.ohlc.real_panels` | `raw/<TICKER>.csv` |
| Banco Central do Brasil | PTAX for tax in BRL | `tbt.ohlc.load_ptax` | `ptax.csv` |
| FRED | T-bill and Treasury yields (DTB3, DGS2/7/10/30) | `scripts.portfolio.telltale` | `proxy/FRED_*.csv` |
| Yahoo Finance | Vanguard bond funds, managed-futures funds, BTC-USD (proxies before ETF launches) | `scripts.portfolio.core_portfolio`, `scripts.portfolio.telltale` | `proxy/*.csv` |
| Alpaca | Recent daily closes for the daily Blend 4 signal | `scripts.signal.blend4_stress` | `blend4/alpaca_close.csv` |
| — (derived) | Tickers with suspicious jumps | `tbt.ohlc.suspect_tickers` | `ohlc_suspect.json` |

The audit scripts keep their own small cache in `audit/data/` (`REVIEW_ALLOW_NET=1 uv run python -m audit.gaps.fetch_extra`).

## Sizes and time

`ohlc/` ≈ 720 MB and `composer/` ≈ 360 MB dominate. Step 6 and step 7 take the longest (one request per
symphony; ~2,100 tickers in batches of 50). Everything else takes a few minutes. All requests send only
tickers or symphony IDs; nothing about you.

## Tests

`uv run pytest` needs steps 1, 2 and the first symphony's tree and official backtest
(`uv run python -m scripts.composer.composer_manual baeJiuASyGwMZGYRfQmn` fetches them).
