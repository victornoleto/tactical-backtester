# Report: study of leveraged QQQ/SPY strategies, Composer symphonies, manual execution and tax

*Project `tactical-backtester`, session of 2026-11-28 and 29. This document gathers everything that
was done, from start to finish: data, framework, tests, results and conclusions.*

*Revised version, 2026-11-29. After the technical review (`reports/audit.md`) I fixed the code,
re-ran every round and rewrote the numbers. The list of what changed comes right after the summary.
The previous version of the report and the code is kept in the private archive (not in this
repository). This version also includes the new study of the 3x ETF variants
and of the total portfolio (section 9).*

---

## Executive summary (read this first)

**Direct answers to the questions asked**

- **How many Composer strategies were tested?** The public catalog has **2,702**.
  - I downloaded the decision tree of **2,699** and reproduced them with our interpreter.
  - **2,412** were evaluated and **2,036** ran successfully; of the other 376, 358 have too short a
    history and the rest use delisted tickers or rare functions.
  - **402** passed the screening focused on SPY/QQQ + hedge.
  - For **38** of them I checked the allocation against Composer's official backtest: 34 reproduce
    on 96–100% of days (the exceptions are in section 5.2).
  - **7** went through the full robustness and Monte Carlo battery, and **8 more variants with 3x
    ETFs** went through the same battery and the total-portfolio test (section 9).
- **Did I build a strategy by blending the ones obtained?** Yes, **Blend 4**: 25% in each of Simple
  S&P 500, Pop Bot, Beat The Market V2 and QLD For The Long Term. It remains the one with the best
  risk × return profile among those that do not use 3x:

  | Jun 2008 → Nov 2026, signal at the close and order at the open | CAGR pre-tax | CAGR after tax (liquidated) | Sharpe after tax, excess over BIL | Max DD | Worst year |
  |---|---|---|---|---|---|
  | Blend 4 | 24.0% | **20.6%** | **1.06** | **−21%** | −4% |
  | Buy and hold QQQ, same window | 16.1% | 15.1% | 0.72 | −48% | −39% |

  After the authors' last edit (Oct 2023 onward), it made 19.7% a year after tax against 18.1%
  for QQQ, with a Sharpe of 0.99 against 0.78. **That difference is not statistically
  distinguishable from zero** (the 95% interval of the Sharpe over that period runs from 0.08 to
  2.15), and Blend was put together while looking at that same period.
- **Is there a persistent, efficient strategy?** **None passed the strict statistical criterion.**
  - The Deflated Sharpe, which discounts the luck of picking the best among many, reaches at most
    0.92 when I count only the 402 from the screening and falls to **zero** when I count the ~2,000
    in the catalog.
  - White's Reality Check and Hansen's SPA find **no** symphony that beats QQQ out of sample beyond
    what chance explains (p between 0.64 and 0.90).
  - The strongest finding of the study is negative, and it got **stronger** after the review: among
    the 1,571 catalog symphonies with real volatility, **the higher the Sharpe before the author's
    last edit, the lower the Sharpe after** (rank correlation of −0.22). The best decile of the
    past is the worst of the future.
  - The share that beats QQQ after the edit is **31% on Sharpe and 36% on after-tax return** (the
    previous report said 20–23%; the old calculation compared the after-tax strategy with pre-tax
    QQQ).
  - What holds up, modestly, is **simple trend rules with moderate leverage**: return close to
    QQQ with a much smaller maximum drawdown.
- **And the future (Monte Carlo)?** For Blend 4 over 10 years, after tax:
  - **bootstrap** (optimistic, assumes the future repeats the strategy's own past): median CAGR
    of 20.8%, bad scenario (p5) of 10.8%, 85% chance of beating QQQ also after tax;
  - **synthetic markets with 120-day blocks**: median of 15.8% against 14.9% for QQQ after tax,
    **54% chance of beating QQQ** (a coin flip) and **93% chance of a smaller maximum drawdown**;
  - **synthetic markets with 20-day blocks** (floor): 23% chance of beating QQQ.

  The honest reading: **Blend 4 reduces the drawdown, and there is no evidence that it raises
  return.**
- **Trading at the close like Composer:** it is possible at IBKR with an **MOC order sent at ~15:45
  ET** (and a margin account to use the sale proceeds in the same auction). Measured with 15-minute
  bars (2016–2026), this recovers about **half of the gap** between executing at the open and the
  ideal backtest for the fast strategies. The first symphony makes 46% a year after tax in the
  ideal case, **37% via MOC** and 28% at the open; Blend 4 makes 25.6%, **23.1%** and 21.1%.
  **Note:** MOC only accepts whole shares and IBKR charges a minimum commission per order; below
  ~US$ 10 thousand in the strategy, the fixed cost eats the edge (section 4.3).
- **Variants with 3x ETFs and the total portfolio (new study, section 9).** Since the strategy
  will take only 10–30% of the investor's net worth, I redid the question at the level of the whole
  portfolio (long-term core portfolio + tactical sleeve, with a single annual tax).
  - The request did not include the core portfolio, so section 9.6 uses the example from the
    request text itself, **70% VOO, 20% BND, 10% GLD** (and repeats with 100% VOO and 60/40). The
    four items below refer to that example portfolio. **The investor then supplied the real core
    portfolio, and that changes the recommendation: see the next item and section 9.8.**
  - Historically (2011–2026), **any** tactical sleeve improved the portfolio. A 20% sleeve takes
    the after-tax CAGR from 10.7% to 12.4% (Blend 4), 13.0% (Blend 3x A), 18.3% (Blend 3x C) or
    21.0% (TQQQ FTLT), and the Sharpe from 0.75 to 0.84–0.93.
  - **Much of that is just leverage.** A 20% sleeve that merely holds TQQQ, with no rule at all,
    took the portfolio to 17.2% a year over the same period, with a drawdown of −39%.
  - The pure 3x variants are only worth it **if the backtest edge is real**. Removing that edge
    (same mean return as the core, with their volatility), a 20% sleeve of TQQQ FTLT or YYPT
    **reduces** the portfolio's median return (from 10.6% to 9.1%) and raises the chance of a
    drawdown worse than −30% from 23% to 66–69%. With the blends (Blend 4, Blend 3x A) the same
    test does no harm at all: same return and same or smaller drawdown.
  - The control test failed: "New Signal XLU and JNK", which would rank **first** in the screening
    redone without looking at the out-of-sample period, earned **less than QQQ** after the author's
    edit (12.8% against 13.5%). The other three 3x were chosen by looking at exactly that period.

- **With the investor's actual core portfolio (*return stacked* ETFs and factors; section 9.8).**
  I tested the three variations cited (55 GDE / 45 RSST; 30 RSST / 30 GDE / 20 SPMO / 20 AVUV; and
  the six-ETF one with RSSY and RSSX). Since these funds are 1.5 to 4.5 years old, the history
  before launch is a model built from the components.
  - **This core portfolio is already the risk part:** it carries US$ 1.5 to 1.9 of exposure per
    US$ 1, has QQQ's volatility (19–21% a year) and a modeled maximum drawdown of −36% to −37%.
  - With it, **Blend 4 and Blend 3x A become the stabilizer** of the portfolio (drawdown from −37%
    to −33% with a 20% sleeve, +1.0 to +1.5 p.p. of return). They are no longer "high risk".
  - What fills the role of "high risk, high reward" without worsening the portfolio is the
    **leveraged Blend 4**: at 20%, after-tax CAGR goes from 14.1% to 17.9%, Sharpe from 0.76 to
    0.87, same drawdown. If the backtest edge does not exist, it is neutral (same return; chance of
    a drawdown worse than −30% of 59% against 54%). The pure 3x, in that same test, worsen the
    portfolio.
  - **Allocating only through contributions works with a calm sleeve and does not work with a
    leveraged one:** without ever selling, the leveraged Blend 4 ends at 42–58% of net worth and
    Blend 3x C at 77–87%.

- **Telltale: does the strategy end with more money than the benchmark? (section 9.9)** I ran the
  rules since 1987 (assets that did not exist were reconstructed) and measured all windows from 3
  to 30 years, with start dates month by month, plus a Monte Carlo per horizon.
  - **Historically, yes.** The leveraged Blend 4 ended ahead of QQQ in 100% of the windows of 10
    years or more and in 87–94% of the 3-year ones. Blend 4 without 3x, in 100% of those of 15
    years or more, 76–82% of the 10-year ones and only 51–65% of the 3-year ones.
  - **Their drawdown was smaller than the benchmark's.** In the long history QQQ fell 83%
    (2000–2002); Blend 4, 37%; the leveraged one, 62%. The real cost is time behind QQQ: Blend 4
    without 3x was 13 years behind in the 1990s and only "pays" when a big drawdown comes.
  - **Leverage alone is not enough.** Just holding QLD or TQQQ lost to QQQ in 59–74% of the 15- and
    20-year windows since 1987.
  - **Going forward, it depends on how much of the edge survives.** Chance that the leveraged Blend
    4 beats QQQ over 10 years: 98–100% if the edge continues in full, 74–84% with half, 29–32% with
    none. The version without 3x: 75–91%, 63–74% and 53–55%.
  - **The 55 GDE / 45 RSST core alone beat SPY and lost to QQQ** (0.76 times in 15.8 years). With
    25% of leveraged Blend 4, the portfolio passes QQQ (1.59 times; ahead in 89% of the 10-year
    windows), with the same maximum drawdown.

- **Rebalancing: annual, band or both? (section 9.10)** With a 25% target and a ±5 p.p. band, the
  three give the same return (19.2% to 19.4% a year after tax) and the same drawdown (−35%). The
  difference is operational: the **band alone** keeps the sleeve always between 20% and 30% with 8
  trades in 16 years; the annual one lets the sleeve drift to 34%; "both together" triple the
  trades with no gain at all.

**Practical recommendation.** The list below is for the 70/20/10 example portfolio (section 9.7).
**For the investor's actual core portfolio (55 GDE / 45 RSST; sections 9.8 to 9.10), the
recommendation is: a sleeve with a 25% target in leveraged Blend 4, manual execution (signal at the
close, order at the open), contributions directed to whichever side is below target, and selling
only when the sleeve leaves the 20% to 30% range, bringing it back to 25%.** If the investor
prefers the sleeve to reduce risk rather than chase return, Blend 3x A or Blend 4 work, with
contributions only.
- **Variant:** **Blend 3x A** (Blend 4 + FDN vs XLU, 20% in each of the five). Blend 4 without 3x is
  equally defensible and simpler; the difference between the two is 0.6 p.p. a year on the
  portfolio, within the noise.
- **Size:** **20%** of the portfolio. With the blends, each step up in sleeve size improved return,
  Sharpe and drawdown, and the "no edge" test shows they do no harm if the backtest is wrong.
- **Execution:** **manual, signal at the close and order at the next day's open.** For these blends
  MOC automation yields only 0.2–0.4 p.p. more per year on the portfolio. Automation is only needed
  for the "buy the dip" 3x ones (YYPT, TQQQ FTLT, Blend 3x C), which I do not recommend as the main
  choice.
- **Minimum capital:** **US$ 10 thousand in the sleeve** (a ~US$ 50 thousand portfolio with a 20%
  sleeve), on IBKR's *tiered* commission plan.
- **Rebalancing:** **annual**, on the first trading day of January. Never "let it run".
- **What to expect:** between "same return as the core, with a slightly smaller drawdown" and the
  +2.3 p.p. a year of the history (13.0% against 10.7%). Do not expect the 40–60% a year of the 3x
  backtests.
- Before putting in money: **paper trading for 3–6 months**.

---

## What was fixed in this version

The review (`reports/audit.md`) pointed out 12 bugs and several method problems. All were fixed in
the code, with tests (the suite went from 31 to **67 tests**, all passing). Four more problems
appeared during the fixing, also fixed.

| # | Where | What was wrong | Effect on the report |
|---|---|---|---|
| B1 | `tbt/robust.py` | In the synthetic markets, the strategy was annualized over 9.66 years and buy & hold over 10; "B&H after tax" was B&H × 0.94 | The chance of Blend 4 beating QQQ in the 20-day synthetics drops from 33% to 23%; Anti-chop's, from 82% to 74% |
| B2 | `scripts/robust/robustness.py`, `composer_screen.py`, `composer_manual.py`, `near_close.py` | Prices were cut at the first common day **before** computing the indicators; RSI and long averages started without warm-up | Pop Bot (200-day RSI): after-tax CAGR from 18.9% to 21.2% and pre-2012 holdout from 15.6% to 29.5%. Blend 4: holdout from 23.2% to 27.8% |
| B3 | `tbt/sim.py` | A missing close made the position worth zero that day | Latent in the shortlist; affected tickers with gaps in the universe |
| B4 | `tbt/sim.py` | `simulate()` crashed if the rule never invested | — |
| B5 | `tbt/sim.py` | Negative weights or weights summing to more than 1 passed without warning | Now raise an error |
| B6 | `tbt/robust.py` | Permutation p-value without the +1 correction | "p < 0.01" becomes p = 0.003, the minimum possible with 300 permutations |
| B7 | `tbt/intraday.py` | On a short trading day (closes at 13:00), the "15:45 price" came from after-hours | 15:45 series downloaded again; ~3 days a year |
| B8 | `tbt/sim.py` | `min_change` did not follow the band rebalance | Minor |
| B9 | `tbt/composer.py` | The symphony's rebalancing band and the periodic rebalance were ignored (fixed 1% band) | Reproduction and turnover of part of the universe |
| B10 | `tbt/simreport.py`, tables | The strategy's "CAGR after tax" was the curve's (without the last year's tax or the tax on the unrealized gain), and QQQ's was liquidated | **All tables now use "liquidated" on both sides** |
| B11 | `tbt/ohlc.py` | 70 tickers with price jumps above 100% in one day | Flagged as suspect data and left out of the universe statistics |
| B12 | `REPORT.md` | Factual errors (SPLG became **SPYM** on 2025-10-31, counts) | Fixed |
| new | `tbt/robust.py` | The perturbation test did not touch windows stored in the `fn-params` format: FDN vs XLU had 100 identical "variants" | Perturbation redone for all |
| new | `tbt/composer.py` | Tickers written as `BRK/B` or `EQUITIES::X//USD` were not recognized | The successfully evaluated universe rises from 1,902 to 2,036 |
| new | `scripts/robust/near_close.py` | The 15:45 signal was computed over a 700-bar window, in which a 200-day RSI does not converge; part of the "days with a different signal" was just that | 3,000-bar window; section 4.3 table redone |
| new | `scripts/composer/composer_screen.py` | The screening score included the **out-of-sample** Sharpe, so the shortlist's "OOS" was not out of sample with respect to our choice | Score redone without the OOS (section 6); the OOS columns remain, with this warning |

Method changes, applied in all tables:
- **Strategy and QQQ always on the same window and the same tax basis** (pre-tax × pre-tax; after
  tax liquidated × after tax liquidated).
- **Sharpe in excess of BIL** (the risk-free rate), labeled "Sharpe − rf". With interest at 4–5% a
  year, a zero-rate Sharpe favors whoever sits in cash.
- **Out-of-sample decay** measured as *before the edit × after the edit*, and not *whole window ×
  after*, which has the final period on both sides.
- New tests: confidence interval of the Sharpe, paired test of the Sharpe difference against QQQ
  (Jobson-Korkie-Memmel), White's Reality Check and Hansen's SPA, Deflated Sharpe with the number
  of trials of the whole universe, and synthetic markets with tax on both sides.
- The simulator gained options (off by default): tax computed in reais by PTAX, loss offset,
  cash dividends with withholding, whole shares, IBKR minimum commission, and swapping the asset
  bought (signal on QQQ, buy QQQM).

**When the 3x study was run.** After fixing the code and redoing the base (screening, universe,
robustness), and **before** rewriting this report. Running it before the fixes would have given 3x
numbers with the same defects (warm-up, unequal tax comparison, a perturbation that did not
perturb); running it after rewriting would have meant rewriting twice. The warm-up fix weighs most
on the 3x, which start in 2011 and use 200-day averages of TQQQ.

---

## 1. Data

| Source | What it is | Use | Where it lives |
|---|---|---|---|
| **testfol.io** (`/api/backtest` API, with the investor's token) | **Simulated** daily total-return series for SPYSIM, QQQSIM, QLDSIM and TQQQSIM since 1986 (close). Also the 12 real ETFs of the first symphony, from 2004–2007 onward | Initial framework (close only) and first Composer verification | `data/prices.csv`, `data/composer/etf_prices.csv`, `data/testfolio_raw.json` |
| **Composer** (public API, no login) | Catalog of **2,702 public symphonies** (Algolia index), each one's decision tree (`/score`) and the official backtest (`/backtest`: daily curve and daily weights) | Reproduce and evaluate the symphonies | `data/composer/catalog.json`, `<id>_symphony.json`, `<id>_backtest.json` |
| **Alpaca** (SIP feed, credentials in `.env`) | **Adjusted** daily OHLC (splits and dividends) from 2016 onward, and 15-min bars | Execution at the open and the 15:45 signal test | `data/ohlc/<TICKER>.csv`, `data/intraday/` |
| **yfinance** | Adjusted OHLC before 2016; **unadjusted** prices, dividends and splits | Long history (2003–2015); whole shares and the dividend scenario | spliced into the same CSVs; `data/raw/` |
| **Central Bank of Brazil** (public API) | Daily PTAX (selling rate) | Tax-in-reais scenario | `data/ptax.csv` |

**Alpaca + yfinance splice.** On the first common day (2016-01-04), the yfinance series is
rescaled to match Alpaca's. In the period where both sources coexist, the correlation of daily
returns is above 0.999 for QQQ, TLT, QLD, PSQ, SMH and other liquid ETFs. I also checked agreement
against the testfol.io data (correlation above 0.995 for all 12 ETFs).

**Suspect data.** 70 of the 1,942 cached tickers have some price jump above 100% in one day
(badly adjusted splits, ticker changes). None is in the shortlist or in the 3x variants. The
symphonies that use them are left out of the universe statistics (section 8).

**Limitations of the base scenario.** Calculations are in USD. Adjusted prices embed the dividends,
which therefore enter as capital gain on sale. Shares are fractional. Each of these
simplifications was measured separately: tax in reais and dividends with withholding in section
6.2, whole shares and minimum commission in sections 4.3 and 9.6.

---

## 2. The framework (`tbt/`)

| Module | Function |
|---|---|
| `tbt/indicators.py` | ~30 indicators (SMA/EMA/WMA/HMA/KAMA, Wilder RSI, CMO, MACD, PPO, TRIX, Stochastic, Williams %R, ROC, momentum, z-score, Bollinger, Donchian, Keltner, realized vol, ATR, slope) and `hysteresis` (entry and exit with bands) |
| `tbt/strategy.py` | Strategies that return **target weights** per asset: BuyHold, SMARegime, MACross, RSIDipInTrend, MACDTrend, DonchianBreakout, LeverageLadder (0x/1x/2x/3x), VolTarget, Rules, Custom, Blend |
| `tbt/engine.py` | Fast vectorized engine (close only, no tax), **for research only** |
| `tbt/sim.py` | **Share-based simulator**: execution at the close or at the **next day's open**, cost in bps, average cost per ticker, **Brazilian capital-gains tax** and order book. Options: tax in reais, loss offset, dividends, whole shares, minimum commission |
| `tbt/portfolio.py` | **Total portfolio**: long-term core portfolio + tactical sleeve in a single account, with rebalancing and a single annual tax; joint Monte Carlo |
| `tbt/composer.py` | **Composer symphony interpreter**: reads the JSON and produces daily weights; includes the cached download |
| `tbt/ohlc.py`, `tbt/intraday.py` | Alpaca/yfinance/PTAX data and the 15:45 price |
| `tbt/optimize.py` | Grid search, in/out-of-sample split, walk-forward, sensitivity |
| `tbt/robust.py` | Bootstrap, synthetic markets, permutation, PSR/DSR, paired Sharpe test, Reality Check/SPA, regimes |
| `tbt/report.py`, `tbt/simreport.py` | Charts and HTML reports |

**Validation.** Buy and hold of QQQ, QLD and TQQQ reproduces testfol.io's CAGR and max DD with a
difference below 0.01 p.p. Every number in this report from section 4 onward comes from
`tbt/sim.py` (or from `tbt/portfolio.py`, which gives a result identical to it with a 100% sleeve).
There are **67 automated tests** (`pytest`), including: no look-ahead by truncation, order at the
open of t+1, tax on a hand-computed example, year rollover, whole shares, minimum commission, tax in
reais, indicator warm-up checked against Composer's first year, and the total-portfolio tests.

### Execution conventions
- The **signal** is computed with data up to the close of day t.
- **close** (Composer model): the order is executed at the close of t itself.
- **close→open** (manual): the order is executed at the open of t+1.
- Default cost of **5 bps** per trade.
- `min_change = 5 p.p.`: trades only if some target weight changes by more than that, so the
  portfolio is not churned for nothing.
- Indicators are computed on each asset's **full history**; only then is the simulation cut at the
  first day on which all assets exist.

### Brazilian capital-gains tax (rule adopted, as the investor requested)
- Average cost per ticker, with fees included in the cost.
- Sum of **realized** profit and loss from Jan 1 to Dec 31; **tax = 15% × max(0, sum)**.
- **Losses are not offset** in later years (conservative scenario).
- The tax is paid on the first trading day of the following year (with pro-rata sales, if cash is
  short).
- **"CAGR after tax (liquidated)"**: sells everything on the last day and pays the pending tax and
  the tax on the still-unrealized gain. It is the only fair comparison with buy and hold, which pays
  tax only on sale. **All tables use this measure, for the strategy and for QQQ.**
- All results appear **pre-tax and after tax**. Each strategy's order book is in CSV.

---

## 3. First tests: simulated QQQ/QLD/TQQQ (1986–2026)

![Buy & hold](figures/fig01_buyhold.png)

| Buy & hold | CAGR | Max DD |
|---|---|---|
| SPY | 11.4% | −55% |
| QQQ | 14.4% | −83% |
| QLD (2x) | **16.7%** | −98.9% |
| TQQQ (3x) | 12.2% | **−99.98%** |

TQQQ earns **less** than QLD because of *volatility decay*, and the 2000–2002 crash destroys the 3x
version.

![Framework](figures/fig02_framework.png)

Framework strategies, with signals on QQQ and a cost of 5 bps (research engine, no tax):

| Strategy | CAGR | Max DD | Train ≤2010 | Test 2011+ |
|---|---|---|---|---|
| LeverageLadder (0–3x by trend and volatility) | 19.0% | **−77%** | 13.5% | 28.0% |
| SMA200 filter → TQQQ | 18.6% | −95% | 12.7% | 28.3% |
| VolTarget 25% | 12.4% | −44% | 9.3% | 17.1% |
| RSI(2) in trend | 12.6% | −48% | 12.8% | 12.4% |

- A trend filter alone does not save TQQQ in 2000–2002 (−95%).
- The SMA filter grid search had a **−0.64** correlation between the train and test rankings:
  classic overfitting.
- Walk-forward (re-optimizing every 2 years) gave 21.2% a year, but with a DD of −87%.
- **This matters for section 9:** the whole real TQQQ history (2010 onward) is the best period in
  history for 3x leverage. No backtest with real TQQQ saw 2000–2002 or 2008.

---

## 4. First symphony: "QQQ Since Jan 2007" (`baeJiuASyGwMZGYRfQmn`)

**Logic (21 conditions).** With SPY above its SMA200, it stays in QQQ and moves to TLT, BSV or GLD
when the short-term RSI signals overbought. With SPY below its SMA200, it alternates among QLD,
QQQ, PSQ, QID and IEF by RSI, SMA20 and 10-, 60- and 252-day returns.

### 4.1 Reproduction
The interpreter reproduces Composer's allocation on **99.3% of the 3,746 days** with the Alpaca
+ yfinance data (99.97% in the original verification with the testfol.io prices, which I did not
redo). CAGR of 45.3% against Composer's 46.3%, with the same max DD (−33%).

![Reproduction](figures/fig03_composer_repro.png)

Composer's backtest starts in **2012**, despite the name "Since 2007": Composer has no SMH data
before that. We tested from April 2008 onward.

### 4.2 Execution: close, open, tax
![Execution](figures/fig04_execution.png)

| Scenario (Apr 2008 → Nov 2026) | CAGR | CAGR after tax (liq.) | Sharpe after tax | Max DD | Turns/year |
|---|---|---|---|---|---|
| As is (close, 1% band) | 44.6% | 38.5% | 1.30 | −33% | 48 |
| **Manual: signal at the close → order at the open** | **34.2%** | **29.3%** | **1.07** | **−44%** | 45 |
| Next day's close | 15.9% | 13.2% | — | −57% | 45 |
| Simplified (9 of 21 conditions) | 29.4% | 25.6% | 1.00 | −34% | 23 |
| B&H QQQ | 16.1% | 15.2% | 0.78 | −49% | 0 |

- **The result depends heavily on the timing of execution.** The edge comes from very short-term
  mean reversion (10-day RSI) and is lost within a day.
- **Costs:** with 20 bps per trade, the CAGR falls from 44.6% to 28.4% at the close and from 34.2%
  to 19.1% at the open. With 50 bps the strategy loses money.
- **Parameter perturbation:** moving windows (±20%) and thresholds, only 4% of the variants match
  the original's Sharpe. The parameters were hand-tuned; the median variant still has a Sharpe of
  0.99 against the original's 1.07.
- **The greedy simplification did worse out of sample.** Chosen using data only up to 2019, it
  improved the in-sample Sharpe from 1.12 to 1.21, but out of sample it **fell from 1.34 to 0.95**.
  I do not recommend it.
- **After the author's last edit (2024-03-27), in manual mode:** 12.7% a year after tax against
  QQQ's 13.7%, and a Sharpe of 0.48 against 0.58. It **lost to QQQ** in the only period the author
  did not see.

### 4.3 Can one trade at the close? (the investor's question)
**How does Composer "trade at the close"?** It does not use the closing price to decide. About 15
minutes before the end of the session, it computes the indicators with the **price at that
moment** in place of the close and sends the orders, which execute in the closing auction or near
it. The backtest, for simplicity, pretends that signal and execution used the same closing price, so
it has a small look-ahead that the real result does not.

**Can this be done at IBKR?** Yes. IBKR offers three ways to execute at the close:
- **MOC (Market-on-Close):** enters the closing auction and executes at the official closing price.
- **LOC (Limit-on-Close):** executes only if the close is at or better than the limit.
- **Close Price algo:** slices large orders up to the end of the session.

For these strategies, **MOC is the right choice**. With LOC, if the close goes past the limit the
order does not execute and the investor is left out of the position the signal asked for. In liquid
ETFs the closing auction is deep and slippage is minimal.

**Cutoff times** (as reported by IBKR):

| Exchange | Cutoff | US daylight saving time (Mar–Nov) | US standard time (Nov–Mar) |
|---|---|---|---|
| NYSE | MOC and LOC until 15:50 ET | 16:50 in Brasília | 17:50 in Brasília |
| Nasdaq | MOC until 15:55 ET; LOC until 15:58 ET (no cancel or amend after 15:55) | 16:55 | 17:55 |
| NYSE Arca | *not reported in the research; confirm in TWS* | | |

Brazil no longer has daylight saving time, so the difference from New York is 1 hour (March to
November) or 2 hours (November to March). Where each ETF is listed:
- **Nasdaq:** QQQ, QQQM, TQQQ, PSQ, SQQQ.
- **NYSE Arca:** SPY, SPYM (the former SPLG, renamed on 2025-10-31), QLD, SSO, UPRO, SHY, BIL, TLT,
  GLD and most other ETFs.

**Suggested routine:** compute the signals at 15:40–15:45 ET with the current price and send **all
orders by 15:50 ET**, using that time as a single deadline so as not to depend on the differences
between exchanges. **Short trading days** (the day after Thanksgiving, Christmas Eve, July 3 in
some years) close at 13:00 ET: on those ~3 days a year everything happens three hours earlier.

**A margin account is required.** Selling one asset and buying another in the same auction requires
using the sale proceeds before settlement (T+1). In a cash account this causes a *good faith*
violation; in a margin account the balance is available immediately.

**Manual or automated.** Manual is possible, but requires being available in a ~10-minute window
every day. **Automating via the IBKR API** (for example `ib_insync`), with a script at 15:45, is the
natural path, and the signals already come out of our interpreter.

#### Whole shares and minimum commission: measured
IBKR **does not accept fractions on MOC/LOC orders**, and charges a minimum commission per order
(US$ 0.35 on the *tiered* plan, US$ 1.00 on the *fixed*). The simulator now has both. For **Blend
4**, from 2021 onward, with real (unadjusted) prices, the cost in percentage points of CAGR per
year relative to the base scenario (fractional shares, only 5 bps):

| Capital in the strategy | Whole shares only | + *tiered* commission | + *fixed* commission | Mean idle cash |
|---|---|---|---|---|
| US$ 1 thousand | 2.6 | 7.0 | 12.9 | 11% |
| US$ 10 thousand | 0.2 | 0.7 | 1.2 | 1.5% |
| US$ 25 thousand | 0.1 | 0.3 | 0.6 | 0.7% |
| US$ 50 thousand | 0.0 | 0.3 | 0.4 | 0.4% |

- **Below US$ 10 thousand in the strategy, the fixed cost eats the edge.** With US$ 1 thousand on
  the *tiered* plan, Blend 4 loses a third of its return (from 21.5% to 14.5% a year).
- **Use the *tiered* plan.** Blend 4 sends ~140–190 orders a year; at US$ 1.00 per order that is
  1.2 p.p. on US$ 10 thousand.
- **Swapping QQQ for QQQM and SPY for SPYM** (cheaper shares; the signals are still computed on QQQ
  and SPY) helps little: with US$ 10 thousand, the *tiered* cost falls from 0.7 to 0.5 p.p.; with
  US$ 25 thousand or more, it changes nothing.
- **With manual execution at the open** (close→open) fractions can be used, but the minimum
  commission still applies.

**We measured the 15:45 signal for real.** With Alpaca's 15-min bars (2016–2026), I computed each
signal with the actual closes up to the previous day plus **today's 15:45 price**, and executed at
the official close (like an MOC):

![Execution at the close](figures/fig10_near_close.png)

Pre-tax CAGR, and in parentheses after tax (liquidated):

| Strategy (Mar 2016 → Nov 2026) | Ideal close→close | **15:45 → MOC** | close→open | Days with a different signal |
|---|---|---|---|---|
| QQQ Since Jan 2007 | 53.2% (46.0%) | **43.5% (37.4%)** | 33.3% (28.4%) | 3.4% (8 per year) |
| QLD For The Long Term | 42.3% (36.5%) | **36.0% (31.0%)** | 29.3% (24.9%) | 1.5% (4 per year) |
| Pop Bot | 30.5% (25.9%) | 26.3% (22.4%) | 26.2% (22.3%) | 2.1% (5 per year) |
| Beat The Market V2 | 23.1% (19.7%) | **22.1% (18.8%)** | 21.2% (17.9%) | 1.0% (2 per year) |
| Simple S&P 500 | 21.2% (18.6%) | **20.9% (18.3%)** | 19.4% (17.0%) | 0.3% (1 per year) |
| Blend 4 | 29.8% (25.6%) | **27.0% (23.1%)** | 24.7% (21.1%) | 4.4% (11 per year) |
| *B&H QQQ* | *19.3% (17.8%)* | | | |

**Conclusion:** Composer's backtest numbers **cannot be fully achieved**. The 15:45 signal differs
from the close signal on 1–4% of days, and those days are costly for short-term reversal
strategies. Even so, **15:45 → MOC execution recovers about half of the gap between the open and
the ideal**: for QQQ 2007, 37% after tax against 28% at the open; for Blend 4, 23.1% against 21.1%.
Slow strategies (Simple S&P 500, Beat V2) barely feel the difference.

The previous version said Pop Bot was an exception and did better at the open. That was an effect
of the short-window bug: its 200-day RSI did not converge in 700 bars, which created "different
signal" days that do not exist. With the right window, MOC and open tie on Pop Bot (22.4% and
22.3%).

#### 23-hour trading from 2026-12-06: what changes

Nasdaq (and NYSE Arca) will trade stocks and ETFs 23 hours a day, 5 days a week, starting Sunday
2026-12-06: from Sunday 21:00 ET to Friday 20:00 ET, with a daily pause from 20:00 to 21:00 ET. The
regular session (9:30–16:00 ET) stays the same.

- **Signals: nothing changes.** The indicators use the official close of the regular session, which
  still exists. It is worth checking that the daily data source does not start using the 20:00 last
  trade as the "close".
- **Execution: a third route opens, which this study did not measure.** Compute the signal with the
  official close and trade right after (from 16:00 to 20:00 ET, which already exists today as
  *after-hours*, or in the overnight session), instead of waiting for the 9:30 open. The gap between
  the close and the next open is what costs 2–4 p.p. a year in the blends and 16–31 p.p. in the
  "buy the dip" 3x ones (section 9.3). How much of it can be recovered depends on the spread and
  depth outside the regular session, which are worse; limit orders only. It is a hypothesis to test
  with extended-hours bars, not a conclusion.
- **Does not change:** the catalog's overfitting, the selection bias, the role of leverage, the tax
  and the recommendation. Leveraged ETFs still rebalance at the 16:00 close.
- I did not confirm in a primary source whether the opening and closing (MOC) auctions stay as they
  are; the sources I read say only that the regular session does not change.

---

## 5. Screening of the public Composer symphonies

### 5.1 The catalog
- **2,702** public symphonies. The catalog statistics are from **after the author's last edit**,
  that is, out of the author's sample.
- Complexity ranges from 3 to 9,991 nodes. Most use TQQQ, BIL, UVXY, TECL, SQQQ, SOXL and TMF.

![Catalog](figures/fig05_catalog.png)

**Pitfall.** In the typical out-of-sample period (2023–2026), SPY itself has a Sharpe of ~1.2.
Comparing the catalog's Sharpe with zero is misleading; the right comparison is with buy and hold
**over the same window**.

### 5.2 First screening: SPY/QQQ + leveraged + hedges (402 evaluated)
- **Filter:**
  - tickers only from the universe SPY, QQQ, SSO, UPRO, SPXL, QLD, TQQQ, inverses (SH, SDS, PSQ,
    QID, SQQQ…), bonds (TLT, IEF, SHY, BIL, SHV, BSV, TMF…), gold (GLD, UGL) and dollar (UUP), with
    up to 150 nodes (**tier 1**);
  - or the extended universe (VIX, BTAL, sectors) with up to 60 nodes (**tier 2**);
  - and at least 250 out-of-sample trading days.
- **Result:** 405 candidates, 402 evaluated (3 have too short a history).
- **Common window:** 2012-01-03 → 2026-11, with close→open execution and tax. I excluded a drawdown
  worse than −50%.
- **Score:** average of the percentiles of after-tax Sharpe, Sortino and Calmar over the whole
  window. **The score no longer uses the out-of-sample Sharpe** (the previous version did; see
  section 6).
- **Validation:** I checked the top 38 that have an official backtest in cache. **34 reproduce on
  96–100% of days** (33 on 99% or more). The exceptions: Umbrella Trend (81%), V1a Umbrella (82%),
  Monthly JNK canary (78%) and Stock Market Basic (92%).

![Screening](figures/fig06_screen.png)

**Executing at the open costs Sharpe in 88% of them**, and the distribution of the after-tax Sharpe
is centered **near QQQ** (median of 0.89 against QQQ's 0.94, both with a zero risk-free rate). On
the same basis, within the 2012–2026 window in which the authors optimized, 57% beat QQQ on pre-tax
Sharpe and 65% on after-tax CAGR. Section 8 shows what is left of that after the edit.

Reference over the same window, buy and hold: SPY with 13.2% (liquidated) and a Sharpe of 0.90;
**QQQ with 17.6%, Sharpe 0.94 (0.86 in excess of BIL) and DD −35%**; QLD with 29.6% and DD −64%;
TQQQ with 37.7% and DD −82%.

### 5.3 How many were tested in total
| Stage | Count |
|---|---|
| Public catalog | 2,702 |
| Tree downloaded (all) | 2,699 (3 unavailable in the API) |
| First screening (SPY/QQQ + hedge) evaluated | 402 |
| With full 2012+ window and rules (not buy & hold) | 192 |
| Official backtest in cache and reproduction checked | 38 from the screening + 4 that filter groups + the first |
| Full robustness battery | 6 + 1 blend I created |
| Variants with 3x ETFs (full battery + total portfolio) | 4 standalone + 4 blends |
| Full universe: evaluated (up to 2,500 nodes) | 2,412 |
| Full universe: evaluated successfully | 2,036 (358 of the others have a short history; the rest use delisted tickers or rare functions) |
| Full universe: with ≥ 5 years, no duplicates | 1,798 |
| Full universe: without suspect data | 1,719 |
| Full universe: with real volatility (≥ 8%) and ≥ 1 year after the edit | 1,571 |

---

## 6. The shortlist and the blended strategy

The five chosen, by risk × return, simplicity and hedge:

**Simple S&P 500** (3 conditions, QQQ/SHY):
```
IF SMA21(SPY) > SMA210(SPY)        -> QQQ
ELSE IF RSI10(QQQ) < 30            -> QQQ      (buy the dip)
ELSE IF SPY > SMA31(SPY)           -> QQQ
ELSE                               -> SHY
```
**Pop Bot (SPY vs BND)** (4 conditions, QLD/BIL):
```
IF RSI60(SPY) > 50:   IF RSI20(BND) > RSI20(SPY) -> QLD  ELSE -> BIL
ELSE IF RSI200(IEF) < RSI200(TLT): (same rule as above)  ELSE -> BIL
```
**Beat The Market V2** (7 conditions, QQQ/SHY): the same SMA21/SMA210 filter on SPY; in an uptrend
it goes to SHY if RSI10(QQQ) > 80, RSI60(QQQ) > 60 or the 7-day volatility exceeds 3%; in a
downtrend it buys QQQ on dips (RSI10 < 30 and RSI2 < 30) or above its SMA31.

**QLD For The Long Term** (5 conditions): with SPY above its SMA200, QQQ (or PSQ if RSI10(QQQ) >
81); below it, QLD if RSI10(QQQ) < 30, SPY if RSI10(SPY) < 30, and otherwise the better RSI between
PSQ and SHY.

**Anti-chop QLD FTLT** (9 conditions): the same logic in a QLD version, with an "anti-chop" module
of 4-, 6- and 20-day averages.

**Blend 4 (created by me).** Equal weight (25%) among Simple S&P 500, Pop Bot, Beat V2 and QLD
FTLT. The four use different signals (SPY trend, SPY × BND RSI, volatility, short-term RSI), so
they diversify the *timing*.

**Two selection biases to keep in mind.**
1. Blend was put together **after** seeing the 2012+ screening.
2. The score that produced the shortlist included the Sharpe after the author's edit. So the "OOS"
   columns below **are not out of sample with respect to our choice**, only to the author's. Redoing
   the score without that information, the order changes little (16 of the top 20 are the same):

   | Position in the screening | Simple S&P | Pop Bot | Beat V2 | QLD FTLT | Anti-chop | FDN vs XLU | XLU and JNK |
   |---|---|---|---|---|---|---|---|
   | Old score (with the OOS) | 16th | 2nd | 5th | 3rd | 6th | 8th | 9th |
   | New score (without the OOS) | 28th | 3rd | 10th | 8th | 9th | 19th | **1st** |

   The one that rises to 1st place without the OOS, "XLU and JNK", is the one I used as a control
   in section 9. It failed after the edit.

That is why the evidence that counts most is the **pre-2012 holdout** (a period that neither the
authors nor our screening used to choose) and the tests in section 7.

![Shortlist](figures/fig07_shortlist.png)

### 6.1 Results (close→open execution, maximum history of each)

| Strategy | Since | CAGR | CAGR after tax (liq.) | QQQ after tax (liq.) | Sharpe after tax − rf | QQQ Sharpe − rf | Max DD | QQQ Max DD | Turns/year | Pre-2012 holdout (CAGR) |
|---|---|---|---|---|---|---|---|---|---|---|
| Simple S&P 500 | 2003 | 17.7% | 15.5% | 14.2% | 0.77 | 0.68 | −29% | −53% | 6 | 14.7% |
| Pop Bot | 2008 | 25.0% | 21.2% | 15.1% | 0.91 | 0.72 | −26% | −48% | 28 | 29.5% |
| Beat The Market V2 | 2003 | 18.3% | 15.5% | 14.2% | 0.81 | 0.68 | −25% | −53% | 18 | 14.1% |
| QLD For The Long Term | 2007 | 26.3% | 22.5% | 14.3% | 0.89 | 0.68 | −36% | −53% | 22 | 25.9% |
| Anti-chop QLD FTLT | 2007 | **35.5%** | **30.5%** | 14.3% | 0.89 | 0.68 | −46% | −53% | 27 | 26.0% |
| QQQ Since Jan 2007 | 2008 | 34.2% | 29.3% | 15.2% | 1.02 | 0.72 | −44% | −49% | 45 | 56.6% |
| **Blend 4** | 2008 | 24.0% | 20.6% | 15.1% | **1.06** | 0.72 | **−21%** | −48% | 57 | 27.8% |

In the pre-2012 holdout QQQ made 4% to 8% a year, depending on the start date. All seven beat QQQ
by a wide margin in that period, which includes 2008. It is the best argument in their favor.

**After the author's last edit** (for Blend, the most recent among the four):

| Strategy | Since | CAGR after tax (liq.) | QQQ after tax (liq.) | Sharpe − rf | QQQ Sharpe − rf |
|---|---|---|---|---|---|
| Simple S&P 500 | Oct 2022 | 22.0% | 21.8% | 0.97 | 0.93 |
| Pop Bot | Nov 2022 | 18.7% | **22.9%** | 0.90 | **0.98** |
| Beat The Market V2 | Dec 2022 | 19.7% | **22.8%** | 0.96 | **0.99** |
| QLD For The Long Term | Oct 2023 | 20.7% | 18.1% | 0.84 | 0.78 |
| Anti-chop QLD FTLT | Mar 2023 | 30.7% | 22.1% | 0.88 | **0.96** |
| QQQ Since Jan 2007 | Mar 2024 | 12.7% | **13.7%** | 0.48 | **0.58** |
| **Blend 4** | Oct 2023 | 19.7% | 18.1% | 0.99 | 0.78 |

Three of the seven lost to QQQ on return and four on Sharpe. The 95% interval of the Sharpe over
these 2–4 years is huge (for Blend 4, from 0.08 to 2.15; for Simple S&P 500, from 0.24 to 1.94) and
for none is the difference from QQQ significant (p between 0.18 and 0.79). **Two to four years of
bull market neither confirm nor refute any of them.**

![Tax](figures/fig09_tax.png)

Tax costs between 2.2 and 5.0 p.p. of CAGR per year on the strategies (Blend 4: 3.4), against ~1
p.p. on buy-and-hold QQQ. The more the strategy turns over and profits, the more it pays.

### 6.2 How much the tax simplifications weigh (scenarios for the Brazilian investor)

The base rule computes tax in dollars, treats dividends as capital gain and does not offset losses.
I measured each deviation (`output/robust/brazil_tax_scenarios.csv`), in p.p. of after-tax CAGR per year:

| Scenario | Blend 4 | Simple S&P 500 | FDN vs XLU | Blend 3x A | Blend 3x C |
|---|---|---|---|---|---|
| Tax computed in **reais** using the PTAX of purchase and sale (what the law requires) | −0.8 | −0.2 | −1.0 | −0.9 | −0.9 |
| Cash dividends with **30% withheld at source** in the US | −0.2 | −0.2 | −0.2 | −0.2 | −0.1 |
| Both together | −1.1 | −0.4 | −1.2 | −1.1 | −1.0 |
| Offset losses from previous years (text of Law 14,754/2023) | 0.0 | 0.0 | +0.2 | +0.1 | +0.5 |

- **Tax in reais is what weighs.** The dollar rose against the real over the period, and the law
  taxes the gain in reais, including the part that is just currency. Buy-and-hold QQQ loses 0.7–0.9
  p.p. in the scenario with both together, so the **comparison** between strategy and QQQ barely
  changes; what changes is the level.
- The 30% withholding on dividends weighs little because QQQ, QLD and TQQQ distribute almost
  nothing.
- Offsetting losses helps little for these strategies, which rarely close a year in the red.
- Left out: US estate tax (*estate tax*, above US$ 60 thousand in US assets for non-residents) and
  the alternative of Irish UCITS ETFs, which have no liquid 3x equivalents. That is a matter for the
  investor's accountant, not for the backtest.

---

## 7. Robustness battery and projection into the future

For each strategy in the shortlist (`output/robust/<strategy>.html`):

1. **Delay and cost:** close, close→open, next day's close and next day's open, with costs from 0
   to 50 bps.
2. **Parameter perturbation:** 100 variants with windows ±20%, RSI ±5 points and thresholds ±25%,
   all at the same time.
3. **Block permutation:** 300 simulations with random timing and the same exposure.
4. **PSR and Deflated Sharpe Ratio (DSR):** the DSR discounts the luck of having picked the best.
   Now in two versions: counting the 402 from the screening and counting the ~2,000 from the
   universe.
5. **Paired test of the Sharpe difference against QQQ** (Jobson-Korkie-Memmel), on the same window.
6. **Stability:** 3-year rolling windows and regimes (2008, 2011, 2015–16, Q4 2018, Covid, 2022,
   2023–24, 2025 tariffs).
7. **Monte Carlo 1, return bootstrap:** 2,000 paths of 5 and 10 years, resampling ~20-day blocks of
   the real returns of the strategy (already after tax) and of QQQ together; QQQ pays tax at the
   end.
8. **Monte Carlo 2, synthetic markets:** 200 paths of 10 years with artificial OHLC for all assets
   at the same time. The rule runs from scratch, with execution at the open and tax; buy & hold on
   the same path also pays tax.

| Strategy | Perturb.: % ≥ original | Permutation p | PSR > QQQ | DSR (screening) | DSR (universe) | Sharpe − QQQ: p | 3y: % windows > QQQ | MC 10y CAGR p5 | MC 10y median | MC P(> QQQ after tax) | Synthetic 20d P(> B&H after tax) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Simple S&P 500 | 7% | 0.003 | 0.69 | 0.59 | 0.00 | 0.17 | 30% | 6.2% | 15.7% | 67% | 20% |
| Pop Bot | 3% | 0.003 | 0.80 | 0.75 | 0.00 | 0.21 | 47% | 9.1% | 21.0% | 77% | 16% |
| Beat The Market V2 | 2% | 0.003 | 0.76 | 0.67 | 0.00 | 0.13 | 47% | 6.5% | 15.3% | 63% | 16% |
| QLD For The Long Term | 5% | 0.003 | 0.82 | 0.72 | 0.00 | 0.15 | 38% | 10.4% | 22.8% | 84% | 40% |
| Anti-chop QLD FTLT | 1% | 0.003 | 0.80 | 0.70 | 0.00 | 0.13 | **92%** | 10.6% | **31.1%** | **96%** | **74%** |
| QQQ Since Jan 2007 | 4% | 0.003 | 0.90 | 0.87 | 0.00 | 0.12 | 43% | **12.5%** | 29.3% | 91% | 31% |
| **Blend 4** | 0% | 0.003 | **0.94** | **0.92** | 0.00 | **0.007** | 29% | 10.8% | 20.8% | 85% | 23% |

![Monte Carlo](figures/fig08_montecarlo.png)

**Synthetic markets with long blocks (120-day average, 150 paths of 10 years).** 20-day blocks
break trends of several months and hurt any trend filter. That is why I repeated the test with
120-day blocks:

| Strategy | CAGR median | CAGR after tax (liq.) median | B&H QQQ after tax (liq.) | Max DD median | P(beat B&H, both after tax) | P(DD smaller than B&H) |
|---|---|---|---|---|---|---|
| Simple S&P 500 | 16.3% | 14.1% | 14.7% | −29% | 37% | 87% |
| Pop Bot | 15.2% | 12.8% | 14.9% | −36% | 28% | 45% |
| Beat The Market V2 | 16.3% | 13.7% | 14.7% | **−24%** | 37% | **95%** |
| QLD For The Long Term | 23.7% | 20.3% | 16.1% | −33% | 63% | 61% |
| Anti-chop QLD FTLT | **33.8%** | **28.8%** | 16.1% | −46% | **94%** | 27% |
| QQQ Since Jan 2007 | 23.9% | 20.4% | 15.5% | −41% | 57% | 45% |
| **Blend 4** | 18.6% | 15.8% | 14.9% | **−23%** | 54% | **93%** |

The B&H QQQ on the synthetic paths has a median max drawdown of −34% to −38%.

**How to read each test.**
- **Perturbation:** in all of them, at most 7% of the variants match the original Sharpe, that is,
  the parameters sit at the top of the fit. Even so, the p5 variant still has a Sharpe ≥ 0.65
  (1.05 for Blend), so the structure does not collapse.
- **Permutation:** p = 0.003 in all (the minimum possible). The *timing* carries information
  relative to entering and leaving at random with the same exposure. **That does not prove the
  strategy beats QQQ**: the null hypothesis is weak, and any reasonable trend rule passes this
  test.
- **DSR:** **none exceeds 0.95**, even counting only the 402 from the screening. Counting the ~2,000
  from the universe, which is the honest count for someone who mined the whole catalog, the DSR is
  zero for all.
- **Paired test against QQQ:** only **Blend 4** has a Sharpe significantly higher than QQQ's over
  the whole window (p = 0.007). That p-value does not discount that it was the best among several
  possible combinations, and the edge comes almost entirely from 2008 and 2022.
- **Bootstrap:** assumes the future looks like the strategy's own past. It is optimistic and serves
  as a **ceiling**.
- **Synthetic markets:** tests the rule on sequences that never existed. It is demanding and serves
  as a **floor**. With both legs paying tax, only those that use QLD (QLD FTLT, Anti-chop) beat QQQ
  with more than 60% chance in the long blocks, and they pay with an equal or larger max drawdown.
  Those that use only QQQ and cash (Simple S&P 500, Beat V2) earn **less** than QQQ at the median
  and deliver what they promise: a smaller drawdown in ~90% of paths.

---

## 8. Full universe (any asset, no drawdown filter, automated execution at IBKR)

The investor asked how it would look without the drawdown filter and with **any asset** (stocks,
sectors, VIX, commodities), thinking of a **margin account at IBKR with automated execution**. So I
evaluated the **whole catalog**:
- **Universe:** 2,412 symphonies with up to 2,500 nodes, and 1,942 downloaded tickers (Alpaca +
  yfinance). **2,036** ran successfully.
- **Extended interpreter** for `filter` and `inverse-vol` over **groups** (synthetic curve of the
  group, as Composer does). Validated on 4 symphonies: reproduction of 96–100%.
- **Two execution modes, both after tax:** **close** (proxy for automated MOC, optimistic, per
  section 4.3) and **close→open** (manual).
- **No drawdown filter.** Exclusions: less than 5 years of history, duplicates, suspect data and
  "disguised cash".

### 8.1 The high-Sharpe trap
The raw ranking by Sharpe, in close mode and after tax, is dominated by two types:
1. **Disguised cash** (BIL/SHV with ~0% volatility). The Sharpe computed with a zero risk-free rate
   reaches 14. It is useless; I excluded those with volatility below 8% and those with no rule at
   all.
2. **Very complex strategies** (50–350 conditions, 70–250 turns a year, leveraged sector ETFs,
   UVXY, stocks) with a **Sharpe of 2.5–3.0 and CAGR of 70% to 960% a year** in the history.
   Examples: "Manhattan Spiced", "Frontrunner/Battleship", "Sometimes TQQQ", "Tangency Portfolio",
   "Combo 10". **After the author's edit, their Sharpe falls to 0.25–1.2**, generally below QQQ over
   the same period.

### 8.2 The most important result of the study
![Full universe](figures/fig11_full_universe.png)

Among the **1,571 symphonies** with ≥ 5 years of history, real volatility and ≥ 1 year after the
author's edit (close→open execution). "Before" is from 2012 to the last edit; "after" is from the
edit to today:

| Fraction that beats QQQ on the same window | **Before the edit** | **After the edit** | After, only the 1,241 with ≥ 2 years |
|---|---|---|---|
| On Sharpe, pre-tax on both sides | 78.7% | **30.7%** | 27.3% |
| On after-tax CAGR, liquidated on both sides | 77.0% | **35.8%** | 34.9% |
| Calculation from the previous report (after-tax Sharpe × pre-tax QQQ) | | 24.5% | 20.4% |

| Rank correlation between the Sharpe before and the Sharpe after the edit | |
|---|---|
| Calculation from the previous report (whole window × after) | −0.03 |
| **Only before × only after, pre-tax** | **−0.20** |
| Only before × only after, after tax | −0.22 |
| In excess of QQQ on the same window | −0.23 |
| Within each edit quarter (15 cohorts; 87% negative) | −0.21 |

The correlation is not zero: it is **negative**, and stays negative comparing only symphonies edited
in the same quarter (which removes the "edited at a good time" effect).

| Decile of the Sharpe before the edit | Sharpe before | **Sharpe after** | QQQ after | % that beat QQQ on Sharpe | % that beat on after-tax CAGR | Turns/year |
|---|---|---|---|---|---|---|
| D1 (worst) | 0.54 | **0.78** | 0.83 | 42% | 36% | 17 |
| D2 | 0.83 | **0.85** | 0.89 | 45% | 30% | 12 |
| D5 | 1.22 | 0.72 | 0.90 | 31% | 39% | 36 |
| D8 | 1.71 | 0.67 | 0.88 | 25% | 41% | 57 |
| D9 | 1.94 | 0.67 | 0.82 | 27% | 34% | 96 |
| D10 (best) | 2.57 | **0.53** | 0.94 | **17%** | **22%** | 116 |

| Complexity (conditions) | n | Sharpe before | Sharpe after | % that beat QQQ on Sharpe | % that beat on after-tax CAGR |
|---|---|---|---|---|---|
| ≤ 5 | 595 | 0.98 | **0.79** | **38%** | 36% |
| 6–20 | 491 | 1.35 | 0.69 | 25% | 40% |
| 21–60 | 257 | 1.68 | 0.72 | 31% | 32% |
| 61–200 | 171 | 2.03 | 0.56 | 22% | 30% |
| > 200 | 57 | 2.10 | 0.71 | 23% | 39% |

**White's Reality Check and Hansen's SPA.** The question: does the *best* symphony beat QQQ on
Sharpe beyond what is expected by chance when N are tested at once?

| Sample | N | Best one's Sharpe | QQQ's Sharpe | % with Sharpe > QQQ | p (Reality Check) | p (SPA) |
|---|---|---|---|---|---|---|
| Whole window 2012 → today (the authors' in-sample) | 501 | 2.05 | 0.94 | 47% | 0.02 | 0.008 |
| Edited up to 2022, evaluated from 2023 onward | 256 | 1.79 | 1.22 | 13% | **0.90** | **0.70** |
| Edited up to 2023, evaluated from 2024 onward | 737 | 1.83 | 0.86 | 34% | **0.77** | **0.78** |
| Edited up to 2024, evaluated from 2025 onward | 1,246 | 2.07 | 0.67 | 41% | **0.67** | **0.64** |

Within the sample the test rejects, as expected: the authors optimized on that window. **Out of
sample, there is no evidence that any symphony beats QQQ beyond chance.**

**What this means.** On Composer, **a high Sharpe in the backtest is a warning sign, not a mark of
quality.** The best of the past (Sharpe of 2.6) yield afterwards the worst result in the catalog
(0.53), and the worst of the past stay near QQQ. The more complex, the higher the Sharpe before and
the lower or equal the Sharpe after. It is the signature of mass overfitting: thousands of users
fitting trees to the same history. The simple ones (≤ 5 conditions) are those that hold up best,
and even among them only 38% beat QQQ afterwards.

### 8.3 Is there anything that held up out of sample?
Of the 1,241 with ≥ 2 years after the edit, 27% beat QQQ on Sharpe. Those with the highest Sharpe
after:

| Symphony | Conditions | Assets | Sharpe before | **Sharpe after** | QQQ after | CAGR after tax after (QQQ) | Hist. Max DD |
|---|---|---|---|---|---|---|---|
| v1.03 Non-Inverted Yields Bear Market (RSI) | 9 | TQQQ, SQQQ, BSV, BIL | 0.93 | **1.81** | 0.80 | 25% (14%) | −40% |
| Overfit? I think not | 24 | 30 assets: stocks, bonds, gold | 1.20 | 1.75 | 0.94 | 13% (17%) | −16% |
| Fund Indicator: BDRY | 1 | SPY, BIL | 1.66 | 1.44 | 0.71 | 12% (13%) | −9% |
| DIAmond Hands | 9 | UDOW, SDOW, DIA, DOG, TMF, GLD | 0.61 | 1.39 | 0.66 | 43% (12%) | −55% |
| Holiday Competition by Perfekt | 2 | QLD, TQQQ, VOO, stocks | 0.72 | 1.53 | 0.86 | 37% (16%) | −47% |
| It is what it is 0.0.0.3 | 16 | TQQQ, QLD, SQQQ, PSQ, UVXY | 1.67 | 1.23 | 0.62 | 75% (11%) | −65% |

**Caution:** choosing now the ones that worked after the edit is **the same mistake** as choosing by
backtest, only with a shorter window. It is exactly what the Reality Check above measures: with
1,241 trials, a list of "bests" like this appears by chance. They are **candidates to follow**
(paper trading), not to trade. Note that two of them beat QQQ on Sharpe and **lose on return** (they
sit in cash for long stretches). The full rankings are in `output/composer/composer_full_top_close.csv`,
`output/composer/composer_full_top_open.csv`, `output/composer/oos_decay.csv` and `output/composer/oos_decay_best.csv`.

---

## 9. 3x variants and total portfolio

Full report, with all the tables: **`output/portfolio/leveraged_3x/leveraged_3x.html`**. Individual report for each
variant (delay × cost, regimes, tax by year, orders): `output/portfolio/leveraged_3x/<variant>.html`.

### 9.1 What was tested

New components, all from the Composer catalog:

**FDN vs XLU** (`5zsTUtsM5A6ZLs6dEiaz`, 1 condition):
```
IF RSI21(FDN) > RSI21(XLU)   -> TQQQ      (internet stronger than utilities = risk appetite)
ELSE                         -> BIL
```
**YYPT TQQQ FTLT Simplified** (`7HIosMN446sOtfEIPsjZ`, 4 conditions):
```
IF RSI10(TQQQ) < 30          -> TQQQ      (buy the dip)
ELSE IF RSI10(TQQQ) > 80     -> SHV
ELSE IF TQQQ > SMA200(TQQQ)  -> TQQQ
ELSE IF TQQQ < SMA20(TQQQ)   -> SHV       ELSE -> TQQQ
```
**TQQQ For The Long Term** (`wX1peS2PYcI4kzIQavoC`, 7 conditions): with TQQQ above its SMA200, it
stays in TQQQ and goes to BIL if RSI10(TQQQ) > 79 or RSI10(SPY) > 80. Below the SMA200: TQQQ if
RSI10(TQQQ) < 31; UPRO if RSI10(SPY) < 30; if TQQQ is below its SMA20, the one with the higher RSI
between **SQQQ** (3x short) and TLT; otherwise SQQQ if RSI10(SQQQ) < 31, and TQQQ for the rest.

**New Signal XLU and JNK** (`jK9s4rxGMrEALEYq5sGv`, 2 conditions), the **control**: half in "TQQQ if
RSI21(XLU) < RSI21(QQQ), else BIL" and half in "TQQQ if RSI21(JNK) > RSI21(QQQ), else BIL". It is
the 1st in the screening redone without looking at the out-of-sample period. It serves to see what
happens with a 3x chosen **without** peeking at the OOS.

Variants (equal weight among the components):

| Variant | Composition |
|---|---|
| **Blend 3x A** | Blend 4 + FDN vs XLU (20% in each of the 5) |
| **Blend 3x B** | Blend 4 + FDN vs XLU + YYPT (1/6 in each) |
| **Blend 3x C** | FDN vs XLU + YYPT + TQQQ FTLT (1/3 in each), 3x only |
| **Leveraged Blend 4** | Blend 4's signals on the original assets; on purchase, QQQ becomes QLD, QLD becomes TQQQ and SPY becomes SSO |

### 9.2 Each variant alone

Close→open execution, 5 bps, from 2011-02-23 (first day with enough TQQQ history) to Nov 2026.

![3x variants](figures/fig12_3x_curves.png)

| Variant | CAGR | CAGR after tax (liq.) | Sharpe after tax − rf | Max DD | Worst year after tax | Turns/year |
|---|---|---|---|---|---|---|
| FDN vs XLU | 31.6% | 27.5% | 0.81 | −39% | −15% | 22 |
| YYPT TQQQ FTLT | 50.3% | 43.2% | 0.93 | **−64%** | −46% | 17 |
| TQQQ For The Long Term | **62.0%** | **53.0%** | 1.00 | **−68%** | **−51%** | 26 |
| XLU and JNK (control) | 39.7% | 34.3% | 1.02 | −40% | −16% | 38 |
| Blend 3x A | 24.5% | 21.0% | **1.04** | **−18%** | −5% | 69 |
| Blend 3x B | 29.4% | 25.2% | 1.01 | −26% | −13% | 74 |
| Blend 3x C | 50.9% | 43.7% | 1.03 | −48% | −37% | 48 |
| Leveraged Blend 4 | 37.2% | 32.1% | 1.00 | −37% | −11% | 53 |
| *Blend 4 (no 3x), same window* | *21.6%* | *18.5%* | *1.00* | *−21%* | *−4%* | *57* |
| *B&H QQQ, same window* | *17.8%* | *16.7%* | *0.82* | *−35%* | *−33%* | |
| *B&H TQQQ, same window* | *35.5%* | *34.1%* | *0.78* | *−82%* | *−79%* | |

**Out of sample and statistical tests.** "After the edit" starts between Mar 2024 and Sep 2024
(Oct 2023 for the leveraged Blend 4): that is **2 to 3 years**.

| Variant | After-tax CAGR after the edit | QQQ over the same period | Sharpe − rf after (QQQ) | Perturb.: % ≥ original | PSR > QQQ | DSR (universe) | Sharpe − QQQ: p | MC 10y: P(DD worse than −40%) |
|---|---|---|---|---|---|---|---|---|
| FDN vs XLU | 36.6% | 13.7% | 1.03 (0.59) | **42%** | 0.44 | 0.00 | 0.57 | 71% |
| YYPT TQQQ FTLT | 35.5% | 12.7% | 0.82 (0.54) | 19% | 0.60 | 0.00 | 0.33 | 99% |
| TQQQ For The Long Term | 54.7% | 15.7% | 1.03 (0.67) | 7% | 0.71 | 0.00 | 0.27 | 100% |
| **XLU and JNK (control)** | **12.8%** | **13.5%** | **0.46 (0.57)** | 31% | 0.75 | 0.00 | 0.14 | 57% |
| Blend 3x A | 21.7% | 13.7% | 1.02 (0.59) | 2% | 0.82 | 0.00 | 0.04 | 1% |
| Blend 3x B | 25.8% | 13.7% | 1.00 (0.59) | 1% | 0.77 | 0.00 | 0.08 | 9% |
| Blend 3x C | 45.3% | 13.7% | 1.05 (0.59) | 12% | 0.75 | 0.00 | 0.16 | 88% |
| Leveraged Blend 4 | 31.3% | 18.1% | 0.96 (0.78) | 1% | 0.73 | 0.00 | 0.12 | 50% |

**Read this table with suspicion, for four reasons.**
1. **The three "good" 3x were chosen by looking at the period after the edit.** Their 36–55% a year
   in that period is the selection criterion, not a test. The control, chosen without looking, made
   12.8% against QQQ's 13.5%, with a worse Sharpe and a drawdown of −40% against −23%.
2. **Two to three years say almost nothing.** The 95% interval of the Sharpe after the edit is
   [−0.07; 2.16] for FDN vs XLU, [−0.09; 2.35] for Blend 3x A and [0.11; 2.01] for TQQQ FTLT. For
   none is the difference from QQQ significant.
3. **Alone, the 3x do not have a better Sharpe than QQQ.** FDN vs XLU has 0.81 against 0.82; the
   probability that its true Sharpe is higher is 44%. The higher return is leverage, which would be
   paid for in the same currency by holding TQQQ (Sharpe 0.78). What the rules do is cut the
   drawdown from −82% to between −39% and −68%.
4. **The perturbation of FDN vs XLU shows no fine tuning** (42% of the variants are as good as the
   original), which is a good sign of the rule's robustness. But the same holds for the control
   (31%), which failed.

**Regimes** (total return of each variant alone, pre-tax):

| Period | FDN vs XLU | YYPT | TQQQ FTLT | XLU and JNK | 3x A | 3x B | 3x C | M4 lev. | Blend 4 | QQQ |
|---|---|---|---|---|---|---|---|---|---|---|
| 2011 correction | −12% | −48% | −52% | −22% | −13% | −19% | −38% | −25% | −13% | −13% |
| Q4 2018 | +1% | −48% | −56% | −12% | −17% | −23% | −38% | −37% | −21% | −23% |
| Covid (Feb–Mar 2020) | −17% | **−60%** | **−60%** | −16% | −17% | −26% | −47% | −32% | −17% | −28% |
| 2022 bear market | +5% | −28% | **+125%** | +5% | +14% | +8% | +33% | +7% | +16% | −35% |
| 2025 tariffs | −7% | −39% | −27% | −29% | −15% | −19% | −24% | −31% | −17% | −23% |

In fast drops (Covid, Q4 2018), YYPT and TQQQ FTLT lose twice what QQQ does: the "buy the dip" rule
with 3x gets hammered until the drop is over. TQQQ FTLT's +125% in 2022 comes from sitting in SQQQ.

**Delay and cost** (after-tax CAGR, liquidated):

| Variant | Ideal close | **Close → open** | Next day's open | Close → open with 20 bps |
|---|---|---|---|---|
| FDN vs XLU | 25.1% | 27.5% | 25.6% | 20.2% |
| Blend 3x C | 58.5% | 43.7% | 36.5% | 35.6% |
| Leveraged Blend 4 | 38.6% | 32.1% | 28.2% | 26.2% |

FDN vs XLU uses a slow signal (21-day RSI) and does not depend on the timing of execution. Blend 3x C
loses 15 p.p. from the ideal to the open and 7 more with a one-day delay: the "buy the dip"
components have the same problem as the first symphony (section 4.2).

### 9.3 Three execution modes (Mar 2016 → Nov 2026)

![Execution modes](figures/fig13_3x_modes.png)

After-tax CAGR (liquidated) of each variant alone, in the three modes:

| Variant | Ideal close (Composer) | **15:45 signal → MOC** | **Close → open** | Max DD: MOC | Max DD: open | Days per year the 15:45 signal differs | Orders/year |
|---|---|---|---|---|---|---|---|
| FDN vs XLU | 31.5% | 31.9% | **36.0%** | −42% | −39% | 3 | 45 |
| YYPT TQQQ FTLT | 79.8% | **76.3%** | 54.3% | −48% | −64% | 3 | 33 |
| TQQQ For The Long Term | 118.7% | **100.7%** | 69.4% | −58% | −68% | 5 | 55 |
| XLU and JNK (control) | 38.5% | 36.8% | 38.5% | −41% | −43% | 8 | 80 |
| Blend 3x A | 28.0% | 26.1% | 24.9% | −19% | −18% | 13 | 263 |
| Blend 3x B | 36.5% | 34.4% | 30.4% | −24% | −26% | 15 | 328 |
| Blend 3x C | 78.5% | **72.4%** | 56.5% | −36% | −48% | 9 | 139 |
| Leveraged Blend 4 | 44.1% | 39.9% | 36.3% | −34% | −37% | 11 | 177 |
| Blend 4 (no 3x) | 25.6% | 23.1% | 21.1% | −19% | −21% | 11 | 177 |
| *B&H QQQ* | *17.8%* | | | *−35%* | | | |

- **Do not read 70–100% a year as an expectation.** Mar 2016 to Nov 2026 is the best decade in
  history for TQQQ (holding it earned 36% a year). The table serves to compare the **modes**.
- **In the "buy the dip" 3x ones (YYPT, TQQQ FTLT, Blend 3x C), the execution mode decides the
  result.** The next day's open loses 16 to 31 p.p. a year relative to MOC and raises the max
  drawdown by 10–16 p.p. These only make sense **with automation** (signal at 15:45, MOC order).
- **In FDN vs XLU and the control the mode does not matter** (the open even came out ahead, by
  chance): the signal is a 21-day RSI and changes slowly.
- **In the blends containing Blend 4, MOC earns 1–2 p.p. more a year on the sleeve.** On a 20%
  sleeve that is 0.2–0.4 p.p. on the total portfolio.
- For JNK there are 15-minute bars only since May 2019 (share consolidation); before that the test
  uses the close, which slightly favors the control's MOC number.

On the **total portfolio** (70/20/10 core, 20% sleeve, annual rebalancing, Mar 2016 → Nov 2026),
after-tax CAGR and max drawdown:

| 20% sleeve | Ideal close | 15:45 → MOC | Close → open | Max DD: MOC | Max DD: open |
|---|---|---|---|---|---|
| FDN vs XLU | 16.9% | 16.9% | 17.7% | −26% | −25% |
| YYPT TQQQ FTLT | 26.9% | 25.8% | 20.8% | −26% | −36% |
| TQQQ For The Long Term | 39.6% | 32.3% | 24.4% | −36% | −36% |
| Blend 3x A | 15.1% | 14.6% | 14.4% | −24% | −25% |
| Blend 3x B | 16.9% | 16.4% | 15.5% | −24% | −27% |
| Blend 3x C | 27.6% | 25.2% | 21.3% | −24% | −32% |
| Leveraged Blend 4 | 18.4% | 17.5% | 16.7% | −26% | −28% |
| Blend 4 (no 3x) | 14.5% | 13.9% | 13.5% | −23% | −25% |

### 9.4 And 2008? Extended history with simulated 3x ETFs

TQQQ has only existed since 2010. To see the rules going through 2008, I simulated the leveraged
ETFs before launch from the index (daily return = L × index return − (L−1) × interest − drag
calibrated over the period in which the real ETF exists). The model reproduces the real ETF with an
error of 0.2 to 0.8 p.p. of CAGR per year and a daily correlation of 0.994 to 0.999. **It is a
simulation**: the signals that look at TQQQ's own price use the simulated TQQQ.

![Simulated 2008](figures/fig16_3x_simulated_2008.png)

| Oct 2007 → Mar 2009, alone | Total return | Max drawdown in the simulated stretch (2007–2011) |
|---|---|---|
| **FDN vs XLU** | **−66%** | **−70%** |
| YYPT TQQQ FTLT | −34% | −64% |
| TQQQ For The Long Term | +88% | −60% |
| XLU and JNK (control, since Mar 2008) | −34% | −51% |
| Blend 3x A | +1% | −23% |
| Blend 3x B | −2% | −30% |
| Blend 3x C | −10% | −53% |
| Leveraged Blend 4 | +31% | −32% |
| Blend 4 (no 3x) | +27% | −18% |
| *B&H QQQ* | *−52%* | *−53%* |

- **FDN vs XLU, the darling of the recent period, lost 66% in 2008**, more than QQQ. The rule
  compares internet with utilities; in a panic where everything falls together, it stays long
  TQQQ.
- TQQQ FTLT made money in 2008 by being short (SQQQ), with a drawdown of −60% along the way.
- The blends that contain Blend 4 went through 2008 at around zero.

On the **total portfolio** (70/20/10 core with SPY in place of VOO, which did not exist; annual
rebalancing), the max drawdown in 2008 was −35% with the core alone. With a 20% sleeve: **−42% with
FDN vs XLU** (worse), −37% with YYPT, −34% with Blend 3x C, −32% with TQQQ FTLT, −29% with Blend 3x
A and −26% with Blend 4.

### 9.5 Whole shares and IBKR minimum commission

Cost in p.p. of CAGR per year relative to the base scenario (fractional shares, only 5 bps), with
whole shares and *tiered* commission (minimum of US$ 0.35 per order), by initial capital **of the
sleeve**:

| Variant | US$ 1 thousand | US$ 10 thousand | US$ 25 thousand | US$ 50 thousand |
|---|---|---|---|---|
| FDN vs XLU | 1.2 | 0.3 | 0.3 | 0.3 |
| YYPT TQQQ FTLT | 1.5 | 0.3 | 0.2 | 0.2 |
| TQQQ For The Long Term | 1.7 | 0.6 | 0.5 | 0.5 |
| XLU and JNK (control) | 1.5 | 0.3 | 0.3 | 0.3 |
| Blend 3x A | **5.1** | 0.5 | 0.3 | 0.2 |
| Blend 3x B | **5.4** | 0.6 | 0.3 | 0.3 |
| Blend 3x C | 3.0 | 0.5 | 0.4 | 0.3 |
| Leveraged Blend 4 | 2.8 | 0.4 | 0.3 | 0.3 |
| Blend 4 (no 3x) | 2.1 | 0.3 | 0.3 | 0.2 |

- With the *fixed* plan (US$ 1.00 per order), the cost with US$ 1 thousand goes from 3 to 30 p.p. a
  year, and with US$ 10 thousand, from 0.4 to 1.3. **Use the *tiered*.**
- **The practical limit is ~US$ 10 thousand in the sleeve.** Below that, the blends (130–330 orders
  a year) lose 3–5 p.p. a year in fixed cost alone. With little capital, a single-component
  strategy costs far less (1.2–1.7 p.p. with US$ 1 thousand).
- Swapping QQQ for QQQM and SPY for SPYM only makes a difference with less than US$ 10 thousand.

### 9.6 Total portfolio: long-term core + tactical sleeve

**This is the part that matters for the decision.**

**Assumptions.**
- **Long-term core portfolio: 70% VOO, 20% BND, 10% GLD**, bought on the first day and never touched
  internally. *It is the example from the request text; the field came back unfilled.* The tables
  with 100% VOO and 60/40 VOO/BND are in the HTML, and the conclusions do not change.
- Tactical sleeve of 0%, 10%, 20% or 30%, in the **same account**: the 15% tax applies to the sum
  of what both sides realize in the year, including the sales made to rebalance.
- Rebalancing between the sleeve and the core: never, annual (first trading day of the year) or by
  band (when the sleeve drifts more than 5 p.p. from the target).
- Window: 2011-02-23 → Nov 2026, close→open execution, 5 bps.

![Total portfolio](figures/fig14_3x_portfolio.png)

**Historical result, annual rebalancing, after tax (liquidated).** Core alone: **CAGR of 10.7%**,
Sharpe − rf of 0.75, Sortino of 1.05, max drawdown of **−29%**, worst year of −17%, 707 days to
recover.

| Tactical sleeve | After-tax CAGR: 10% | 20% | 30% | Sharpe − rf: 10% | 20% | 30% | Max DD: 10% | 20% | 30% |
|---|---|---|---|---|---|---|---|---|---|
| FDN vs XLU | 13.0% | 15.1% | 17.0% | 0.81 | 0.84 | 0.84 | −28% | −27% | −25% |
| YYPT TQQQ FTLT | 14.6% | 18.3% | 21.9% | 0.82 | 0.85 | 0.87 | −33% | −37% | −41% |
| TQQQ For The Long Term | 16.0% | 21.0% | 25.6% | 0.89 | 0.93 | 0.94 | −33% | −37% | −42% |
| XLU and JNK (control) | 13.4% | 16.0% | 18.5% | 0.84 | 0.89 | 0.93 | −28% | −27% | −25% |
| **Blend 3x A** | 11.9% | 13.0% | 14.0% | 0.81 | 0.86 | 0.90 | −28% | −27% | −25% |
| Blend 3x B | 12.3% | 13.9% | 15.4% | 0.81 | 0.86 | 0.90 | −29% | −29% | −28% |
| Blend 3x C | 14.6% | 18.3% | 21.9% | 0.86 | 0.92 | 0.95 | −31% | −34% | −36% |
| Leveraged Blend 4 | 13.0% | 15.3% | 17.5% | 0.82 | 0.87 | 0.90 | −30% | −30% | −30% |
| **Blend 4 (no 3x)** | 11.6% | 12.4% | 13.2% | 0.80 | 0.84 | 0.88 | −28% | −27% | −26% |
| *Just hold QQQ in the sleeve* | *11.3%* | *11.9%* | *12.5%* | *0.76* | *0.77* | *0.78* | *−29%* | *−29%* | *−29%* |
| *Just hold QLD (2x)* | *12.7%* | *14.5%* | *16.4%* | *0.76* | *0.77* | *0.77* | *−32%* | *−34%* | *−37%* |
| *Just hold TQQQ (3x)* | *14.0%* | *17.2%* | *20.1%* | *0.76* | *0.77* | *0.77* | *−34%* | *−39%* | *−43%* |

**What the table says.**
- **The last three rows are the yardstick.** Holding TQQQ in a 10% sleeve already gives 14.0% a
  year, against 14.6% for Blend 3x C and 16.0% for TQQQ FTLT. On return, most of the gain of the 3x
  variants is just leverage in a period in which the Nasdaq tripled several times.
- **What the rules add is Sharpe and a smaller drawdown:** 0.86–0.89 against 0.76 with a 10%
  sleeve. That is the gain that depends on the *timing* continuing to work.
- **Blend 4 and Blend 3x A improve everything at once** (more return, more Sharpe and *smaller*
  drawdown) at any sleeve size. The difference between the two is small: Blend 3x A adds 0.3 to 0.8
  p.p. of CAGR, with the same drawdown.
- **YYPT, TQQQ FTLT and Blend 3x C increase the portfolio's drawdown** at each step: from −29% to
  between −33% and −42%.

**Gain from each 10 p.p. step.** In the pure 3x, the first step is the one that adds most Sharpe
(Blend 3x C: +0.11, then +0.06 and +0.03; FDN vs XLU: +0.06, +0.02 and 0.00). In the blends with
Blend 4 the gain is nearly linear (Blend 3x A: +0.06, +0.05 and +0.04).

**Correlation with the core and share of risk** (20% sleeve):

| Sleeve | Correlation with the core | On the core's down days | On the worst 5% of days | Beta vs the core | Share of the portfolio's risk |
|---|---|---|---|---|---|
| FDN vs XLU | 0.55 | 0.35 | 0.17 | 1.4 | 37% |
| YYPT TQQQ FTLT | 0.75 | 0.60 | 0.31 | 2.8 | 48% |
| TQQQ For The Long Term | 0.53 | 0.29 | **0.09** | 2.2 | **51%** |
| XLU and JNK (control) | 0.73 | 0.53 | 0.30 | 1.7 | 35% |
| Blend 3x A | 0.77 | 0.60 | 0.31 | 1.0 | 23% |
| Blend 3x B | 0.78 | 0.62 | 0.34 | 1.3 | 28% |
| Blend 3x C | 0.69 | 0.48 | 0.21 | 2.1 | 42% |
| Leveraged Blend 4 | 0.78 | 0.63 | 0.27 | 1.8 | 34% |
| Blend 4 (no 3x) | 0.76 | 0.59 | 0.26 | 0.9 | 21% |
| *Just hold QQQ* | *0.93* | *0.88* | *0.86* | *1.4* | *27%* |
| *Just hold TQQQ* | *0.93* | *0.88* | *0.86* | *4.1* | *53%* |

- **A 20% sleeve in pure 3x accounts for 40–50% of the portfolio's risk.** In practice, the investor
  ends up with a TQQQ portfolio with a core portfolio alongside. With the blends, 20% of the money
  accounts for 21–23% of the risk.
- **The value of the tactical sleeve is in the correlation on the worst days:** 0.1 to 0.3, against
  0.86 for whoever just holds the ETF. That is what reduces the drawdown, for as long as the rules
  keep getting out in time.

**Rebalancing rule** (20% sleeve):

| Sleeve | After-tax CAGR: never | annual | band ±5 p.p. | Max DD: never | annual | band | Largest size the sleeve reached: never | annual | band |
|---|---|---|---|---|---|---|---|---|---|
| FDN vs XLU | 17.7% | 15.1% | 14.3% | −27% | −27% | −27% | 71% | 46% | 25% |
| YYPT TQQQ FTLT | 29.9% | 18.3% | 17.7% | **−50%** | −37% | −36% | **94%** | 37% | 25% |
| Blend 3x A | 14.1% | 13.0% | 13.0% | −26% | −27% | −27% | 50% | 28% | 25% |
| Blend 3x C | 30.3% | 18.3% | 17.5% | −38% | −34% | −34% | 94% | 38% | 25% |
| Blend 4 (no 3x) | 13.0% | 12.4% | 12.4% | −26% | −27% | −27% | 41% | 29% | 25% |

- **"Never rebalance" earns more only because the sleeve swallows the portfolio.** A 20% sleeve in
  3x becomes 94% of net worth; it ceases to be a sleeve.
- **Annual and band give the same result** (a difference of up to 0.8 p.p. of CAGR, in favor of
  annual in the 3x ones, and equal drawdown). The band holds the sleeve size better mid-year; the
  annual one is a single date.
- With annual rebalancing, the sleeve can grow a lot **within** the year: the 20% one in FDN vs XLU
  reached 46% of the portfolio.

**Monte Carlo of the total portfolio** (10 years, 2,000 paths, ~20-day blocks of the daily returns
of the core and the strategy **together**, which preserves the correlation; annual rebalancing,
after tax). Core alone: median CAGR of 10.6% (p5 of 4.3%), median max drawdown of −24%, and a **23%
chance of a drawdown worse than −30%**.

![Portfolio Monte Carlo](figures/fig15_3x_montecarlo.png)

| Sleeve | CAGR median: 10% | 20% | 30% | P(drawdown worse than −30%): 10% | 20% | 30% |
|---|---|---|---|---|---|---|
| FDN vs XLU | 12.8% | 14.9% | 16.7% | 19% | 19% | 24% |
| YYPT TQQQ FTLT | 14.9% | 19.1% | 22.8% | 41% | 56% | 72% |
| TQQQ For The Long Term | 16.5% | 21.8% | 26.6% | 38% | 52% | 72% |
| XLU and JNK (control) | 13.3% | 15.9% | 18.6% | 20% | 21% | 25% |
| **Blend 3x A** | 11.7% | 12.8% | 13.9% | **17%** | **13%** | **11%** |
| Blend 3x B | 12.2% | 13.7% | 15.3% | 21% | 20% | 20% |
| Blend 3x C | 14.6% | 18.4% | 22.0% | 34% | 42% | 52% |
| Leveraged Blend 4 | 13.0% | 15.5% | 17.7% | 24% | 28% | 39% |
| **Blend 4 (no 3x)** | 11.5% | 12.3% | 13.1% | **17%** | **13%** | **11%** |
| *Just hold QQQ* | | *12.1%* | | | *25%* | |
| *Just hold TQQQ* | | *17.5%* | | | *77%* | |

The chance that the portfolio with the sleeve beats the core alone is between 97% and 100% in every
row. **That number is worthless as a forecast:** the Monte Carlo resamples the backtest itself, and
the backtest was chosen because it did well. It only says that, *if* the historical edge is real, it
is large enough to show up within 10 years.

**And if the edge is not real?** I repeated the Monte Carlo removing all of the return edge from the
strategy: it gets the same mean return as the core, but keeps its own volatility and its own
correlation. 20% sleeve:

| 20% sleeve, no edge | Portfolio CAGR median | P(beat the core alone) | P(drawdown worse than −30%) |
|---|---|---|---|
| *Core alone* | *10.6%* | | *23%* |
| FDN vs XLU | 10.1% | 40% | 30% |
| YYPT TQQQ FTLT | 9.2% | 30% | **69%** |
| TQQQ For The Long Term | 9.1% | 30% | **66%** |
| XLU and JNK (control) | 10.1% | 42% | 33% |
| **Blend 3x A** | 10.7% | 56% | **17%** |
| Blend 3x B | 10.5% | 49% | 27% |
| Blend 3x C | 9.7% | 35% | 54% |
| Leveraged Blend 4 | 10.2% | 40% | 42% |
| **Blend 4 (no 3x)** | 10.8% | 60% | **16%** |
| *Just hold TQQQ* | *8.3%* | *23%* | *83%* |

- **This is the test that decides.** If the backtest is right, all of them win. If it is wrong, the
  blends with Blend 4 **do no harm** (same return, slightly smaller drawdown, because they have
  volatility similar to the core's and do not move together with it on the worst days), and the pure
  3x **do**: lower return because of volatility drag, and two or three times the chance of a large
  drawdown.
- The HTML also has the intermediate scenario (half of the historical return).

**Other long-term core portfolios** (20% sleeve, annual rebalancing, after-tax CAGR · Sharpe − rf ·
Max DD):

| Core | Alone | + Blend 4 | + Blend 3x A | + FDN vs XLU | + Blend 3x C |
|---|---|---|---|---|---|
| 70/20/10 VOO/BND/GLD | 10.7% · 0.75 · −29% | 12.4% · 0.84 · −27% | 13.0% · 0.86 · −27% | 15.1% · 0.84 · −27% | 18.3% · 0.92 · −34% |
| 100% VOO | 12.5% · 0.75 · −34% | 13.8% · 0.83 · −31% | 14.4% · 0.84 · −30% | 16.5% · 0.83 · −30% | 19.7% · 0.90 · −37% |
| 60/40 VOO/BND | 9.8% · 0.75 · −27% | 11.7% · 0.85 · −25% | 12.2% · 0.87 · −25% | 14.4% · 0.83 · −25% | 17.6% · 0.92 · −32% |

### 9.7 Recommendation

> This recommendation applies to the 70/20/10 example portfolio. With the investor's portfolio of
> *return stacked* and factor ETFs it changes: see **section 9.8**.

| Decision | Recommendation |
|---|---|
| **Variant** | **Blend 3x A** (20% in each: Simple S&P 500, Pop Bot, Beat V2, QLD FTLT and FDN vs XLU). **Blend 4** without 3x is an equally defensible and simpler choice |
| **Sleeve size** | **20%** of the portfolio (start with 10% in the first year, if preferred) |
| **Execution** | **Manual: signal at the close, order at the next day's open.** No automation needed. A script that prints the orders every night is advisable, because there are 5 rules and ~260 orders a year |
| **Minimum capital** | **US$ 10 thousand in the sleeve**, that is, **~US$ 50 thousand of portfolio** with a 20% sleeve. *Tiered* commission plan |
| **Rebalancing** | **Annual, on the first trading day of January**: bring the sleeve back to 20%. The ±5 p.p. band gives the same result, if the investor prefers to limit the sleeve size mid-year |

**Why Blend 3x A.**
- It is the 3x variant with the best risk-adjusted result on the total portfolio, and the only one in
  which each sleeve step improves return, Sharpe **and** drawdown at the same time.
- Historically (2011–2026), with a 20% sleeve and tax: CAGR of **13.0% against 10.7%** for the core
  alone, Sharpe of 0.86 against 0.75, max drawdown of −27% against −29%, worst year of −12% against
  −17%.
- **If the backtest edge does not exist, it does no harm:** median return of 10.7% against 10.6%,
  and a chance of a drawdown worse than −30% of 17% against 23%. This also holds for a 30% sleeve.
- It went through the simulated 2008 at around zero (+1%), and 20% of the money accounts for 23% of
  the risk.
- Cost of trading with US$ 10 thousand in the sleeve: 0.5 p.p. of the sleeve per year, or 0.1 p.p.
  of the portfolio.

**What to expect, honestly.** Something between "no difference in return, with a slightly smaller
drawdown" and the +2.3 p.p. a year of the history. The difference between Blend 3x A and Blend 4
without 3x is +0.6 p.p. a year on the portfolio, within the noise; the component that sets it apart
(FDN vs XLU) was chosen by looking at the recent period, does not have a better Sharpe than QQQ's
and lost 66% in the simulated 2008. **If the idea of holding TQQQ in the account is uncomfortable,
stay with Blend 4: very little is given up.**

**Why not the pure 3x, despite the higher return.** A 20% sleeve of Blend 3x C took the portfolio to
18.3% a year historically. I do not recommend it as the main choice because:
- with 20% of the money it accounts for 42% of the risk, and increases the portfolio's drawdown
  (from −29% to −34%);
- most of the extra return is leverage: just holding TQQQ in the same sleeve gave 17.2%;
- if the *timing* does not repeat, it worsens the portfolio (median return of 9.7% against 10.6%,
  and a 54% chance of a drawdown worse than −30%, against 23%);
- it depends on automated execution at the close: at the open it loses 16 p.p. a year;
- the only clean test we have of a 3x chosen without peeking at the future (the control) failed.

**If the investor still wants the aggressive version:** Blend 3x C with **at most 10%** of the
portfolio, **automated with MOC**, rebalancing **by ±5 p.p. band** (the 3x sleeve grows fast within
the year) and at least US$ 10 thousand in the sleeve. Historically this gave 14.6% a year, with a
drawdown of −31%. Treat it as a TQQQ position with a brake, not as a validated strategy. Do not use
YYPT or TQQQ FTLT alone: they lose 60% in fast drops such as Covid's.

**What not to do.**
- "Never rebalance": the 3x sleeve becomes 90% of net worth.
- Choosing the variant by the "after the edit" column: that is how the three 3x ones got onto the
  list.
- Trading the blends with less than US$ 10 thousand in the sleeve, or on the *fixed* plan.
- Using this table with a long-term core very different from 70/20/10 (this is the investor's case:
  section 9.8).

### 9.8 With the investor's portfolio: *return stacked* and factor ETFs

After reading section 9.6, the investor said what the real long-term core portfolio is: *return
stacked* ETFs (RSST, GDE, RSSY, RSSX) and factor ETFs (SPMO, AVUV), in three variations still open,
and that the split with the tactical sleeve will be done **through contributions** (70–90% to the
core, 10–30% to the sleeve). I redid the total portfolio with the three. That changes the
recommendation.

| Core | Composition |
|---|---|
| A | 55% GDE, 45% RSST |
| B | 30% RSST, 30% GDE, 20% SPMO, 20% AVUV |
| C | 20% RSST, 10% RSSY, 20% GDE, 10% RSSX, 25% SPMO, 15% AVUV |

Interactive report: `output/portfolio/core/core_portfolio.html` (script `scripts/portfolio/core_portfolio.py`).

**How it was measured, and its limit.** These funds are new: GDE is from 2022, RSST from 2023, RSSY
from 2024, RSSX from 2025. Before launch, I rebuilt each from its components (return = sum of the
exposures − interest on what is leveraged) and, from launch onward, I use the real ETF.

| ETF | Model before launch | Real ETF since | Real CAGR | Model CAGR over the same period | Daily correlation |
|---|---|---|---|---|---|
| GDE | 0.9 × S&P 500 + 0.9 × gold | Mar 2022 | 20.7% | 21.2% | 0.94 |
| RSST | 1 × S&P 500 + 1 × *managed futures* (DBMF; before 2019, average of AQMIX and ASFYX) | Sep 2023 | 16.4% | 22.4% | 0.92 |
| RSSY | 1 × S&P 500 + 1 × futures *carry* (no proxy: zero excess return) | May 2024 | 9.7% | 15.3% | 0.76 |
| RSSX | 1 × S&P 500 + 1 × gold/bitcoin (71% / 29%) | Jun 2025 | 4.6% | 5.7% | 0.99 |
| SPMO | MTUM; before 2013, SPY | Jan 2018 (*) | 16.8% | 11.8% | 0.93 |
| AVUV | VBR | Sep 2019 | 14.7% | 11.6% | 0.97 |

(*) SPMO has existed since 2015, but it hardly traded until 2017 (daily correlation with SPY of
0.1–0.4), so I use the real price only from 2018 onward.

- The model gets **stocks and gold** right and **trend and *carry*** wrong. The real RSST earned 4.6
  p.p. a year less than the model (daily mean) and RSSY, 4.9. I ran everything twice: a "structural"
  model (no drag) and a "calibrated" one (discounting the observed difference over the whole
  history). **No conclusion below changes between the two**; the numbers shown are from the
  structural one.
- In the period in which all the ETFs exist, the modeled portfolio stays close to the real one: core
  B since Sep 2023, 23.8% a year with a drawdown of −21% (real) against 24.0% and −20% (model).
- **Almost all of this core portfolio's history in this section is model.** Treat the return levels
  with suspicion; what is robust is the comparison among sleeves, which are the same on the same
  basis.

**1. The investor's long-term core is already the risk part of the portfolio.**

| Exposure per US$ 1 invested | Stocks | Gold | Trend | *Carry* | Gold/bitcoin | Total |
|---|---|---|---|---|---|---|
| A | 0.94 | 0.50 | 0.45 | | | **1.89** |
| B | 0.97 | 0.27 | 0.30 | | | **1.54** |
| C | 0.98 | 0.18 | 0.20 | 0.10 | 0.10 | **1.56** |

| Feb 2011 → Nov 2026, without the sleeve | CAGR | CAGR after tax (liq.) | Volatility | Sharpe − rf | Max DD | Worst year |
|---|---|---|---|---|---|---|
| A: 55 GDE / 45 RSST | 15.7% | 14.7% | 20.5% | 0.75 | −36% | −12% |
| B: 30 RSST / 30 GDE / 20 SPMO / 20 AVUV | 15.2% | 14.1% | 19.1% | 0.76 | −37% | −10% |
| C: 20 RSST / 10 RSSY / 20 GDE / 10 RSSX / 25 SPMO / 15 AVUV | 18.5% | 17.4% | 20.8% | 0.85 | −37% | −21% |
| *70/20/10 VOO/BND/GLD (report)* | 11.6% | 10.7% | 14.1% | 0.75 | −29% | −17% |
| *100% SPY* | 13.4% | 12.4% | 16.9% | 0.74 | −34% | −18% |
| *100% QQQ* | 17.8% | 16.7% | 21.0% | 0.82 | −35% | −32% |

- It has QQQ's volatility (19–21% a year) and a max drawdown of −36% to −37% (Covid, March 2020:
  stocks, gold and trend fell together for a few weeks). In the 10-year Monte Carlo, the chance of a
  drawdown worse than −30% is **54–65%**, against 23% for the 70/20/10 in section 9.6.
- In return, it earns more than the S&P 500, and 2022 cost cores A and B little (−11% and −9%,
  against −18% for the S&P and −32% for QQQ), because trend rose that year.
- Core C's higher return comes **entirely from bitcoin** within the RSSX model: swapping bitcoin for
  gold, it earns the same 15.2% a year as B. Do not count on it.

**2. With this core, Blend 4 and Blend 3x A stop being "high risk": they become the stabilizer.**
Annual rebalancing, after tax; each cell is after-tax CAGR (liquidated) · Sharpe − rf · max
drawdown.

| Sleeve in… (core B) | 10% | 20% | 30% | Share of risk at 20% | Beta vs the core |
|---|---|---|---|---|---|
| *Core B without the sleeve* | *14.1% · 0.76 · −37%* | | | | |
| Blend 4 (no 3x) | 14.6% · 0.80 · −35% | 15.1% · 0.83 · −33% | 15.5% · 0.87 · −31% | 16% | 0.66 |
| Blend 3x A | 14.9% · 0.81 · −35% | 15.6% · 0.85 · −33% | 16.4% · 0.89 · −31% | 17% | 0.73 |
| **Leveraged Blend 4** | 16.0% · 0.82 · −36% | 17.9% · 0.87 · −36% | 19.8% · 0.90 · −35% | 27% | 1.24 |
| Blend 3x B | 15.3% · 0.81 · −35% | 16.5% · 0.86 · −34% | 17.7% · 0.89 · −33% | 21% | 0.95 |
| FDN vs XLU | 16.1% · 0.82 · −35% | 17.8% · 0.85 · −33% | 19.4% · 0.86 · −31% | 28% | 1.03 |
| Blend 3x C | 17.6% · 0.85 · −38% | 21.0% · 0.91 · −39% | 24.2% · 0.95 · −40% | 34% | 1.57 |
| TQQQ For The Long Term | 19.0% · 0.88 · −40% | 23.5% · 0.92 · −43% | 27.9% · 0.95 · −47% | 42% | 1.73 |
| *Just hold QQQ* | 14.4% · 0.77 · −36% | 14.7% · 0.79 · −35% | 15.0% · 0.80 · −34% | 20% | 0.95 |
| *Just hold QLD (2x)* | 15.8% · 0.78 · −38% | 17.3% · 0.79 · −40% | 18.9% · 0.79 · −41% | 34% | 1.88 |
| *Just hold TQQQ (3x)* | 17.1% · 0.78 · −41% | 20.0% · 0.79 · −44% | 22.6% · 0.80 · −48% | 45% | 2.81 |

- Blend 4 and Blend 3x A have volatility equal to or lower than the core's (17–19% against 19%) and
  a beta of 0.7 against it. Each sleeve step **reduces** the portfolio's drawdown (from −37% to −33%
  with 20%) and adds 1.0 to 1.5 p.p. of return. It is a defensive sleeve, and not the high-risk bet
  the investor described.
- **Leveraged Blend 4 is the one that fills the "high risk, high reward" role without worsening the
  portfolio.** It is the same four signals as Blend 4, one leverage step up (QQQ→QLD, QLD→TQQQ,
  SPY→SSO). With 20%: after-tax CAGR from 14.1% to **17.9%**, Sharpe from 0.76 to 0.87, and the max
  drawdown does not increase (−36% against −37%). On the 70/20/10 core it was just "one more
  option"; here it stands out because the base already has the volatility that it adds.
- The pure 3x (Blend 3x C, TQQQ FTLT) earn more and increase the drawdown (−39% to −43% with 20%).
- Just holding TQQQ in the sleeve gives 20.0% a year with a drawdown of −44%, and a worse Sharpe than
  any sleeve with a rule.

**3. The test that decides: what if the backtest edge does not exist?** Joint 10-year Monte Carlo,
annual rebalancing, after tax. "No edge" = the sleeve earns on average the same as the core, with
its own volatility and correlation.

| 20% sleeve (core B) | Median 10-year return, historical | Median return, **no edge** | Chance of beating the core, no edge | Chance of drawdown worse than −30%, no edge |
|---|---|---|---|---|
| *Core B without the sleeve* | *13.9%* | *13.9%* | | *54%* |
| Blend 4 (no 3x) | 15.0% | 14.4% | 70% | 43% |
| Blend 3x A | 15.5% | 14.3% | 64% | 44% |
| **Leveraged Blend 4** | 18.1% | 13.8% | 46% | 59% |
| Blend 3x B | 16.5% | 14.1% | 56% | 50% |
| FDN vs XLU | 17.5% | 13.6% | 44% | 54% |
| Blend 3x C | 21.1% | 13.2% | 37% | 69% |
| TQQQ For The Long Term | 24.4% | 12.4% | 32% | 78% |
| *Just hold QQQ* | 14.7% | 14.1% | 64% | 51% |
| *Just hold QLD (2x)* | 17.4% | 12.9% | 32% | 74% |
| *Just hold TQQQ (3x)* | 19.9% | 11.5% | 23% | 90% |

- Blend 4 and Blend 3x A keep helping even with no edge: equal or slightly higher return and a 10
  p.p. lower chance of a large drawdown.
- **Leveraged Blend 4 comes out neutral:** same median return and a 6 p.p. higher chance of a large
  drawdown. It is the profile of a reasonable risk bet: it gains a lot if the backtest is half
  right, and costs almost nothing if it is not.
- The pure 3x and idle TQQQ **worsen** the portfolio without the edge: 0.7 to 2.4 p.p. less median
  return and a 69–90% chance of a drawdown worse than −30%.

**The three cores** (20% sleeve, annual rebalancing, after-tax CAGR · Sharpe − rf · Max DD). The
conclusions are the same in all three.

| Core | Alone | + Blend 4 | + Blend 3x A | + Leveraged Blend 4 | + Blend 3x C | + just hold TQQQ |
|---|---|---|---|---|---|---|
| A: 55 GDE / 45 RSST | 14.7% · 0.75 · −36% | 15.5% · 0.82 · −32% | 16.1% · 0.84 · −32% | 18.4% · 0.86 · −35% | 21.4% · 0.90 · −39% | 20.4% · 0.80 · −44% |
| B: 30 RSST / 30 GDE / 20 SPMO / 20 AVUV | 14.1% · 0.76 · −37% | 15.1% · 0.83 · −33% | 15.6% · 0.85 · −33% | 17.9% · 0.87 · −36% | 21.0% · 0.91 · −39% | 20.0% · 0.79 · −44% |
| C: with RSSY and RSSX | 17.4% · 0.85 · −37% | 17.7% · 0.91 · −33% | 18.3% · 0.92 · −33% | 20.5% · 0.93 · −36% | 23.5% · 0.97 · −40% | 22.2% · 0.84 · −45% |

**4. Allocating through contributions.** I simulated starting from zero, with US$ 1,000 a month from
Feb 2011 to Nov 2026, core B. "IRR" is the annual return on the money contributed, after tax,
liquidated at the end. Three rules: always split each contribution 80/20; send the contribution to
whichever side is below target; and the latter plus one sale a year to return to 20%.

| 20% target sleeve (core B) | Rule | IRR after tax | Sleeve at the end | Max sleeve | Max drawdown of the unit value |
|---|---|---|---|---|---|
| *Core B alone* | — | *15.1%* | | | *−37%* |
| Blend 4 (no 3x) | contribution always 80/20, never sells | 16.3% | 26% | 30% | −32% |
| Blend 4 (no 3x) | contribution to the lagging side, never sells | 16.2% | 22% | 26% | −33% |
| Blend 4 (no 3x) | contribution to the lagging side + annual sale | 16.2% | 21% | 26% | −33% |
| Blend 3x A | contribution always 80/20, never sells | 17.3% | 33% | 35% | −32% |
| Blend 3x A | contribution to the lagging side, never sells | 17.1% | 27% | 30% | −33% |
| Blend 3x A | contribution to the lagging side + annual sale | 17.0% | 22% | 26% | −33% |
| **Leveraged Blend 4** | contribution always 80/20, never sells | 22.6% | 58% | 62% | −35% |
| **Leveraged Blend 4** | contribution to the lagging side, never sells | 20.5% | 42% | 47% | −35% |
| **Leveraged Blend 4** | contribution to the lagging side + annual sale | 19.1% | 21% | 28% | −36% |
| Blend 3x C | contribution always 80/20, never sells | 34.8% | 87% | 87% | −41% |
| Blend 3x C | contribution to the lagging side, never sells | 30.7% | 77% | 78% | −40% |
| Blend 3x C | contribution to the lagging side + annual sale | 23.2% | 25% | 36% | −39% |

- **With a calm sleeve (Blend 4, Blend 3x A), contributions are enough.** Without ever selling, the
  sleeve ends at 22–33% and the IRR is equal to or slightly better than that of rebalancing by
  selling, because it does not bring tax forward. Sending the contribution to the lagging side keeps
  the sleeve closer to the target.
- **With a leveraged sleeve, they are not enough.** Leveraged Blend 4 ends at 42–58% of net worth
  with no selling; Blend 3x C, at 77–87%. The IRR is higher, but the investor no longer has the
  portfolio they designed: the sleeve takes over the result. That calls for the annual sale.
- **Caveat:** this depends on the size of the contribution relative to net worth. In the first years
  the contribution rebalances everything; after 10 years it is 1% of net worth and barely moves the
  proportion. Someone who starts with large net worth needs the annual sale sooner.

**Revised recommendation for the investor's core portfolio.**

| Decision | With 70/20/10 (section 9.7) | With the investor's core |
|---|---|---|
| **Variant** | Blend 3x A or Blend 4 | **Leveraged Blend 4**, if the sleeve's goal is return. Blend 3x A or Blend 4, if the goal is to reduce the drawdown |
| **Size** | 20% | **20%** (the middle of the 10–30% range). With 30% the leveraged one becomes 40% of the risk |
| **Execution** | manual, close → open | same: **manual, signal at the close, order at the open**. MOC yields ~0.7 p.p. more a year on the portfolio with the leveraged one (3.6 p.p. on the sleeve, section 9.3); worth automating later, not a condition |
| **Rebalancing** | annual, in January | **contributions to the side below target all year + annual sale in January** of whatever goes above 20%. With Blend 4 or 3x A, contributions only |
| **Aggressive version** | Blend 3x C ≤ 10%, MOC, band | same: Blend 3x C with 10–20%, **automated with MOC** and a mandatory annual sale |

**What to expect, honestly.** Between "no difference in return, with a bit more fluctuation" and the
+3.8 p.p. a year of the history. The leveraged Blend 4 alone made 32% a year after tax since 2011,
with a drawdown of −37%; in the simulated 2008, +31% (section 9.4). It inherits all of Blend 4's
caveats: it was chosen by looking at the period that we later use to evaluate it, and what makes it
earn more than QQQ is leverage. What makes it acceptable is the "no edge" test, not the backtest.

**Three warnings about the long-term core itself** (not the question asked, but it weighs more than
the choice of sleeve, because it is 70–90% of the money):
- GDE, RSST, RSSY and RSSX are 1.5 to 4.5 years old. The real RSST ended up 4.6 p.p. a year behind
  what the components suggest; it may be the period, it may be the implementation.
- In March 2020 the "stacking" did not protect: the modeled drawdown was larger than the S&P 500's
  (−37% against −34%). The diversification showed up in 2022, not in Covid.
- Adding the core and the leveraged sleeve, the portfolio reaches 1.6–1.9 of exposure per US$ 1. It
  is a legitimate choice, provided it is a conscious one.

### 9.9 Telltale: does the strategy end with more money than the benchmark?

The question: if the strategy falls 80% along the way and the benchmark only 30%, but in the end it
has 5 times the benchmark's net worth, "it was worth it". With what probability does that happen?
The measure is the **telltale**: the strategy's equity divided by the benchmark's equity (QQQ or
SPY), starting at 1. Above 1 the strategy is ahead; a rising line means it is winning over that
stretch.

Script: `scripts/portfolio/telltale.py`. Outputs in `output/portfolio/telltale/`.

#### How it was measured

1. **Long history.** From 2011 to today there are only 15.8 years, and it was one of the best
   periods in QQQ's history. To have windows of 15, 20 and 30 years (and to include 2000–2002 and
   2008), I ran the same rules since **January 1987**, reconstructing what did not exist:

   | Asset | Reconstructed with | Real CAGR over the overlap | Model CAGR | Daily correlation |
   |---|---|---:|---:|---:|
   | QLD (2x QQQ) | 2 × QQQ − interest − 1.86% p.a. | 23.4% | 23.2% | 0.995 |
   | TQQQ (3x QQQ) | 3 × QQQ − 2 × interest − 2.90% p.a. | 38.6% | 37.8% | 0.999 |
   | SSO (2x S&P) | 2 × SPY − interest − 1.75% p.a. | 14.9% | 14.7% | 0.994 |
   | UPRO (3x S&P) | 3 × SPY − 2 × interest − 2.56% p.a. | 30.9% | 30.7% | 0.998 |
   | PSQ (−1x QQQ) | −QQQ + 2 × interest − 0.96% p.a. | −16.0% | −16.0% | 0.993 |
   | SQQQ (−3x QQQ) | −3 × QQQ + 4 × interest − 1.49% p.a. | −51.8% | −52.0% | 0.999 |
   | TLT | Vanguard fund VUSTX | 3.5% | 3.6% | 0.98 |
   | IEF | fund VFITX; before Oct 1991, a 7–10-year bond at par with the Treasury yield (FRED) | 3.5% | 3.2% / 3.0% | 0.94 / 0.97 |
   | SHY | fund VFISX; before Oct 1991, a 2-year bond at par (FRED) | 2.0% | 2.2% / 2.0% | 0.81 / 0.91 |
   | BND | fund VBMFX | 2.9% | 2.9% | 0.83 |
   | BIL, SHV | 3-month T-bill (FRED) | | | |
   | QQQ before Mar 1999, SPY before Jan 1993 | testfol.io simulated total-return series (close only) | | | |

   The QLD I reconstructed earns 10.4% a year between 1988 and 2006; testfol.io's simulated series
   for the same period earns 10.7%, with a daily correlation of 0.9997.

2. **Execution where there is no opening price.** The study's rule is "signal at the close, order at
   the next day's open". Before April 1999 there is no real QQQ open, so I ran two hypotheses: the
   order goes out **at the close of the signal day itself** or **at the next day's close**. Where
   the real open exists (1999 onward) the width of that gap can be measured:

   | Strategy, Apr 1999 → | Real open (CAGR) | Signal close | Next close |
   |---|---:|---:|---:|
   | Blend 4 (no 3x) | 21.3% | 23.0% | 14.7% |
   | Leveraged Blend 4 | 34.5% | 37.1% | 22.7% |
   | TQQQ FTLT | 71.6% | 86.2% | 28.1% |

   The real open falls between the two and closer to the first. For 1987–1999 I show both and, when
   I need a single number, I use **the worse of the two**.

3. **Three samples.** The longer, the less real:
   - **1987 →** (39.9 years): everything above; it is the only one that allows 30-year windows.
   - **Apr 1999 →** (27.7 years): real QQQ and SPY, with a real open; leveraged ones modeled until
     2006/2010 and fixed income via funds until 2002/2007.
   - **Feb 2011 →** (15.8 years): all ETFs real.

4. **Rolling windows.** For each horizon (3, 5, 10, 15, 20 and 30 years), a window starting on the
   first trading day of each month: 443 windows of 3 years and 119 of 30 years in the 1987 sample.
   In each one, the final ratio = (strategy growth) ÷ (benchmark growth). In addition, **every
   (entry month, exit month) pair**: 51 thousand pairs with at least 1 year in the 1999 sample.

5. **Monte Carlo.** Block resampling (≈ 6 months and ≈ 1 month) of the daily returns of the
   strategy and the benchmark **together**, 3,000 paths per horizon, in three scenarios: the edge
   stays the same as in the history; **half** of the mean excess return over the benchmark
   disappears; **all** of the excess disappears (the strategy gets the same mean daily return as
   the benchmark, but keeps its own volatility).

6. **Tax.** The main tables are pre-tax, because the telltale compares two gross curves. The
   after-tax version compares the strategy paying 15% every year with the benchmark paying 15% of
   the gain at the end of the window. It changes little and is noted where it matters.

**What this does not resolve.** The strategies were chosen by looking at 2008–2026. The period
1987–2007 was never seen in the selection, so it is a real test, but with instruments that did not
exist: nobody could have traded a 3x ETF in 2000. And 20-year windows taken from 40 years of
history overlap almost entirely: there are two independent observations, not 239.

#### The benchmark falls too

| Pre-tax | CAGR Apr 1999 → | Max DD | CAGR 1987 → | Max DD | CAGR Feb 2011 → | Max DD |
|---|---:|---:|---:|---:|---:|---:|
| QQQ | 10.1% | **−83%** | 14.2% | −83% | 17.8% | −35% |
| SPY | 8.3% | −55% | 10.9% | −55% | 13.4% | −34% |
| **Blend 4 (no 3x)** | 21.3% | −37% | 20.5–21.2% | −37% | 21.6% | −21% |
| **Leveraged Blend 4** | 34.5% | −62% | 32.6–33.5% | −62% | 37.2% | −37% |
| YYPT TQQQ FTLT | 46.6% | −85% | 39.6–40.1% | −85% | 50.4% | −64% |
| TQQQ FTLT | 71.6% | −84% | 45.2–50.6% | −89% to −94% | 62.1% | −68% |
| Just hold QLD (2x) | 8.7% | −99% | 16.2% | −99% | 28.8% | −64% |
| Just hold TQQQ (3x) | 0.6% | −99.9% | 11.2% | −99.9% | 35.6% | −82% |

The investor's example assumes a benchmark that falls 30%. In the long history QQQ fell **83%**
(2000–2002) and SPY 55% (2008). The −62% drawdown of the leveraged Blend 4 happened in that same
period, in which QQQ lost 83%; between 2000-03-27 and 2002-10-09 Blend 4 without 3x ended at +7% and
the leveraged one at −29%. That is: in both blends the max drawdown was **smaller** than the
benchmark's, not three times larger. The case "falls far more and ends far above" is that of the
pure 3x (TQQQ FTLT, YYPT), and their returns before 2011 (71.6% a year) should not be taken
literally: they are "buy the dip" rules applied to a TQQQ that did not exist, in the most volatile
period of the sample.

#### The curves

![Telltale against QQQ](figures/fig17_telltale_curves.png)

- **Blend 4 (no 3x): 8.6 to 10.8 times QQQ since 1987**, but it stayed **behind QQQ from 1987 until
  2001**. At the bottom, in September 2000, it had half of QQQ's net worth (telltale of 0.44 to
  0.51). The whole edge came from three episodes: 2000–2002, 2008 and 2022. Between them the line
  is flat or falls a little. Since 2011: 1.65 times QQQ.
- **Leveraged Blend 4: 385 to 508 times.** It also rises in bull markets, because it carries more
  exposure. Worst telltale drawdown: −40% to −48%. Longest period without a new high against QQQ: 8
  years (1987–1995, partly reconstructed) and 4.1 years since 1999.
- **Just holding QLD: 2.1 times in 40 years, and today it is still below the March 2000 peak**
  against QQQ (26.6 years). Just holding TQQQ: 0.41 times. The telltale of both fell 95% and 99.9%.

#### Rolling windows: in how many did the strategy end ahead?

Against **QQQ**, pre-tax. In the 1987 sample, the worse of the two execution hypotheses.

| Strategy | Sample | 3 years | 5 years | 10 years | 15 years | 20 years | 30 years |
|---|---|---:|---:|---:|---:|---:|---:|
| **Blend 4 (no 3x)** | 1987 → | 51% | 59% | 76% | 100% | 100% | 100% |
| | Apr 1999 → | 65% | 75% | 82% | 100% | 100% | |
| | Feb 2011 → | 70% | 78% | 83% | 100% | | |
| **Leveraged Blend 4** | 1987 → | 87% | 92% | 100% | 100% | 100% | 100% |
| | Apr 1999 → | 94% | 100% | 100% | 100% | 100% | |
| | Feb 2011 → | 100% | 100% | 100% | 100% | | |
| TQQQ FTLT | 1987 → | 69% | 78% | 88% | 99.7% | 100% | 100% |
| | Apr 1999 → | 88% | 99% | 100% | 100% | 100% | |
| | Feb 2011 → | 97% | 100% | 100% | 100% | | |
| YYPT TQQQ FTLT | 1987 → | 79% | 86% | 95% | 100% | 100% | 100% |
| | Apr 1999 → | 92% | 99% | 100% | 100% | 100% | |
| Just hold QLD (2x) | 1987 → | 67% | 65% | 65% | **41%** | **28%** | 83% |
| | Apr 1999 → | 64% | 65% | 82% | 80% | 76% | |
| | Feb 2011 → | 90% | 100% | 100% | 100% | | |
| Just hold TQQQ (3x) | 1987 → | 60% | 61% | 59% | **38%** | **26%** | **0%** |
| | Apr 1999 → | 59% | 62% | 74% | 76% | 72% | |
| | Feb 2011 → | 82% | 97% | 100% | 100% | | |

Windows per horizon: 443, 419, 359, 299, 239 and 119 (1987); 296, 272, 212, 152 and 92 (1999); 154,
130, 70 and 10 (2011).

![Rolling windows](figures/fig18_telltale_windows.png)

How much more (or less) money, in the 1987 sample (median and worst window; worse of the two
hypotheses):

| Final net worth ÷ QQQ | 3 years | 5 years | 10 years | 15 years | 20 years | 30 years |
|---|---:|---:|---:|---:|---:|---:|
| **Blend 4 (no 3x)**, median | 1.00 | 1.06 | 1.92 | 3.25 | 6.8 | 6.8 |
| worst window | 0.67 | 0.65 | 0.60 | 1.24 | 2.4 | 5.2 |
| **Leveraged Blend 4**, median | 1.48 | 2.21 | 6.5 | 13.6 | 49 | 190 |
| worst window | 0.55 | 0.66 | 1.10 | 3.0 | 8.6 | 69 |
| TQQQ FTLT, median | 1.93 | 4.6 | 30 | 115 | 854 | 7,143 |
| worst window | 0.09 | 0.09 | **0.05** | 0.87 | 7.4 | 212 |
| Just hold QLD, median | 1.21 | 1.27 | 1.42 | 0.70 | 0.62 | 1.54 |
| worst window | 0.09 | 0.12 | 0.09 | 0.18 | 0.24 | 0.73 |
| Just hold TQQQ, median | 1.33 | 1.31 | 1.34 | 0.13 | 0.08 | 0.34 |
| worst window | 0.004 | 0.007 | 0.003 | 0.009 | 0.015 | 0.075 |

Against **SPY** the percentages are higher (1987 →, 3/5/10/15/20/30 years): Blend 4
82/92/96/100/100/100; leveraged Blend 4 89/95/100/100/100/100; TQQQ FTLT 72/80/90/100/100/100; just
hold QLD 69/74/67/52/57/100; just hold TQQQ 62/63/64/39/27/42.

**After tax** (strategy paying 15% a year, QQQ paying at the end) it barely changes: Blend 4
51/56/75/99/100/100; leveraged Blend 4 85/91/99/100/100/100.

**Every start × end pair** (not just fixed-size windows):

![Every start × end pair](figures/fig19_telltale_start_end.png)

Of all the pairs since 1987, Blend 4 ends ahead of QQQ in 80%, the leveraged one in 95% and "just
hold TQQQ" in 42%. Blend 4's orange is all in one place: whoever entered before 2000 and left
before 2001. The "just hold TQQQ" one is almost everything that started before 2000, no matter when
it left.

#### Monte Carlo: what if the future shuffles the past?

Chance of ending with more money than **QQQ**, pre-tax, ≈ 6-month blocks. In each cell: 1987 sample
(worse of the two hypotheses) / Apr 1999 sample.

| Scenario | Strategy | 3 years | 5 years | 10 years | 15 years | 20 years | 30 years |
|---|---|---:|---:|---:|---:|---:|---:|
| **Edge same as the history** | Blend 4 (no 3x) | 55 / 72% | 63 / 79% | 75 / 91% | 83 / 95% | 87 / 98% | 93 / 99% |
| | Leveraged Blend 4 | 88 / 95% | 94 / 98% | 98 / 100% | 99 / 100% | 100 / 100% | 100 / 100% |
| | TQQQ FTLT | 75 / 92% | 81 / 96% | 89 / 99% | 93 / 100% | 96 / 100% | 98 / 100% |
| | Just hold QLD | 61 / 55% | 61 / 51% | 61 / 48% | 62 / 47% | 62 / 46% | 64 / 43% |
| | Just hold TQQQ | 55 / 49% | 52 / 45% | 48 / 37% | 47 / 32% | 45 / 30% | 43 / 26% |
| **Half of the excess goes away** | Blend 4 (no 3x) | 44 / 52% | 52 / 62% | 63 / 74% | 70 / 81% | 72 / 84% | 79 / 90% |
| | Leveraged Blend 4 | 61 / 67% | 66 / 74% | 74 / 84% | 79 / 90% | 83 / 93% | 89 / 96% |
| | TQQQ FTLT | 47 / 57% | 49 / 62% | 51 / 70% | 50 / 74% | 51 / 78% | 52 / 83% |
| | Just hold QLD | 45 / 44% | 41 / 39% | 34 / 29% | 30 / 24% | 28 / 21% | 21 / 16% |
| | Just hold TQQQ | 38 / 36% | 32 / 30% | 23 / 19% | 18 / 14% | 14 / 10% | 8 / 6% |
| **All of the excess goes away** | Blend 4 (no 3x) | 37 / 42% | 45 / 49% | 53 / 55% | 54 / 56% | 56 / 57% | 58 / 61% |
| | Leveraged Blend 4 | 33 / 33% | 34 / 35% | 29 / 32% | 26 / 29% | 23 / 26% | 19 / 22% |
| | TQQQ FTLT | 24 / 25% | 22 / 22% | 15 / 15% | 10 / 9% | 7 / 7% | 3 / 2% |
| | Just hold QLD | 28 / 30% | 22 / 23% | 13 / 13% | 7 / 7% | 5 / 5% | 2 / 2% |
| | Just hold TQQQ | 21 / 23% | 14 / 16% | 7 / 6% | 3 / 3% | 1 / 1% | 0 / 0% |

With ≈ 1-month blocks and against SPY the numbers change by a few points
(`output/portfolio/telltale/mc.csv`).

In the historical scenario, how much money (1987 sample, 10 years): Blend 4 ends with 1.6 times
QQQ at the median and 0.7 times in the worst 5% of cases; the leveraged one, 4.3 times at the median
and 1.3 times in the worst 5%; TQQQ FTLT, 10 times at the median and 0.5 times in the worst 5%. The
chance of ending with **less than half** of QQQ over 10 years is ≈ 0% for the blends, 3–5% for
TQQQ FTLT, 17% for "just hold QLD" and 37% for "just hold TQQQ".

![How much of the edge has to survive](figures/fig20_telltale_edge.png)

**The last row of the table is the one that matters most.** If the strategy earns on average the same
as QQQ per day, but keeps its own volatility, whoever fluctuates more ends up behind, because
volatility eats compounded return. Therefore:
- **Blend 4 without 3x** fluctuates less than QQQ: with no edge at all, it is a coin flip
  (53–61%).
- **Leveraged Blend 4** needs about **20%** of the historical excess to survive (some 5 of the 23.6
  p.p. a year) to pass 50% over 10 years. With half, 83%.
- **TQQQ FTLT** needs some **35%** of its excess, which is 67 p.p. a year and will not repeat. With
  no edge, it loses to QQQ in 85% of cases over 10 years.
- **Just holding QLD or TQQQ** does not pass 50% even with 100% of the historical return of the 1999
  sample.

Section 8.2 showed that, once published, the symphonies lose most of their edge. So the "half" and
"nothing" scenarios are not pessimism, they are the typical case.

#### Total portfolio: 55 GDE / 45 RSST + sleeve, against QQQ and SPY

Here the sample is only Feb 2011 → (RSST and GDE before launch follow the structural model of
section 9.8), with annual rebalancing. Windows: 154, 130, 70 and 10.

| In how many windows it ended ahead (pre-tax) | Against | 3 years | 5 years | 10 years | 15 years | Final telltale |
|---|---|---:|---:|---:|---:|---:|
| 55/45 core alone | QQQ | 34% | 27% | **7%** | 0% | 0.76 |
| | SPY | 69% | 69% | 93% | 100% | 1.38 |
| + 25% Blend 4 (no 3x) | QQQ | 36% | 42% | 23% | 30% | 0.94 |
| | SPY | 77% | 89% | 100% | 100% | 1.70 |
| | core alone | 89% | 100% | 100% | 100% | 1.24 |
| **+ 25% leveraged Blend 4** | QQQ | 63% | 68% | **89%** | 100% | 1.59 |
| | SPY | 99% | 100% | 100% | 100% | 2.90 |
| | core alone | 100% | 100% | 100% | 100% | 2.10 |
| + 25% Blend 3x C | QQQ | 85% | 98% | 100% | 100% | 2.77 |
| | SPY | 99% | 100% | 100% | 100% | 5.04 |
| | core alone | 100% | 100% | 100% | 100% | 3.65 |

After tax, the leveraged Blend 4 line against QQQ stands at 58% / 55% / 81% / 100%.

![Total portfolio telltale](figures/fig21_telltale_portfolio.png)

- **The 55/45 core alone beat SPY and lost to QQQ:** 0.76 times QQQ in 15.8 years (about 1.7 p.p. a
  year less), ahead in only 7% of the 10-year windows. It is not a defect: it has no Nasdaq, and
  this was the Nasdaq's period.
- **With 25% of leveraged Blend 4 the portfolio passes QQQ:** 1.59 times, ahead in 89% of the
  10-year windows, with a max drawdown equal to that of the core alone (−35% against −36%).
- In the Monte Carlo with the historical edge, the chance of beating QQQ over 10 / 20 / 30 years is
  31% / 25% / 20% for the core alone, 82% / 91% / 96% with 25% of leveraged Blend 4 and 97% / 100% /
  100% with 25% of Blend 3x C. With the **sleeve with no edge**, the portfolio beats the core alone
  in 49% of cases: a coin flip.
- **Be careful with this sample.** In 2011–2026 even "25% just holding TQQQ" beats QQQ in 100% of
  the 10-year windows. The long-history table shows what happens to that when 2000 or 2008 enter
  the picture.

#### Answer

1. **Historically, it was worth it.** The leveraged Blend 4 ended with more money than QQQ in every
   window of 10 years or more since 1987, and in 87–94% of the 3-year ones. Blend 4 without 3x, in
   every one of 15 years or more.
2. **The real cost was time behind the benchmark, not drawdown.** The blends' drawdown was smaller
   than QQQ's. The hard part is something else: Blend 4 without 3x spent 13 years behind QQQ in the
   1990s, and in 3- to 5-year windows it wins only a bit more than half the time. It only "pays"
   when a big drawdown comes.
3. **Leverage alone is not enough.** Just holding QLD or TQQQ lost to QQQ in most of the 15- and
   20-year windows since 1987. What made the difference was getting out in drawdowns, not the 2x or
   3x.
4. **The forward probability depends on how much of the edge survives.** Between "all" and
   "nothing", the chance of the leveraged Blend 4 beating QQQ over 10 years goes from 98–100% to
   29–32%. With half, 74–84%. The version without 3x varies less: from 75–91% to 53–55%.
5. **For the investor's portfolio**, the sleeve is what puts the total ahead of QQQ. Without it, the
   55/45 core beats SPY and loses to QQQ.

### 9.10 Rebalancing: once a year, ±5 p.p. band, or both?

With the sleeve between 20% and 30%, the target is **25%** and the band is **±5 p.p.** I tested five
rules on the 55 GDE / 45 RSST core, from Feb 2011 to Nov 2026 (new rule in the simulator:
`annual_band` and `annual_tol`, with tests):

- **never**: each side follows its own path;
- **annual**: on the first trading day of January the sleeve goes back to 25%, wherever it is;
- **annual, only if it left the band**: looks in January and acts only if the sleeve is outside
  20–30%;
- **band**: looks every day and returns to 25% as soon as the sleeve leaves 20–30%;
- **annual + band**: both together.

**Leveraged Blend 4, 25% target, no contributions (after tax):**

| Rule | CAGR after tax | Sharpe | Max DD | Sleeve (min–max) | Days outside 20–30% | Rebalances per year | Traded per year | Tax paid (% of final net worth) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Never | 23.1% | 0.92 | −34% | 22–77% | 84% | 0 | 0 | 13.2% |
| Annual | 19.3% | 0.88 | −35% | 21–34% | 12% | 0.95 | 2.5% | 6.5% |
| Annual, only if it left the band | 19.4% | 0.88 | −35% | 22–35% | 27% | 0.38 | 2.2% | 6.5% |
| **±5 p.p. band** | 19.2% | 0.88 | −35% | **20–30%** | **0%** | **0.51** | 2.3% | 6.3% |
| Annual + band | 19.3% | 0.88 | −35% | 20–30% | 0% | 1.52 | 4.8% | 6.7% |

![Sleeve weight under each rule](figures/fig22_rebalancing.png)

**With more aggressive sleeves (25% target):**

| Sleeve | Rule | CAGR after tax | Max DD | Sleeve (min–max) | Rebalances per year | Traded per year |
|---|---|---:|---:|---:|---:|---:|
| Blend 3x C | Annual | 23.0% | −39% | 17–43% | 0.95 | 4.3% |
| | Annual, only if it left the band | 23.5% | −40% | 17–47% | 0.44 | 4.2% |
| | ±5 p.p. band | 22.2% | −39% | 20–30% | 1.2 | 6.6% |
| | Annual + band | 22.4% | −39% | 20–30% | 2.3 | 10.3% |
| TQQQ FTLT | Annual | 26.2% | −45% | 14–67% | 0.95 | 6.0% |
| | Annual, only if it left the band | 26.7% | −46% | 14–67% | 0.51 | 5.2% |
| | ±5 p.p. band | 25.7% | −44% | 20–30% | 3.0 | 18.4% |
| | Annual + band | 25.6% | −44% | 20–30% | 3.7 | 18.8% |

**Monte Carlo (10 years, 2,000 paths, leveraged Blend 4 with a 25% target):**

| Rule | CAGR median (historical) | P(drawdown worse than −40%) | CAGR median (sleeve with no edge) | P(drawdown worse than −40%) |
|---|---:|---:|---:|---:|
| Core alone | 14.5% | 20% | 14.5% | 20% |
| Never | 21.9% | 17% | 14.4% | 23% |
| Annual | 19.6% | 15% | 14.5% | 23% |
| Annual, only if it left the band | 19.8% | 15% | 14.4% | 23% |
| ±5 p.p. band | 19.5% | 15% | 14.5% | 24% |
| Annual + band | 19.5% | 15% | 14.5% | 24% |

**Reading.**
- **Among the rules that rebalance, return and drawdown are equal.** The difference among annual,
  band and both together is 0.2 p.p. a year and zero drawdown, in the history and in the Monte
  Carlo. There is no "better" rule on return. The choice is operational.
- **"Both" adds nothing:** same return, same drawdown, three times as many trades (1.5 against 0.5
  a year) and twice the money traded. The January rebalance touches the sleeve when it is already
  inside the band.
- **The band alone is the one that delivers what was asked** (sleeve always between 20% and 30%)
  with fewer trades: 8 in 16 years. The annual one lets the sleeve reach 34%, and it is outside the
  range on 12% of days.
- **The more aggressive the sleeve, the more the band works:** with Blend 3x C it fires 1.2 times a
  year and with TQQQ FTLT 3 times, trading 18% of the portfolio a year and costing 0.5 to 0.8 p.p.
  of return. In return, it keeps the sleeve from going to 43% or 67% mid-year. With these sleeves
  the band stops being a convenience and becomes risk control.
- **"Never" earns more in the history (23.1%) because the sleeve becomes 77% of the portfolio.** It
  is no longer the portfolio that was designed; with the sleeve with no edge, the result is worse
  on risk and equal on return.
- **Tax:** equal across the rules (6.3% to 6.7% of final net worth). Selling the sleeve to rebalance
  creates almost no new tax, because the strategy already realizes all its gain every year. What
  creates tax is selling the **core** to rebuild the sleeve after a drawdown.

**With monthly contributions** (US$ 1,000 a month, always to the side below target), selling becomes
even rarer: the band fires 0.38 times a year and "annual, only if it left" 0.19 times, with the same
return (IRR of 20.7% to 20.9% after tax) and the same drawdown.

**Recommendation.** Use the **band**, with no fixed date:
1. Target of **25%**, limits at **20% and 30%**.
2. On the day of the monthly contribution, send the money to the side below target. It is the only
   moment at which the proportion needs to be looked at.
3. If, on that day, the sleeve is above 30% or below 20%, sell the side that overshot and bring the
   sleeve back to 25%. Otherwise, do not touch it.
4. For something even simpler, look only in January and act only if outside 20–30%. The result is
   the same; the difference is that the sleeve may spend a few months at 31–35%.

The band simulation looks every day and the "annual, only if it left" one looks once a year; looking
once a month falls between the two, which already give the same result.

**This changes the section 9.8 recommendation from "20% with an annual sale" to "25% with a 20–30%
band".** With the 55/45 core and the leveraged Blend 4: after-tax CAGR from 14.7% (core alone) to
19.3%, max drawdown from −36% to −35%. If the edge does not exist, the return stays equal to the
core alone's and the chance of a drawdown worse than −40% over 10 years rises from 20% to 24%.

**On 55 GDE / 45 RSST.** A small correction to the calculation: GDE is 90/90 (S&P + gold) and RSST
is 100/100 (S&P + trend). With 55/45 the exposure per US$ 1 comes to 0.945 of stocks, **0.495 of
gold and 0.45 of trend**: gold ends up 10% larger. For the two stackings to be equal, the equation
is 0.9 × g = 1 − g, that is, **52.6% GDE / 47.4% RSST** (in practice 53/47), with 0.474 of each. The
difference is irrelevant to the result: modeled CAGR of 15.73% with 55/45 against 15.70% with
52.6/47.4, same volatility (20.5%) and same drawdown (−36%). Stay with 55/45 if round numbers are
preferred.

---

## 10. Conclusions

1. **Composer's backtests are, to a large extent, overfitting.**
   - **Evidence:** across the 1,571 symphonies with real volatility, the correlation between the
     Sharpe before and after the author's edit is **negative (−0.2)**; the fraction that beats QQQ
     falls from 79% to 31% on Sharpe and from 77% to 36% on after-tax return; the best-backtest
     decile is the one with the worst result afterwards; and the Reality Check finds no symphony
     that beats QQQ out of sample beyond chance.
   - **Mechanism:** thousands of people testing trees on the same history, with the best results
     becoming "public". That is pure selection bias.
2. **The timing of execution matters a lot for fast strategies and almost nothing for slow ones.**
   Composer shows execution at the close with the close's signal, which is unattainable. For the
   strategies without 3x, the real approximation (15:45 signal + MOC) loses 0 to 9 p.p. a year after
   tax, and the next day's open loses 2 to 18 p.p. For the "buy the dip" 3x ones, the difference
   between MOC and open reaches 16–31 p.p. a year. Slow trend rules barely feel it.
3. **The 15% tax on annual profit costs 2–5 p.p. of CAGR** on the active strategies, against ~1 p.p.
   on buy & hold, which pays only on the final sale. Computed in reais, as the law requires, it
   costs about 0.8 p.p. more for both sides. Always comparing "after tax, liquidated at the end" on
   both sides is mandatory, and it was the most common error of the previous version of this report.
4. **What the shortlist strategies deliver, and what they do not.**
   - **They deliver a smaller drawdown.** Trend filters on SPY/QQQ reduced the drawdown in all
     the tests, including the pre-2012 holdout (which has 2008) and the synthetic markets with long
     blocks (drawdown smaller than QQQ's in 87–95% of paths for Simple S&P 500, Beat V2 and Blend
     4).
   - **There is no evidence that they deliver a higher return than QQQ after tax.** In the
     synthetics, those that use only QQQ and cash earn less than QQQ at the median; Blend 4 ties
     (54%). Those that beat QQQ by a wide margin are the ones that use QLD, and what makes them beat
     it is leverage.
   - **Diversifying the *timing*** (Blend 4) improves the Sharpe and reduces the drawdown more than
     picking "the best" strategy. It is the only one with a Sharpe significantly higher than QQQ's
     in the history (p = 0.007), and even it has a Deflated Sharpe of zero when the whole catalog is
     counted.
   - The permutation test (p = 0.003) shows that the *timing* is not random, and that is all.
5. **Realistic expectation:** a simple strategy with a hedge should deliver **a return similar to
   QQQ's, perhaps slightly below after tax, with a max drawdown 30–50% smaller**. Whoever wants more
   return needs leverage, and leverage with a rule is still leverage.
6. **On the total portfolio, the sleeve size and the type of strategy matter more than which
   symphony.** A low-volatility tactical sleeve (Blend 4, Blend 3x A) is a cheap bet: it improves
   the portfolio if it works and does no harm if it does not. A pure 3x sleeve is an expensive bet:
   with 20% of the money it becomes half of the risk, and only pays off if the backtest's *timing*
   repeats.
7. **Telltale: in the blends, ending with more money than QQQ was the rule in long windows, and the
   drawdown was smaller than QQQ's.** Since 1987 (with reconstructed assets), the leveraged Blend 4
   beat QQQ in every window of 10 years or more; the one without 3x, in every one of 15 or more.
   Just holding QLD or TQQQ lost in most of the 15- and 20-year ones. Going forward, the probability
   is that of the edge surviving: without it, the version without 3x becomes a coin flip and the
   leveraged one loses in 70% of cases over 10 years (section 9.9).
8. **Rebalancing: the rule matters little, as long as there is one.** Annual, ±5 p.p. band or both
   give the same return and the same drawdown. The band alone is the one that keeps the sleeve in the
   agreed range with the fewest trades (section 9.10).
9. **Suggested next steps:**
   - **Paper trading for 3–6 months** of the chosen variant against QQQ and against "just hold the
     ETF in the sleeve", as a hypothesis under test and not as a validated strategy. A daily script
     can be built that prints "what to do tomorrow at the open" or generates the MOC orders at 15:45.
   - **Talk to an accountant** about *estate tax* and about the computation in reais before sizing
     the position in US assets.

---

## 11. How to reproduce

```
uv sync
uv run python -m pytest -q                          # 67 tests
uv run python -m scripts.tools.run --list                 # framework strategies
uv run python -m scripts.composer.composer_manual baeJiuASyGwMZGYRfQmn
uv run python -m scripts.composer.composer_screen eval|report [--universe all]
uv run python -m scripts.composer.composer_screen validate --cached-only
uv run python -m scripts.composer.oos_decay                  # before × after the edit, Reality Check
uv run python -m scripts.robust.robustness                 # full shortlist battery (~10 min)
uv run python -m scripts.robust.synth_blocks               # synthetic markets with long blocks
uv run python -m scripts.data.fetch_intraday        # 15:45 price (Alpaca)
uv run python -m scripts.robust.near_close                 # 15:45 signal → MOC
uv run python -m scripts.robust.brazil_tax_scenarios       # tax in reais, dividends, loss offset
uv run python -m scripts.tools.make_report_figs           # figures 1–11 of this report

# 3x variants and total portfolio (section 9)
uv run python -m scripts.robust.robustness --only fdn_xlu yypt tqqq_ftlt xlu_jnk blend3x_a blend3x_b blend3x_c blend_lev blend --out output/portfolio/leveraged_3x
uv run python -m scripts.robust.synth_blocks fdn_xlu yypt tqqq_ftlt xlu_jnk blend3x_a blend3x_b blend3x_c blend_lev blend --out output/portfolio/leveraged_3x
uv run python -m scripts.portfolio.leveraged_3x modes         # three execution modes
uv run python -m scripts.portfolio.leveraged_3x ext           # 2008 with simulated 3x ETFs
uv run python -m scripts.portfolio.leveraged_3x shares        # whole shares and minimum commission
uv run python -m scripts.portfolio.leveraged_3x port          # total portfolio (default 70/20/10 core)
uv run python -m scripts.portfolio.leveraged_3x port --core "VOO=0.6,BND=0.3,GLD=0.1"   # with another core
uv run python -m scripts.portfolio.leveraged_3x portmodes     # execution modes on the total portfolio
uv run python -m scripts.portfolio.leveraged_3x html          # figures 12–16 and output/portfolio/leveraged_3x/leveraged_3x.html

# total portfolio with the return stacked and factor ETF core (section 9.8)
uv run python -m scripts.portfolio.core_portfolio calib       # model of each ETF × real ETF, exposures
uv run python -m scripts.portfolio.core_portfolio port        # sleeve × rebalancing grid, risk, Monte Carlo
uv run python -m scripts.portfolio.core_portfolio contrib     # allocation through monthly contributions
uv run python -m scripts.portfolio.core_portfolio html        # output/portfolio/core/core_portfolio.html

# telltale (strategy ÷ benchmark) and rebalancing (sections 9.9 and 9.10)
uv run python -m scripts.portfolio.telltale check             # proxies and models × real ETFs
uv run python -m scripts.portfolio.telltale build             # runs the strategies since 1987
uv run python -m scripts.portfolio.telltale roll              # rolling windows of 3 to 30 years and every start × end pair
uv run python -m scripts.portfolio.telltale mc                # Monte Carlo per horizon
uv run python -m scripts.portfolio.telltale edge              # how much of the edge has to survive
uv run python -m scripts.portfolio.telltale stats             # return and drawdown over the long history
uv run python -m scripts.portfolio.telltale port              # 55 GDE / 45 RSST portfolio + sleeve against QQQ and SPY
uv run python -m scripts.portfolio.telltale rebal             # never × annual × band × annual + band
uv run python -m scripts.portfolio.telltale figs              # figures 17–22
```

**HTML reports** (in `output/`, self-contained): `core_portfolio.html`, `leveraged_3x.html` and
`leveraged_3x/<variant>.html`, `baeJiuASyGwMZGYRfQmn_manual.html`, `composer_screen.html`,
`screen_<id>.html`, `robustness/index.html` and `robustness/<strategy>.html`, plus CSVs with the
order book of each strategy.

**Main files:** `tbt/` (framework), `scripts/` (analyses), `tests/`, `data/` (cached data),
`reports/figures/` (this report's figures), `audit/` (independent technical review) and the pre-fix
code and reports (kept in the private archive, not in this repo).
