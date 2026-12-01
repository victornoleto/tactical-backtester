# Independent technical audit: tactical-backtester project

*Audit of 2026-11-29 covering `01-full-study.md`, `tbt/`, `scripts/` and `tests/`. No existing file
was changed (checked by hash, section 8). Every number below comes from a script in `audit/` and is
saved in `audit/out/<script>.txt`.*

> **Update (2026-11-29, after this audit).** The corrections proposed here were applied to the
> project: B1-B12, the method changes of section 3 (score without the out-of-sample Sharpe,
> comparison against QQQ on the same tax basis, Sharpe in excess of BIL, Reality Check) and the
> options of section 4 (tax in reais, loss offsetting, dividends, whole shares, minimum
> commission), which moved from `audit/infra/sim2.py` into `tbt/sim.py`. `01-full-study.md` was rewritten
> with the new numbers and lists what changed. This document stays as it was: its "before" numbers
> are those of the old report, kept in the pre-fix code and reports (kept in the private archive,
> not in this repo). The scripts in `audit/` still run, but some "before" numbers no longer
> reproduce, because the code they criticized was fixed.

How to reproduce any item (from the project root):

```
uv run python -m audit.<folder>.<script>      # e.g. audit.sim.check_sim_tax (folders: section 8)
```

The scripts block the network (`audit/infra/_common.py`) and read only the cache. The single exception is
`audit/gaps/fetch_extra.py`, which was authorized by the investor: it downloads PTAX (Central Bank) and
unadjusted prices with dividends (yfinance) into `audit/data/`. Composer, testfol.io and Alpaca
were not called and the `.env` was not read.

---

## 1. Summary

The simulator (`tbt/sim.py`) and the interpreter (`tbt/composer.py`) are correct in the essentials:
execution timing, tax, average cost and liquidation match hand calculations, and there is no
look-ahead (0 divergences in 480 dates tested by truncation). The problems are in three analysis
scripts and in how the results were read. No bug is critical; two are important and change tables
of the report.

| # | Finding | Does it change `01-full-study.md`? |
|---|---|---|
| 1 | **The correlation between past and future Sharpe on Composer is not zero, it is negative (−0.20).** `oos_decay` measured the "historical" Sharpe over a window that includes the future period. Splitting before and after the edit, the best decile of the past (Sharpe 2.54) becomes the worst afterwards (0.52). | Reinforces conclusion 1 |
| 2 | **"Only ~20-23% beat QQQ" is understated.** The script compares a strategy with annual tax against QQQ without tax. On an equal basis: 29% (gross Sharpe) and 36% (liquidated after-tax CAGR). Before the edit it was 79%. | Corrects the number, keeps the meaning |
| 3 | **Reality Check / SPA on the universe: out of sample, not even the best symphony beats QQQ beyond chance** (p = 0.89, 0.74 and 0.67 in three cuts; 256 to 1,247 symphonies). | Answers section 8.3: nothing held up in a detectable way |
| 4 | **Bug in the synthetic Monte Carlo:** the strategy is annualized over 9.65 years and buy & hold over 10. A "QQQ against QQQ" shows up winning in 95% of paths. Corrected, P(CAGR > B&H) drops by 3 to 10 p.p. (Blend 4: 67% → 63%; Simple S&P 500: 54% → 44%). | Tables of section 7 |
| 5 | **Indicator warm-up:** the project cuts the panel on the first day on which all tickers exist; Composer uses each ticker's full history. In the first year of each official backtest the reproduction rises from 78% to 98% with the fix. Pop Bot's pre-2012 holdout goes from 15.6% to 29.5% a year, which shows how fragile that number is (4% of the days of 2008-2010 decide everything). | Table 6.1 and Pop Bot's "exception" in section 4.3 |
| 6 | **The permutation test is not evidence of anything.** 52% of the *unchosen* symphonies also have p < 0.05, and 71% of the rules chosen by Sharpe on pure noise pass. "p < 0.01" is what is expected after selecting by performance. | Removes the support for conclusion 4 |
| 7 | **The shortlist's "OOS" is not out of sample for our choice:** the screening score includes the OOS Sharpe (`composer_screen.py:127`). And table 6.1 does not show QQQ on the same window: it made 21-26% a year in those periods. In excess of the T-bill, Blend 4 0.99 against QQQ 0.78 over 3 years; the others tie with QQQ. | Executive summary and table 6.1 |
| 8 | **Simple rules with a true walk-forward and a principles-based strategy earn less than QQQ after tax** (11-13% against 17.6% in 2012-2026), with a smaller drawdown in crises. The expectation "QQQ + 1-4 p.p." has no support outside the selection made in the catalog. | Conclusion 5 |
| 9 | **Tax in reais (the real rule of Law 14,754):** costs an extra 0.2 to 0.9 p.p. a year over the period, because the real lost 6.8% a year and the exchange-rate change enters the gain. Withholding on dividends costs 0.1-0.3 p.p. Whole shares cost less than 0.3 p.p. with US$ 10k. | Limitations and section 4.3 |
| 10 | **Two practical points:** SPLG no longer exists (it became **SPYM** on 2025-10-31); and Blend 4 generates ~191 orders a year, which comes to 1.9% a year of minimum commission on a US$ 10k account on IBKR's fixed plan. The minimum account size is dictated by commission, not by whole shares. | Practical recommendation |

**In one sentence:** the report's central finding (Composer backtests do not predict the future)
becomes stronger; what weakens is the positive recommendation. Blend 4 has no statistical evidence
of beating QQQ on return out of sample; what holds up in all the tests is the drawdown reduction in
crises.

### What was verified and is correct

| Item | Result | Script |
|---|---|---|
| `next_open`: target of t executes at O[t+1]; day 0 in cash; last day's target does not execute | checks out | `check_sim_timing` |
| Tax on the 1st trading day of the year, pro-rata sale, `liquidation_after_tax` | matches a hand calculation (375 / 2.5 shares / 14,250) | `check_sim_tax` |
| Look-ahead in the interpreter and in the native strategies | 0/175 (shortlist), 0/480 (60 symphonies), 0/105 (native) | `check_lookahead` |
| Dates of Alpaca's bars (risk of a one-day shift) | maximum correlation at lag 0 in all 12 ETFs | `check_ohlc` |
| yfinance × Alpaca splice on 2016-01-04 | no discontinuity in the shortlist tickers | `check_ohlc` |
| Alpaca's dividend adjustment | BIL 4.94% in 2023 and 5.20% in 2024, like the T-bill | `check_ohlc` |
| RSI seed (ewm × classic Wilder) | irrelevant: changes 1 of 68 symphonies by 0.3% | `check_composer_semantics` |
| Standard deviation ddof 1 × 0 | ddof = 1 (the current one) reproduces equal or better | same |
| `max-drawdown`, `standard-deviation-return`, `cumulative-return`, `moving-average-return`, `filter` and `inverse-vol` over groups | used in 2 to 30 of the 68 official backtests; median reproduction of 99.85% of days | same |
| Monthly rebalance on the 1st trading day of the month | 202 of 202 days equal to Composer's | checked separately |
| `as_result()`: exposure = 1 − cash, turnover = value traded / equity | consistent with what is documented; does not measure leverage (100% in QLD shows up as 1.0) | code reading |
| 1% band for daily symphonies | same as rebalancing every day (99.7% of weights) | `check_composer_semantics` |
| Scale of the 15:45 price against the daily close | median ratio 1.0000, stable by year | `check_near_close` |
| Sharpe with rf = 0 | takes ~0.06-0.10 off all of them; the edge over QQQ does not change | `rf_costs` |
| Cash at 0% | irrelevant: 0.00% of unallocated weight in 300 symphonies | `rf_costs` |
| B&H with close/0 bps × next_open/5 bps | a difference of 1 bp a year | `rf_costs` |
| Cost of 5 bps | conservative for these ETFs (1-3 bps of half-spread) | `rf_costs` |
| Numbers in the report | the "before" figures of all the redone tables match the report | several |

---

## 2. Confirmed bugs

### B1. Synthetic Monte Carlo: different years for strategy and benchmark · **important**

- **Where:** `tbt/robust.py:101` (`bdate_range`), `:115-118` (benchmark CAGR with `years`), and
  `tbt/metrics.py:37` (strategy CAGR with calendar days).
- **What happens:** the synthetic path has 2,519 returns on Monday-to-Friday business days, which
  cover 9.65 calendar years. The strategy is annualized by 9.65 and buy & hold by 10. With the same
  total return, 15% becomes 15.58% for the strategy.
- **Reproduction:** `uv run python -m audit.robust.check_robust_synth`

```
'strategy' = 100% QQQ (should TIE with the QQQ B&H)
P(strategy > B&H) reported by the code: 95%
strategy / B&H total return ratio: median 0.9982
with the same year basis: P(strategy > B&H) = 32%
mean bias of the strategy's CAGR: 0.64 p.p./year
```

- **Fix:**

```diff
--- tbt/robust.py
@@ synthetic_test
         bc = c[bench].loc[start:]
-        bcagr = (bc.iloc[-1] / bc.iloc[0]) ** (1 / years) - 1
+        yrs = (bc.index[-1] - bc.index[0]).days / 365.25   # same basis as tbt.metrics.stats
+        btot = bc.iloc[-1] / bc.iloc[0]
+        bcagr = btot ** (1 / yrs) - 1
+        bcagr_after_tax = (btot - 0.15 * max(btot - 1, 0.0)) ** (1 / yrs) - 1   # B&H taxed at liquidation
@@ summarize_synth
-                       "P(beat B&H on CAGR after tax)": (df.cagr_after_tax > df.bench_cagr * 0.94).mean(),
+                       "P(beat B&H on CAGR after tax)": (df.cagr_after_tax > df.bench_cagr_after_tax).mean(),
```

- **Impact** (recomputed from the CSVs in `output/robust/`, without rerunning the Monte Carlo):

| 120-day blocks | Median CAGR before → after | P(CAGR > B&H) before → after | P(after tax > B&H after tax) |
|---|---|---|---|
| Simple S&P 500 | 16.3% → 15.7% | 54% → **44%** | 37% |
| Pop Bot | 15.2% → 14.7% | 41% → 34% | 28% |
| Beat The Market V2 | 16.3% → 15.7% | 57% → **49%** | 37% |
| QLD For The Long Term | 23.7% → 22.8% | 77% → 73% | 63% |
| Anti-chop QLD FTLT | 33.8% → 32.5% | 96% → 96% | 94% |
| QQQ Since Jan 2007 | 23.9% → 23.0% | 70% → 65% | 57% |
| Blend 4 | 18.6% → 17.9% | 67% → **63%** | 54% |

With 20-day blocks, the "Synthetic P(> B&H)" column of the main table drops from 38/22/27/57/82/38/33%
to 31/20/25/51/80/37/28%. The "P(DD smaller than B&H)" column does not change. The 0.94 factor (item
H8) is an acceptable approximation above 10% a year (9.40% against 8.94% liquidating) and barely
changes the probability after correcting the years.

### B2. Indicators lose their warm-up: panel cut at the common start · **important**

- **Where:** `scripts/robust/robustness.py:85-88`, `scripts/composer/composer_screen.py:42-45`,
  `scripts/composer/composer_manual.py:51-54`, `scripts/robust/near_close.py:51` and `:23,32` (700-bar window).
- **What happens:** the weights are computed over `C.loc[first:]`, where `first` is the first day on
  which all tickers have a price. Long indicators (RSI200, SMA200) restart from zero on that day,
  even for tickers with years of history. Composer does not do that: the official backtests in
  cache carry warnings such as "Window functions on Close price data for BND are not available
  until 2007-05-08" and start on the first possible day, with each indicator using the ticker's own
  history. RSI via `ewm(alpha=1/n)` keeps 27% of the seed's weight after 260 bars when n = 200.
- **Reproduction:** `uv run python -m audit.composer.check_composer_semantics` and `uv run python -m
  audit.composer.check_lookahead`

```
Reproduction of the TARGET allocation in 68 symphonies with an official backtest
mean  : V0 (project) 96.63% · V1 (full history) 97.78%
1st year of Composer's backtest: V0 78.20% · V1 97.58%
V1 × V0: better in 45 · worse in 0 · equal in 23
```

- **Fix** (same pattern in the four scripts):

```diff
-    C, O = panel(data, "close"), panel(data, "open")
-    first = C.notna().all(axis=1).idxmax()
-    C, O = C.loc[first:], O.loc[first:]
-    W = spec(C)
+    Cf, Of = panel(data, "close"), panel(data, "open")
+    first = Cf.notna().all(axis=1).idxmax()
+    W = spec(Cf).loc[first:]        # indicators with each ticker's full history
+    C, O = Cf.loc[first:], Of.loc[first:]
```

  In `near_close.py`, replace `C.iloc[max(0, i - LOOKBACK):i + 1]` with `C.iloc[:i + 1]` over the
  full panel.
- **Impact** (`uv run python -m audit.method.table61`, `uv run python -m audit.ohlc.check_near_close`):

| | Report | Corrected |
|---|---|---|
| Pop Bot, after-tax CAGR since 2008 | 18.9% | 21.2% |
| Pop Bot, pre-2012 holdout (gross CAGR) | 15.6% | **29.5%** |
| Blend 4, after-tax CAGR | 20.0% | 20.6% |
| Blend 4, pre-2012 holdout | 23.2% | 27.8% |
| Pop Bot, 15:45 → MOC (2016-2026) | 23.6% (20.2% after tax) | **26.8% (22.8%)** |
| Pop Bot, days with a different signal at 15:45 | 3.4% | 2.1% (1.3% was just warm-up) |
| Blend 4, 15:45 → MOC | not reported | 27.1% (23.4%), against 24.7% (21.3%) at the open |

  The other five strategies do not change (they use short windows or old tickers). The sentence
  "Pop Bot is an exception, the open works better for it" (section 4.3) was an artifact: corrected,
  15:45 → MOC earns 26.8% against 26.2% at the open. The holdout number rises, but the correct
  reading is one of fragility: 4% of the days of 2008-2010 change the period's CAGR by 14 p.p.

### B3. A missing close values the position at zero · minor (latent)

- **Where:** `tbt/sim.py:174-176` (`np.nan_to_num(C[i])`).
- **Reproduction:** `uv run python -m audit.sim.check_sim_nan`

```
close : [100.0, 101.0, nan, 103.0, 104.0, 105.0]
equity: [10000.0, 10100.0, 0.0, 10300.0, 10400.0, 10500.0]     max_dd = -100%
```

- **Fix:** value at the last valid price.

```diff
+    Cv = pd.DataFrame(C).ffill().to_numpy()
     ...
-        cl = np.nan_to_num(C[i])
+        cl = np.nan_to_num(Cv[i])
```

- **Impact:** only 6 of the 1,845 tickers have gaps and 1 evaluated symphony uses one of them; no
  number in the report changes. Worth fixing before expanding the universe.

### B4. `simulate()` breaks when the rule never invests · minor

- **Where:** `tbt/sim.py:203` drops columns with only zeros; with zero assets, `:95` raises
  `ValueError: zero-size array to reduction operation maximum`.
- **Reproduction:** `uv run python -m audit.sim.check_engine_vs_sim` (item 5). It showed up when testing
  random rules; it should return a constant curve.
- **Fix:** `np.abs(W[i] - last).max(initial=0.0)` on line 95, or an early return if `not tickers`.

### B5. Negative weights and a sum above 1 · minor (latent)

- **Where:** `tbt/sim.py:131` (`min(sh[j], ...)`) and the absence of interest on negative cash.
- **Reproduction:** `uv run python -m audit.sim.check_engine_vs_sim` (items 3 and 4). With a target of
  −50% in B, `engine` sells short and `sim` records an order of zero quantity; with weights summing
  to 150%, cash ends at −51% of equity at zero cost.
- **Impact:** none today (the interpreter always returns weights between 0 and 1). An `assert` at
  the entry of `simulate` is recommended.

### B6. Permutation p-value without the +1 correction · minor

- **Where:** `tbt/robust.py:162-164`: `(sh >= real).mean()` returns 0.000; the correct estimator is
  `(k + 1) / (n + 1)`, with a minimum of 0.0033 for 300 permutations. The underlying problem is
  methodological (M3).

### B7. Short trading days in the 15:45 price · minor, **not confirmed in the data**

- **Where:** `tbt/intraday.py:52-55`: filters bars up to 16:00 and takes the second to last. On a
  session that closes at 13:00, the bars between 13:00 and 16:00 are after-hours, and the second to
  last is after the close.
- **State:** the cache keeps only the final series, without the 15-minute bars, so it could not be
  confirmed bar by bar (`check_near_close`, item 2). It is ~2 days a year. See section 6.
- **Fix:** use the short-session calendar, or take the bar that ends 15 minutes before the time of
  the last bar with closing-auction volume.

### B8. `min_change` with `rebalance="threshold"` · minor

- **Where:** `tbt/sim.py:94-97` and `:166-169`. The `last` reference is only updated when the target
  is marked; a rebalance triggered by the band does not update it. In `on_change` (the mode used
  almost everywhere), a marked target is always an executed target, so there is no problem.
- **Reproduction:** `uv run python -m audit.sim.check_sim_timing` (item 3b). It only affects scenario
  "2b" of `composer_manual`.
- **Observation:** with continuous weights, `min_change = 0.05` leaves the final target up to 5
  p.p. away (item 3 of the same script: target 0.70, portfolio at 0.66). It is the designed rule,
  but the test `tests/test_sim.py:14` only covers 0/1 weights, where `min_change` does not act.

### B9. Symphony rebalancing band ignored · minor

- **Where:** `scripts/composer/composer_screen.py:63` uses a fixed 1% band; `rebalance-corridor-width` is not
  read in `tbt/composer.py`. 616 of the universe's 1,656 symphonies (37%) have `rebalance: none`
  with a band of 1% to 20%.
- **Reproduction:** `uv run python -m audit.composer.check_composer_semantics` (item 2), using the
  `rebalance_days` of the official backtests as ground truth.

```
weights kept equal (mean): 1% band 95.7% · real band 99.7%
Umbrella Trend: rebalance days  Composer 895 · project 4790 · real band 894
|our CAGR − Composer CAGR| median: 1% band 0.33% · real band 0.30%
```

- **Impact:** explains the "~81%" of Umbrella Trend cited in the report (with the real band, 99.4%).
  On CAGR the effect is small. It matters for turnover and the number of orders of multi-asset
  symphonies.

### B10. Presentation: strategy "after-tax CAGR" × buy & hold "liquidated" · minor

- **Where:** `tbt/simreport.py:12` and the report's tables. The after-tax curve does not deduct the
  current year's tax nor the unrealized gain; buy & hold is shown liquidated.
- **Impact** (`check_sim_tax`, item 4): 0.00 to 0.31 p.p. in favor of the strategies (Blend 4: 0.10;
  QLD FTLT: 0.31; Simple S&P 500: 0.23). The "theoretical tax" of the pre-tax version
  (`tbt/sim.py:215-217`) is computed on the equity that did not pay tax: the tax actually paid can
  be 49% lower. It is informational only.

### B11. Data: absurd jumps in 70 tickers · minor for the conclusions

- **Where:** `data/ohlc/` (`check_ohlc`, items 4 and 5). Daily returns of +12,900% (SD), +11,600%
  (SN), +10,500% (WTIU): a change of company on the same ticker or an unadjusted reverse split.
- **Impact:** 64 of the 1,656 symphonies (3.9%) use one of these tickers; none is on the shortlist.
  Their median historical Sharpe is 1.13 against 1.03 for the others, so the effect on the
  universe's tables is small. `tbt/ohlc.py` should reject |daily return| > 100%.
- **Also:** SMH before 2016 earns 1.9 p.p. a year less in the cache than in the testfol.io series
  (7.0% against 8.9%). It affects the pre-2012 holdout of "QQQ Since Jan 2007" (section 6).

### B12. Factual errors in `01-full-study.md` · minor

- **SPLG no longer exists:** the ticker became **SPYM** on 2025-10-31 (same fund, same fee).
  yfinance returns empty for SPLG. The "Summary" and 4.3 sections recommend SPLG.
- "28 automated tests" (sections 2 and 10): there are 31.
- The idle-cash table with whole shares (section 4.3) shows the worst case per asset. Measured on
  Blend 4 with US$ 10k: average cash of 1.4% (0.7% with QQQM and SPYM), cost of 0.28 p.p. a year
  (item L3).

---

## 3. Methodological problems and biases

### M1. `oos_decay`: three distortions in the report's most important analysis

`scripts/composer/oos_decay.py` compares (a) the whole-window Sharpe, which includes the OOS period, with
the OOS Sharpe; (b) the Sharpe of the strategy with annual tax with QQQ's without tax (`:19-25`);
(c) OOS windows that start on different dates for each symphony. It was redone with the Sharpe only
before and only after the edit, gross against gross and liquidated against liquidated (`uv run
python -m audit.method.oos_decay_fix run` and `report`; the 1,656 symphonies run in 2 minutes).

| Rank correlation, 1,515 symphonies | Value |
|---|---|
| Report: whole window × OOS, after tax | −0.007 |
| Pre-edit only × OOS, after tax | **−0.200** |
| Pre-edit only × OOS, gross | −0.180 |
| Excess over QQQ on the same window, pre × post | −0.212 |
| Within each edit quarter (15 cohorts, same OOS window) | −0.192 (80% of cohorts negative) |

| Pre-edit Sharpe decile | Sharpe before | Sharpe after | QQQ after | Beats QQQ on Sharpe |
|---|---|---|---|---|
| D1 (worst) | 0.53 | 0.75 | 0.81 | 38% |
| D5 | 1.22 | 0.69 | 0.87 | 26% |
| D10 (best) | **2.54** | **0.52** | 0.95 | **18%** |

| Fraction that beats QQQ after the edit | All (1,515) | ≥ 2 years of OOS (1,233) |
|---|---|---|
| Report: after-tax Sharpe × QQQ without tax | 23.0% | 19.6% |
| Gross Sharpe × gross QQQ | **29.2%** | 26.7% |
| Gross CAGR × QQQ | 37.8% | 36.7% |
| Liquidated after-tax CAGR × liquidated after-tax QQQ | **36.0%** | 34.8% |
| Same calculation before the edit (the author's in-sample) | 78.8% (gross Sharpe) | |

The overfitting conclusion becomes stronger (whoever had the best backtest did worse afterwards),
and the number "only 20% beat QQQ" should become "about 30% on Sharpe and 36% on net return".

The same shows up when simulating our own choice (`selection_bias`, part B): choosing on 2022-12-31
the best tenth by Sharpe among the symphonies not yet edited, the following Sharpe was 0.61,
against 0.94 for all, 0.87 for the worst tenth and 1.22 for QQQ. In 2023 and 2024 the pattern
repeats (0.29 against 0.73; 0.42 against 0.60).

### M2. No symphony holds up out of sample after discounting the attempts

White Reality Check and Hansen SPA on the universe's daily returns (`uv run python -m
audit.method.stats_extra`), measuring Sharpe against QQQ:

| Test | N | Days | % with Sharpe > QQQ | Sharpe of the best | RC p | SPA p |
|---|---|---|---|---|---|---|
| Authors' in-sample, 2012 → today | 465 | 3,747 | 45% | 2.05 | 0.022 | 0.011 |
| Edited up to 2022, evaluated from 2023 on | 256 | 980 | 9% | 1.79 | **0.89** | 0.98 |
| Edited up to 2023, evaluated from 2024 on | 729 | 730 | 34% | 1.85 | **0.74** | 0.76 |
| Edited up to 2024, evaluated from 2025 on | 1,247 | 478 | 41% | 2.07 | **0.67** | 0.68 |

The table in section 8.3 ("Is there anything that held up?") lists the best ones in the OOS. With
256 to 1,247 attempts, a best with Sharpe 1.8-2.1 is what chance produces. The report's warning is
right; now there is the test.

### M3. Permutation test: it does not distinguish the chosen ones and passes on noise

`uv run python -m audit.robust.check_robust_stats` (items 1 to 3):

- 48 symphonies drawn from the screening, outside the shortlist: **52% have p < 0.05** and 29% have
  p < 0.01.
- In the **worst** half by OOS Sharpe, 67% pass; in the best half, 38%. The p-value predicts
  nothing.
- In a market with no predictability (QQQ returns shuffled day by day), choosing the 3 best of 300
  random rules: **71% have p < 0.05** (the expectation without selection would be 5%).
- Bonferroni for 395 candidates would require p < 0.00013; with 300 permutations the minimum is
  0.0033.

The test answers "the timing coincided with the returns in this sample", which is automatic for any
rule selected by performance. The sentence "the permutation test confirms that these rules' timing
carries information" (conclusion 4) should go.

### M4. Selection: the OOS entered the score, and table 6.1 does not show QQQ on the same window

- `scripts/composer/composer_screen.py:127`: the score is the mean of the ranks of Sharpe, Sortino, Calmar
  **and OOS Sharpe**. The five chosen are in the 71st to 92nd percentiles of OOS Sharpe among the
  125 full-window candidates. Without the OOS in the score, Simple S&P 500 would fall from 15th to
  27th place (`selection_bias`, part A). The screening's "historical" Sharpe also covers 2012 to
  today.
- The "pre-2012 holdout" protects against our choice, not against the author's: Composer has data
  since 2007 (or earlier) for these assets, so the authors saw that period.
- Table 6.1 redone with QQQ on the same window (`uv run python -m audit.method.table61`), Sharpe in excess
  of the T-bill:

| Strategy | OOS since | OOS CAGR | QQQ in the same period | OOS Sharpe − rf | QQQ Sharpe − rf |
|---|---|---|---|---|---|
| Simple S&P 500 | Oct 2022 | 24.9% | 24.6% | 0.97 | 0.92 |
| Pop Bot | Nov 2022 | 22.2% | 25.8% | 0.90 | 0.97 |
| Beat The Market V2 | Dec 2022 | 23.1% | 25.8% | 0.96 | 0.99 |
| QLD For The Long Term | Oct 2023 | 24.2% | 20.8% | 0.83 | 0.78 |
| Anti-chop QLD FTLT | Mar 2023 | 36.0% | 25.0% | 0.88 | 0.96 |
| QQQ Since Jan 2007 | Mar 2024 | 14.9% | 15.9% | 0.48 | 0.58 |
| Blend 4 | Oct 2023 | 23.1% | 20.8% | **0.99** | 0.78 |

  Out of sample, three of the six symphonies lose to QQQ on Sharpe and the others tie. Only Blend 4
  opens up an edge (0.21 over 3.1 years), and that window is short and contaminated by selection.
- **Blend 4 among all the blends of 4** of the 30 finalists (27,405 combinations, `selection_bias`
  part C): 71st percentile on Sharpe and 70th after the cutoff. The blend itself was not mined; but
  any blend of 4 of these candidates has a median Sharpe of 1.12 against 0.95 for a single
  candidate. The gain comes from diversifying across rules already selected, and 57% of the blends
  beat QQQ's Sharpe after the cutoff.

### M5. DSR and PSR

`check_robust_stats`, items 4 and 5. The report's values reproduce (0.61 to 0.92).

- **N and variance:** the DSR uses N = 395 and the dispersion of the screening's Sharpes (0.27).
  With the universe's 1,902 (dispersion 0.63), the "expected Sharpe from chance" goes from 0.80 to
  2.17 and the DSR of all of them goes to zero. Counting the 27,405 possible blends, Blend 4's DSR
  falls from 0.92 to 0.54. The number depends heavily on a choice that has no right answer; the
  reading "none passes 0.95" is the solid part.
- **PSR > QQQ** treats QQQ's Sharpe as a constant. Paired test (stationary bootstrap and
  Jobson-Korkie-Memmel):

| Strategy | Sharpe after tax | 95% CI | PSR > QQQ (report) | Paired P(diff > 0) | 95% CI of the difference | p (JK-M) |
|---|---|---|---|---|---|---|
| Simple S&P 500 | 0.86 | [0.50; 1.24] | 0.69 | 0.78 | [−0.12; +0.36] | 0.17 |
| Pop Bot | 0.95 | [0.54; 1.38] | 0.77 | 0.76 | [−0.30; +0.64] | 0.24 |
| Beat The Market V2 | 0.90 | [0.53; 1.27] | 0.76 | 0.85 | [−0.11; +0.41] | 0.13 |
| QLD For The Long Term | 0.94 | [0.56; 1.34] | 0.82 | 0.83 | [−0.18; +0.59] | 0.15 |
| QQQ Since Jan 2007 | 1.07 | [0.63; 1.54] | 0.90 | 0.86 | [−0.21; +0.81] | 0.12 |
| Blend 4 | 1.12 | [0.75; 1.57] | 0.93 | 0.98 | [+0.02; +0.69] | 0.01 |

  Only Blend 4 has a significant difference over the whole history, and that history is in-sample
  for the authors and for our choice.

### M6. Bootstrap

- The after-tax curve has one step per year (Blend 4: from −0.1% to −5.3% on the first trading
  day). Those 19 days are 3% of the variance. The draw treats them as ordinary days, out of order
  with the gain that generated them. The effect is small; the ideal is to resample gross returns
  and apply the tax per path.
- "74% chance of beating QQQ in 10 years" compares the strategy after tax against QQQ **without**
  tax. With QQQ liquidated and taxed: 83% (Blend 4), 67% (Simple S&P 500), 63% (Beat V2). Here the
  report was conservative. The warning still holds that the bootstrap resamples the selected
  history itself.

### M7. Robustness to the start year

`selection_bias`, part D (execution at the open, tax, everything liquidated, up to 11/2026):

- **Blend 4:** beats QQQ on net CAGR in 15 of 16 start years (2009 to 2024), with a smaller
  drawdown in all. The edge grows for recent starts because it avoided 2022.
- **Simple S&P 500:** beats QQQ in only 8 of 21 start years (38%): those of 2004 to 2008 and those
  of 2021, 2022 and 2024. For whoever started between 2009 and 2020, it lost 0.2 to 1.3 p.p. a
  year. The drawdown was smaller in every case (−29% against −35% to −53%).

### M8. Costs and account size

`rf_costs`, item 4. With a cost per ETF type (1 bp SPY/QQQ, 3 bps leveraged and inverse, 1.5 bp
fixed income), the after-tax CAGR ends up above the 5 bps scenario (Blend 4: 21.2% against 20.0%);
adding 3 bps of opening penalty, it goes back to the same place. Sensitivity is high in the fast
strategies (Blend 4 at 20 bps: 14.3%).

What the report does not show is the IBKR Pro **minimum commission per order** (US$ 1.00 on the
fixed plan, US$ 0.35 on the tiered one), as % of capital per year:

| Strategy | Orders/year | US$ 10k | US$ 25k | US$ 50k | US$ 100k |
|---|---|---|---|---|---|
| Blend 4 | 191 | 1.91% / 0.67% | 0.76% / 0.27% | 0.38% / 0.13% | 0.19% / 0.07% |
| QQQ Since Jan 2007 | 117 | 1.17% / 0.41% | 0.47% / 0.16% | 0.23% / 0.08% | 0.12% / 0.04% |
| Pop Bot | 55 | 0.55% / 0.19% | 0.22% / 0.08% | 0.11% / 0.04% | 0.06% / 0.02% |
| Simple S&P 500 | 12 | 0.12% / 0.04% | 0.05% / 0.02% | 0.02% / 0.01% | 0.01% / 0.00% |

*(fixed / tiered)* Blend 4 only makes sense from ~US$ 50k, or on the tiered plan.

### M9. Survivorship bias in the universe · not measured

2,412 evaluated, 1,902 successful: 329 with a short history, 166 with a ticker download error
(delisted) and 7 with an unsupported function. The catalog only contains symphonies that are still
public. Those that broke and were deleted do not appear, which tends to improve the measured OOS.
There is no way to measure that with the cache.

---

## 4. Gaps

All were implemented in `audit/`. Priority by value for a Brazilian investor on IBKR.

| # | Gap | Result | Effort to bring it into the project |
|---|---|---|---|
| L1 | Tax computed in reais | −0.2 to −0.9 p.p./year over the period | 2 h (`fx` option in `sim.py`) |
| L2 | Minimum commission and account size | Blend 4 unviable below ~US$ 50k on the fixed plan | 1 h |
| L3 | Whole shares, QQQM and SPYM | < 0.3 p.p. with US$ 10k | 2 h (`lots` option) |
| L4 | Withholding on dividends | −0.1 to −0.3 p.p./year | 3 h (unadjusted prices + dividends) |
| L5 | Walk-forward of simple rules | 11-13% after tax against 17.6% for QQQ (2012-2026) | done in `gap_strategy.py` |
| L6 | Strategy from principles | loses to QQQ on return, wins in crises | same |
| L7 | Risk of the 15:45 signal | 1 to 11 days a year with a different signal | done in `check_near_close.py` |
| L8 | Loss offsetting | 0 to +0.25 p.p./year | 30 min (`carry_loss` option) |
| L9 | Reality Check, Sharpe CI, interest-rate regimes | see M2, M5 and below | done |
| L10 | US inheritance (estate tax) and UCITS | discussion below | not modeled |

### L1, L4, L8. Complete tax rule

`uv run python -m audit.gaps.gap_brazil`. Effect on after-tax CAGR liquidating, in p.p. a year, relative
to the project's rule (adjusted price, tax in USD, no offsetting):

| Scenario | Blend 4 | Simple S&P 500 | Beat V2 | QLD FTLT | Pop Bot | B&H QQQ |
|---|---|---|---|---|---|---|
| 30% withheld on every dividend | −0.21 | −0.23 | −0.19 | −0.30 | −0.19 | −0.32 |
| 30% stocks, 15% Treasuries, 20% BND | −0.13 | −0.20 | −0.12 | −0.28 | −0.01 | −0.32 |
| Loss offsetting between years | 0.00 | 0.00 | +0.18 | +0.20 | +0.25 | 0.00 |
| **Tax computed in BRL (PTAX)** | **−0.85** | −0.18 | −0.40 | −0.53 | **−0.93** | −0.05 |
| BRL + offsetting | −0.83 | −0.09 | −0.07 | −0.44 | −0.70 | −0.05 |
| **All together (dividends + BRL + offsetting)** | **−0.97** | −0.29 | −0.19 | −0.70 | −0.72 | −0.38 |

- **The exchange rate is the item that weighs most.** The dollar went from R$ 1.64 (Jun 2008) to
  R$ 5.54 (Nov 2026), 6.8% a year. In a strategy that turns over, the exchange-rate change on the
  principal is realized and taxed every year in which the real falls (2015: a gain of US$ 1k
  becomes R$ 48.9k taxable). In buy & hold the effect is almost nil, because the principal is small
  next to the final gain. This takes ~0.6 p.p. off Blend 4's edge over QQQ. If the real
  appreciates, the sign reverses.
- **Dividends weigh little**, contrary to what the prompt assumed. The project's model already
  taxes the dividend embedded in the price at 15% on sale; the difference to 30% at source is 15%
  of the dividend. QQQ's yield is 0.67% and QLD's, 0.17%.
- **Loss offsetting** helps little: Blend 4 had no negative year in dollars.
- Simplifications: tax on dividends debited on the ex date; selling PTAX at both ends; tax paid on
  the first trading day of the year (the law collects at the annual return, in May, which is
  slightly better).

### L3. Whole shares

Blend 4, execution at the close (MOC), 2021-01-04 → 2026-11-27, real prices:

| Initial capital | QQQ and SPY: cost, average cash | QQQM and SPYM: cost, average cash |
|---|---|---|
| US$ 5k | 0.41 p.p., 2.8% | 0.32 p.p., 1.4% |
| US$ 10k | 0.28 p.p., 1.4% | 0.17 p.p., 0.7% |
| US$ 25k | 0.13 p.p., 0.6% | 0.05 p.p., 0.3% |
| US$ 50k | 0.05 p.p., 0.3% | 0.03 p.p., 0.2% |
| US$ 100k | 0.03 p.p., 0.2% | 0.02 p.p., 0.1% |

Share prices today: QQQ 651, QQQM 268, SPY 728, SPYM 86, QLD 72, SHY 82, BIL 92. The swap halves the
cost, but the effect is already small; the minimum commission (M8) weighs five times more.

### L5, L6. Walk-forward and a strategy from principles

`uv run python -m audit.gaps.gap_strategy`. Everything in the project's simulator (next day's open, 5
bps, tax).

**Walk-forward.** 128 rules (SPY trend by averages, with or without a band, with or without
buy-the-dip on RSI10, in QQQ or QLD, protection in SHY). The rule is re-chosen every 1, 2 or 3
years using only past data. Test over 2012-01 → 2026-11:

| | CAGR after tax liq. | Sharpe after tax | Max DD |
|---|---|---|---|
| Walk-forward (6 variants) | 11.1% to 13.3% | 0.70 to 0.84 | −23% to −29% |
| Mean of the 128 rules, without choosing | 16.0% | 0.74 | −34% |
| Best training rule, held fixed | 12.4% | 0.81 | −18% |
| Simple S&P 500 (the author's parameters) | 16.9% | 0.92 | −29% |
| Blend 4 | 19.7% | 1.15 | −21% |
| B&H QQQ | 17.6% | 0.94 | −35% |

The rank correlation between training and test is +0.51 (not the −0.64 of the grid with close-only
data): the order of the rules persists, but none of the 128 goes above Sharpe 0.95 in the test.
Simple S&P 500 sits above the whole family, which indicates that the author's parameters (21/210/31,
RSI < 30) are at the top of what this class of rule produces, as the report's perturbation test
already showed.

**Principles.** Parameters fixed before running: QQQ above the SMA200 with a 2% band; exposure =
20% / 20-day volatility, between 0 and 2x, in steps of 0.25, with QQQ, QLD and SHY.

| Period | Principles: net CAGR, Sharpe, DD | Blend 4 | Simple S&P 500 | B&H QQQ |
|---|---|---|---|---|
| 2008-06 → 2026-11 | 11.9%, 0.67, −38% | 19.9%, 1.12, −21% | 17.6%, 0.94, −29% | 15.1%, 0.78, −48% |
| 2008-06 → 2011 | 5.4%, 0.39, −23% | 20.0%, 1.02, −16% | 20.1%, 1.00, −16% | 4.1%, 0.31, −48% |
| 2012 → 2019 | 11.8%, 0.66, −38% | 16.3%, 1.12, −21% | 17.2%, 1.13, −20% | 17.4%, 1.18, −23% |
| 2020 → 2026-11 | 15.3%, 0.81, −22% | 23.8%, 1.22, −18% | 16.0%, 0.79, −29% | 16.2%, 0.79, −35% |

- The canonical version is at the 69th percentile of 243 variants (no fine-tuning). Only 2% of the
  variants beat QQQ on Sharpe or on net return; 99% have a smaller drawdown.
- In 1986-2026 with the simulated series: 11.3% a year and a drawdown of −44%, against 14.4% and
  −83% for QQQ. In 2000-2002: −1.1% a year against −36.5%.
- In the synthetic markets with long blocks: P(CAGR > QQQ) 35%, P(smaller DD) 64%.

An honest trend rule with a volatility target does **not** deliver "QQQ plus a few points". It
trades return for protection in long drawdowns. Blend 4's edge over that floor comes from the
short-term reversal components (RSI) of the selected symphonies, which are precisely the part with
the most overfitting risk and the most sensitive to execution.

### L7. The 15:45 signal

`check_near_close`, item 5, 2016-2026, with the full history:

| Strategy | Days/year with a signal different from the close | Cost over the ideal (p.p.) | Gain over the open (p.p.) |
|---|---|---|---|
| QQQ Since Jan 2007 | 8.4 | 10.4 | 9.6 |
| QLD For The Long Term | 3.8 | 6.3 | 6.7 |
| Pop Bot | 5.3 | 3.7 | 0.6 |
| Beat The Market V2 | 2.4 | 1.1 | 1.0 |
| Simple S&P 500 | 0.8 | 0.4 | 1.5 |
| Blend 4 | 10.9 | 2.7 | 2.4 |

### L9. Interest-rate regime

`stats_extra`, item 2. Annualized return and Sharpe in excess of the T-bill, 2008-06 → 2026-11:

| Regime | % of days | Blend 4 | Simple S&P 500 | B&H QQQ |
|---|---|---|---|---|
| 12-month T-bill > 3% | 19% | 23%, 1.01 | 22%, 0.87 | 21%, 0.81 |
| 12-month T-bill < 1% | 60% | 21%, 1.28 | 17%, 0.98 | 16%, 0.84 |
| Long rates rising | 43% | 19%, 1.02 | 14%, 0.68 | 12%, 0.55 |
| Long rates falling | 52% | 24%, 1.29 | 23%, 1.13 | 25%, 1.13 |

The strategies' edge shows up when long rates rise (where QQQ suffers). With rates falling, they tie
with QQQ.

### L10. US inheritance and UCITS (not modeled)

- US-domiciled ETFs are US-situs assets. For non-residents, the estate has to file above **US$
  60k** and the rate reaches 40%. The limit is not inflation-adjusted.
- To the best of my knowledge, Brazil has no estate tax treaty with the US (confirm with a lawyer).
- Alternative: Irish UCITS ETFs (CSPX and CNDX for the S&P 500 and Nasdaq-100, IB01 for T-bills),
  which are not US assets, withhold 15% instead of 30% inside the fund and exist in an accumulating
  version. For this study's strategies there are three obstacles: there is no liquid equivalent of
  QLD, the London exchange closes at 11:30 New York time (the 15:45 signal ceases to exist) and the
  spread is larger. For the buy & hold part of the portfolio above US$ 60k, it is the most
  efficient structure; for the timing part, the inheritance risk is a cost to weigh together with
  the others.

---

## 5. Optimizations

`uv run python -m audit.method.perf`

**Performance**

- `tbt/sim.py`: one Blend 4 simulation takes 151 ms (77 ms gross only). A third is `dates[i]`
  (`:156`), which creates a `Timestamp` per day. Precomputing `years = dates.year.to_numpy()` and
  only building the date on days with an order cuts ~30%. `np.nan_to_num` on each day
  (`:160,167,174`) can leave the loop.
- The total cost of the batteries comes from the number of simulations (300 permutations, 200
  paths, 100 perturbations), not from the cost of each one. `with_net=False` is already used where
  it fits.
- `tbt/composer.py:53`, `max-drawdown` with `rolling.apply`: 30× slower than
  `sliding_window_view` for a 10-day window, 3× for 60, equal for 252. Low priority.
- Interpreter: 46 ms on a median symphony, 1.3 s at the 99th percentile (2,117 nodes). The whole
  universe runs in 2 minutes with 12 processes. No need to touch it.

**Quality**

- **`engine.py` × `sim.py` duplication:** two engines with different semantics for negative weights,
  sum > 1 and the change threshold (`tol` × `min_change`). Suggestion: `engine.backtest` becomes a
  wrapper around `sim.simulate(exec="close", min_change=tol)` or is documented as a research-only
  engine.
- **The panel-cutting pattern is copied in 5 scripts** (the cause of B2). A function
  `prepare(spec) -> (W, O, C, start)` in `tbt/` removes the copy and fixes the warm-up in one place.
- `scripts/composer/oos_decay.py` runs when imported and writes to `output/`; it lacks `if __name__`.
- `scripts/composer/composer_screen.py::evaluate` swallows any exception and returns only 120 characters.
- `tbt/ohlc.py`: validate on load (daily return > 100%, duplicate dates, open outside [low, high]).

**Missing tests**

1. Continuous weights with the default `min_change` (engine × sim).
2. NaN close with an open position (B3) and an empty portfolio (B4).
3. Negative weights or sum > 1 should fail with a clear message (B5).
4. `synthetic_test` with buy & hold as the strategy: P(> B&H) near 0 (would catch B1).
5. Truncation as an interpreter look-ahead test (`audit/composer/check_lookahead.py` serves as a base).
6. Weights with the full panel equal to Composer's in the first year (would catch B2).
7. Pro-rata sale to pay tax and tax at the year turn in `next_open` (cases from `check_sim_tax`).
8. `rebalance="threshold"` with `next_open`.

---

## 6. "To verify" items

| Item | Why it could not be confirmed | How to confirm |
|---|---|---|
| Short trading days in the 15:45 price (B7) | The cache has no 15-minute bars, only the final series | Download the bars of 3 short sessions and look at the time of the chosen bar |
| Ties in `filter` (`rank(method="first")`) and NaN → "else" branch | The median reproduction of 99.85% does not isolate the case; the remaining 0.15% was not explained | Test symphony on Composer with a forced tie |
| `percentage-price-oscillator` and 5 symphonies with a `None` function | Not supported, outside the universe | Implement and compare with the official backtest |
| Weekly, quarterly and annual rebalance | There is only 1 periodic official backtest (monthly) in cache; the days match (202/202), but the weights kept only in 78% | Download official backtests of periodic symphonies |
| SMH before 2016: cache 7.0% × testfol.io 8.9% a year | Different sources for the HOLDRS period | Third source; affects the 56.6% holdout of "QQQ Since Jan 2007" |
| SPY 2016+: 7 days with a difference > 50 bps against testfol.io | No third source in cache | Check the days listable by `check_ohlc` |
| Daily symphonies with CAGR 5-9 p.p. below Composer's (TQQQ FTLT V2, Holy Roller) | CAGRs above 150% amplify small data differences | Compare daily returns, not CAGR |
| Withholding exemption for Treasury interest (QII) on BIL/SHY/TLT at IBKR | The search brought no specific source; the "15% Treasuries" scenario depends on it | IBKR's 1042-S statement; the fund's year-end tax document |
| Details of Law 14,754: buying × selling PTAX, offsetting order, payment date | The 15% rate and annual assessment were confirmed; the rest is my reading | The Revenue Service's Q&A (link below) and an accountant |
| US-Brazil estate tax treaty | The search did not mention Brazil | IRS treaty list; lawyer |
| Catalog survivorship bias (M9) | Deleted symphonies are not in the cache | Periodic snapshots of the catalog from now on |

Sources consulted: [Receita Federal, Law 14,754 Q&A](https://www.gov.br/fazenda/pt-br/acesso-a-informacao/perguntas-frequentes/tributacao-offshore/29-4-24-perguntas-e-respostas-offshores-lei-14-754-e-in-rfb-2-180.pdf) ·
[Law 14,754/2023](https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2023/Lei/L14754.htm) ·
[IBKR, withholding for non-US persons](https://www.interactivebrokers.com/support/faq/content/am-non-us-person-withholding-52477332) ·
[IRS, estate tax for nonresidents](https://www.irs.gov/individuals/international-taxpayers/some-nonresidents-with-us-assets-must-file-estate-tax-returns) ·
[State Street, SPLG → SPYM change](https://www.ssga.com/library-content/products/fund-docs/etfs/us/information-schedules/ap-notice/notice-to-aps-ticker-fund-name-and-benchmark-index-name-changes-10-31-25.pdf)

---

## 7. Recommended action plan

1. **Fix B2 (warm-up)** with a single panel-preparation function and redo tables 4.3, 6.1 and 7. One
   to two hours; `audit/method/table61.py` and `audit/ohlc/check_near_close.py` already give the new numbers.
2. **Fix B1 (synthetic years)** and regenerate the two synthetic-market tables. Thirty minutes;
   `audit/robust/check_robust_synth.py` already brings the before and after.
3. **Replace `scripts/composer/oos_decay.py` with the version in `audit/method/oos_decay_fix.py`** and rewrite
   section 8.2: correlation −0.20, pre-edit deciles, 29% and 36% in place of 23%, and the Reality
   Check (M2).
4. **Rewrite the summary and conclusions 4 and 5 of the report:** remove the permutation test as
   evidence; show QQQ on the same window next to each OOS; replace the expectation "QQQ + 1-4 p.p."
   with "a return similar to or lower than QQQ's after tax, with a smaller drawdown in crises"; say
   that the OOS entered the shortlist's selection.
5. **Update the practical part:** SPLG → SPYM; minimum-commission table (Blend 4 from ~US$ 50k or
   the tiered plan); real cost of whole shares; tax-in-reais scenario.
6. **Bring the options of `audit/infra/sim2.py` into `tbt/sim.py`** (tax in BRL, offsetting, whole shares,
   dividends) and adopt the law's real rule as the default, keeping the current one as a scenario.
7. **Paper trading with criteria defined beforehand:** follow Blend 4, Simple S&P 500 and B&H QQQ
   side by side for 6 to 12 months, measuring the deviation between the 15:45 signal and the
   close's, and the real execution cost. Given M2 and M4, treat Blend 4 as a hypothesis under test,
   not as a validated strategy.
8. **Small fixes and tests:** B3, B4, B5, B6, data validation in `ohlc.py` and the 8 tests of
   section 5.
9. **Decide the structure above US$ 60k** (inheritance): buy & hold part in Irish UCITS, timing part
   in US ETFs, with legal advice.
10. **From here on:** keep monthly snapshots of the Composer catalog to measure survivorship bias
    and repeat the Reality Check with more time out of sample.

---

## 8. Integrity of the audit

- `uv run python -m audit.infra.manifest check`: compares hashes of `tbt/`, `scripts/`, `tests/`,
  `01-full-study.md`, `README.md` and the size/date of everything in `data/` and `output/` against
  the state saved before the audit.
- `uv run python -m audit.sim.check_sim2_regression`: the extended simulator reproduces
  `tbt.sim.simulate` with zero difference in 14 configurations.
- `uv run pytest -q`: 31 tests pass.
- Limits of this audit: dividends and splits come from yfinance (total return matches the cache,
  correlation of 0.99 to 1.00 across the 15 tickers); the exchange-rate analysis covers a period in
  which the real only lost value; and the out-of-sample tests span at most 3.9 years.

### Script index

| Folder (`audit/`) | Scripts | Covers |
|---|---|---|
| `infra/` | `_common.py`, `manifest.py`, `sim2.py` | infrastructure: network block, hashes, extended simulator |
| `sim/` | `check_sim_timing.py`, `check_sim_tax.py`, `check_sim_nan.py`, `check_engine_vs_sim.py`, `check_sim2_regression.py` | `tbt/sim.py` and `tbt/engine.py` |
| `composer/` | `check_lookahead.py`, `check_composer_semantics.py` | `tbt/composer.py` |
| `ohlc/` | `check_ohlc.py`, `check_near_close.py` | `tbt/ohlc.py`, `tbt/intraday.py`, `scripts/robust/near_close.py` |
| `robust/` | `check_robust_synth.py`, `check_robust_stats.py` | `tbt/robust.py` |
| `method/` | `oos_decay_fix.py`, `selection_bias.py`, `stats_extra.py`, `rf_costs.py`, `table61.py`, `perf.py` | methodology and optimizations |
| `gaps/` | `fetch_extra.py`, `gap_brazil.py`, `gap_strategy.py` | gaps |

Run any of them with `uv run python -m audit.<folder>.<script>`; outputs go to `audit/out/`, cached data to `audit/data/`.
