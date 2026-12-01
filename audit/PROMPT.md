# Audit prompt: tactical-backtester project

You are going to carry out an **independent and skeptical technical audit** of a quantitative
research project, in this repository. The goal is to find **bugs, methodological biases,
optimizations and gaps** that could change the conclusions. Distrust the results: the previous
author (another model) may have made mistakes and tends to confirm its own hypotheses.

## Context
- The investor is **Brazilian**, trades US ETFs through **IBKR** (margin account) and wants swing
  trading strategies with SPY/QQQ and leveraged versions (QLD, TQQQ, SSO, UPRO…) with a hedge
  (bonds, gold, inverses, cash).
- **Execution** considered:
  - **manual**: signal at the close of t, order at the open of t+1;
  - **automated**: signal at 15:45 ET, MOC order at the close of t.
- **Tax**: 15% on the net profit realized in each calendar year, average cost per ticker, **without**
  offsetting losses between years (rule requested by the user). All results are reported pre-tax and
  after tax.
- The project: built a backtest framework (`tbt/`), a **Composer.trade symphony interpreter**
  (`tbt/composer.py`), evaluated ~2,400 public symphonies, ran robustness tests and Monte Carlo and
  wrote a report.

**Read `01-full-study.md` first** (a summary of everything, with numbers and figures) and
`README.md`. Then the code.

## Code map
| File | What it does |
|---|---|
| `tbt/indicators.py` | Indicators (Wilder RSI, SMA/EMA, MACD, Bollinger, Donchian, hysteresis…) |
| `tbt/strategy.py` | Native strategies that return target weights |
| `tbt/engine.py` | Vectorized engine (close only) with `delay` and on_change/daily/threshold rebalancing |
| `tbt/sim.py` | **Share-based simulator**: close/next_open exec, cost, average cost, annual tax, order book, `min_change`, final liquidation with tax |
| `tbt/composer.py` | **Composer interpreter** (if, filter, wt-cash-*, inverse-vol, groups, periodic rebalance) and download via the public API |
| `tbt/ohlc.py` | Alpaca OHLC (2016+) spliced with yfinance (before), cache in `data/ohlc/` |
| `tbt/intraday.py` | "15:45" price from Alpaca 15-minute bars |
| `tbt/metrics.py` | CAGR, Sharpe (rf = 0), Sortino, DD, Ulcer… |
| `tbt/robust.py` | Stationary bootstrap, synthetic markets, block permutation, PSR/DSR, regimes |
| `tbt/optimize.py` | Grid search, IS/OOS split, walk-forward |
| `tbt/report.py`, `tbt/simreport.py` | Charts and HTML |
| `scripts/composer/composer_screen.py` | Screening (eval / validate / report / report_full) |
| `scripts/composer/composer_manual.py` | "QQQ Since Jan 2007" symphony: as is × manual × simplified |
| `scripts/robust/robustness.py` | Robustness battery of the shortlist + "Blend 4" |
| `scripts/robust/near_close.py` | 15:45 signal → MOC test |
| `scripts/composer/oos_decay.py` | Historical Sharpe × post-publication Sharpe on the full universe |
| `tests/` | 31 tests (`uv run pytest -q`) |

**Environment:** Python 3.14, `.venv` created with `uv sync`. Run the code with `uv run python`. Use
`PYTHONIOENCODING=utf-8` when printing accented characters. The data is already cached in `data/`;
**there is no need to download anything**. The `.env` files hold Alpaca credentials: do not read,
print or copy those files.

## What to review

### 1. Correctness (bugs)
Verify each item with code or a minimal test, not just by reading.
- **`tbt/sim.py`:**
  - `next_open` *timing*: is the target of t executed at O[t+1]? And the first and last days?
  - `min_change` logic (is the "last executed target" updated even when `rebalance_to` does not
    trade?);
  - `threshold` mode together with `next_open`;
  - tax payment on the 1st trading day of the year and pro-rata sales;
  - `liquidation_after_tax` formula;
  - "theoretical" tax shown in the pre-tax version;
  - NaN or zero prices;
  - `as_result()`: exposure = 1 − CASH, not leverage; turnover.
- **`tbt/engine.py`:** consistency with `sim.py`; negative weights; `delay`.
- **`tbt/composer.py`** against the real Composer semantics:
  - RSI seed: `ewm(adjust=False)` from the 1st value, and not the simple average of the first n, as
    in classic Wilder;
  - definitions of `max-drawdown`, `standard-deviation-return` (%), `cumulative-return` (%) and
    `moving-average-return`;
  - NaN handling in conditions (NaN → "else" branch; is that what Composer does?);
  - ties in `filter`;
  - synthetic curve of groups (shift of weights);
  - `wt-inverse-vol` (window, returns);
  - periodic rebalancing (is the 1st trading day of the period right?);
  - `rebalance-corridor-width` (band) ignored by the interpreter;
  - unsupported functions (`percentage-price-oscillator*`).
- **`tbt/ohlc.py`:**
  - yfinance × Alpaca splice (scale factor computed on a single day, by the close only);
  - time zone and date of Alpaca's daily bars (risk of a one-day shift);
  - consistency between the dividend adjustments of the two sources;
  - tickers with gaps in their history.
- **`scripts/robust/near_close.py`:**
  - scale of the intraday price (Alpaca 15 min) against the spliced daily close (a comment says that
    the normalization was **not** implemented);
  - 700-bar window (does the RSI warm-up change the signals?);
  - is the chosen bar really the 15:30-15:45 one, including on short trading days?
- **`tbt/robust.py`:**
  - `summarize_synth` uses `bench_cagr * 0.94` as a rough approximation of B&H after tax (correct it
    to a B&H that is really taxed at liquidation);
  - block permutation of **weights** (for trend strategies, p ≈ 0 may be trivial; is the test well
    designed?);
  - DSR using the variance of Sharpes from **different windows** (395 from the screening);
  - bootstrap over the curve **after tax**, which has annual payment steps.
- **Look-ahead bias** at any point (indicators, window choices, candidate selection,
  `first_valid`/warm-up, normalization).

### 2. Methodology and biases
- **Selection bias:**
  - the shortlist and "Blend 4" were chosen looking at 2012+;
  - are the "pre-2012 holdout" and the "OOS after the author's edit" enough?
  - `oos_decay` uses the historical window that **includes** the OOS period: does that distort the
    correlation?
- **Sharpe with rf = 0:** strategies that sit in BIL/SHV or cash are inflated. Redo the main numbers
  with rf = T-bill (for example, BIL's return) and see whether the conclusion changes.
- **Cash** earns 0% in the simulator when the weight is not in any asset.
- **Costs:** a fixed 5 bps. Real spreads of leveraged ETFs and the effect of the closing auction
  versus the opening.
- **Comparison with buy & hold:** B&H uses execution at the close with no cost; is that fair?
- Robustness of the "Blend 4" and "Simple S&P 500" conclusions to the choice of start period.

### 3. Unexplored gaps (high value for a Brazilian investor)
- **30% withholding at source on dividends** of US ETFs for non-residents. The project uses adjusted
  prices with full reinvestment of dividends, so it **overstates** the return, especially of income
  assets (BIL, SHY, TLT, BND). Quantify it.
- **BRL/USD exchange-rate change:** tax is computed in reais, with PTAX on the purchase and sale
  dates. An exchange-rate gain can generate tax even with the asset sitting still.
- **Loss offsetting** between years (Law 14,754/2023), as an alternative scenario.
- **Whole shares** (IBKR's MOC/LOC do not accept fractions) and the swap QQQ→QQQM, SPY→SPLG:
  implement a whole-shares mode with initial capital (US$ 10k, 25k, 50k, 100k) and measure the
  effect.
- **US inheritance risk (estate tax)** above US$ 60k for non-residents: do not model it, but assess
  whether it is worth citing alternatives (UCITS ETFs in Ireland) and the impact on the strategy.
- **True walk-forward** of the simple rules (for example, SMA/RSI parameters re-chosen every N
  years) instead of fixed parameters chosen by the symphony's author.
- Build a strategy **from principles** (trend + volatility + moderate leverage, like
  `LeverageLadder`) with proper validation, and compare it with Blend 4.
- **Execution:** risk that the 15:45 signal changes by the close (measure the frequency and the cost
  per strategy); minimum account size; short trading days.
- Any other relevant statistical test that is missing (for example, Hansen SPA / White Reality Check
  over the whole universe, confidence intervals for the Sharpe, analysis by interest-rate regime).

### 4. Code optimizations
Performance (the Python loop in `sim.py`, `rolling.apply` in `max-drawdown`, universe evaluation),
organization, duplication between `engine.py` and `sim.py`, missing tests and fragile parts.

## Rules
- **Do not change existing files.** Write verification scripts in a new folder `audit/` (for
  example, `audit/sim/check_sim_timing.py`) and run them.
- Use the cached data. Do not call the Composer, testfol.io or Alpaca APIs.
- For each finding, **show the evidence**: the code excerpt (`file:line`), the command that
  reproduces the problem and the output. Do not report unverified suspicions as bugs; mark them as
  "to verify".
- When a bug affects numbers in `01-full-study.md`, **estimate the impact**: run the corrected
  version in a script in `audit/` and show the numbers before and after.

## Deliverable
A file **`audit.md`** in Portuguese with:
1. **Summary**: the 5-10 most important findings and whether any of them changes the conclusions of
   `01-full-study.md`.
2. **Confirmed bugs**: severity (critical / important / minor), `file:line`, description,
   reproduction, proposed fix (diff) and impact on the numbers.
3. **Methodological problems and biases**, with the impact measured whenever possible.
4. **Gaps**: prioritized by value to the investor and with an effort estimate.
5. **Optimizations**: performance and quality.
6. **"To verify" items**: what could not be confirmed and why.
7. Recommended **action plan**, in order.
