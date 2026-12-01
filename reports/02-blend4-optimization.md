# Blend 4 optimization: nothing improves it robustly, plus the unified Blend 4 and M4UX

*2026-11-30. Cached data up to 2026-11-27. Manual execution (signal at the close, order at the next
open), 5 bps, 15% annual tax. Scripts: `scripts/blend4/optimize_blend4.py` and
`scripts/blend4/optimize_blend4_final.py`. Sections 9 to 16 cover the follow-up work on the unified Blend 4
and on M4UX, built on the same protocol.*

## 1. Answer

> **Superseded for the portfolio:** the rule kept here (leveraged Blend 4, 25% sleeve) was later replaced by
> M4UX (section 14) at a 30% sleeve; see [`06-final-portfolio.md`](06-final-portfolio.md).

**Keep the leveraged Blend 4 as it is.** Of the 194 configurations tested across the 7 hypotheses,
**none passed the protocol as an improvement**:

- **0 accepted** as an improvement, in both versions.
- **13 "risk choices"**: they pass the criterion only because they use less leverage. They fall
  less and earn less, in the same proportion. That is not an improvement, it is the risk dial.
- **5 inconclusive**: a small historical gain that does not repeat in the synthetic markets or in
  the period before 2011.
- The rest were rejected.

What the study leaves behind that is useful:

1. **Leverage is a clean dial.** The after-tax Sharpe stays at 0.99-1.00 from 0x to 2x of remap
   (section 3). If the −37% drawdown is uncomfortable, **blending Blend 4 and the leveraged version
   50/50** gives 25.3% a year after tax with a −29% drawdown. No risk layer (vol targeting,
   drawdown cut) did better than that.
2. **Pop Bot carries the result.** Without it the Sharpe drops 0.12 and the drawdown worsens by 4
   to 7 p.p. No other rule is missed at that size.
3. **Turnover, defense asset, PSQ and sleeve rebalancing are already in the right place.**
   Tinkering does not help.

The reference was reproduced before starting (`pytest -q`: 67 passed):

| | CAGR | Sharpe | Max drawdown | CAGR after tax | Sharpe after tax |
|---|---:|---:|---:|---:|---:|
| Blend 4 | 21.6% | 1.15 | −21% | 18.5% | 0.99 |
| Leveraged Blend 4 | 37.2% | 1.12 | −37% | 32.1% | 1.00 |

## 2. Candidates table

How to read it:

- **Δ** = candidate minus reference: after-tax Sharpe / max drawdown in p.p. (positive = falls less).
- **inside** = 2011-02-23 to 2018-12-31 (where the parameter was chosen). **outside** = 2019-01-02
  to 2026-11-27. **pre-2011** = simulated long history, 1988 to 2011-02-22.
- **Bootstrap** = % of 2,000 resamples in 20-day blocks in which the candidate passes the
  acceptance criterion against the reference (paired). Needs ≥ 70%.
- **Synthetics** = % of 160 shuffled 10-year markets, **re-running the rule**, in which the
  candidate's after-tax Sharpe beats the reference's. Only the finalists have it.
- For the families with a parameter (H1, H6) the value chosen in sample is shown. All 194 rows are
  in `trials.csv` and all candidates in `candidates.csv`.

### Leveraged Blend 4

| Hyp. | Candidate | CAGR | CAGR after tax | Sharpe | Sharpe after tax | Max drawdown | Turnover/yr | Δ inside (Sharpe / drawdown p.p.) | Δ outside | Δ pre-2011 | Bootstrap | Synthetics | Verdict |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| | **Reference** | 37.2% | 32.1% | 1.12 | 1.00 | −37% | 33x | | | | | | |
| H1 | risk parity L=91 | 38.0% | 32.8% | 1.16 | 1.03 | −35% | 35x | +0.06 / +1.7 | +0.01 / +0.0 | −0.01 / +5.1 | 81% | 35% | rejected |
| H1 | 1/max drawdown L=871 | 37.5% | 32.3% | 1.15 | 1.02 | −35% | 34x | +0.02 / +1.8 | +0.03 / +1.4 | +0.01 / −0.3 | 73% | 38% | inconclusive |
| H1 | inv-vol L=91 | 37.5% | 32.4% | 1.13 | 1.01 | −36% | 34x | +0.05 / +0.8 | −0.02 / −0.8 | +0.00 / +4.4 | 49% |  | rejected |
| H2 | partial remap λ=0.5 | 29.5% | 25.3% | 1.13 | 0.99 | −29% | 32x | −0.01 / +7.5 | +0.00 / +7.3 | −0.01 / +12.1 | 100% | 6% | risk choice |
| H2 | QQQ→QLD only | 33.2% | 28.6% | 1.08 | 0.96 | −34% | 32x | −0.03 / +2.5 | −0.05 / +2.2 | −0.02 / +0.0 | 53% |  | rejected (only deleverages) |
| H2 | QLD→TQQQ only (QQQ stays QQQ) | 25.5% | 21.8% | 1.19 | 1.03 | −24% | 33x | +0.02 / +13.0 | +0.06 / +12.8 | −0.01 / +21.6 | 98% | 42% | inconclusive (vanishes in synthetics) |
| H3 | min_change=0.30 | 35.5% | 30.7% | 1.10 | 0.99 | −37% | 10x | +0.02 / −0.3 | −0.03 / +0.7 | −0.02 / +12.0 | 39% |  | rejected |
| H3 | confirm the signal for 2 days | 31.8% | 27.2% | 0.99 | 0.88 | −48% | 17x | −0.03 / +8.1 | −0.18 / −14.3 | −0.15 / −18.2 | 10% |  | rejected |
| H4 | defense: all in BIL | 37.2% | 32.1% | 1.12 | 1.00 | −37% | 33x | −0.00 / −0.2 | +0.00 / −0.3 | −0.01 / −0.8 | 0% |  | rejected |
| H4 | defense: all in IEF | 37.4% | 32.2% | 1.13 | 1.00 | −36% | 33x | +0.03 / +0.5 | −0.02 / +0.6 | +0.03 / +0.3 | 34% |  | rejected |
| H4 | PSQ → cash (BIL) | 35.9% | 30.9% | 1.09 | 0.97 | −37% | 33x | −0.01 / +0.1 | −0.05 / +0.0 | +0.00 / +0.4 | 3% |  | rejected |
| H4 | PSQ removed (up: QQQ; down: SHY) | 35.0% | 30.3% | 1.06 | 0.95 | −37% | 30x | −0.01 / +0.1 | −0.08 / +0.2 | +0.01 / +0.8 | 4% |  | rejected |
| H5 | without Simple S&P 500 | 39.2% | 33.7% | 1.20 | 1.06 | −37% | 41x | +0.01 / −0.0 | +0.11 / +1.5 | −0.03 / +0.6 | 89% | 49% | inconclusive |
| H5 | without Pop Bot | 35.5% | 30.5% | 0.99 | 0.88 | −44% | 24x | −0.12 / −6.7 | −0.11 / −4.8 | +0.01 / −3.4 | 0% |  | rejected |
| H5 | without Beat The Market V2 | 37.5% | 32.6% | 1.13 | 1.01 | −39% | 34x | +0.02 / −0.0 | +0.02 / −5.7 | −0.02 / −4.9 | 45% |  | rejected |
| H5 | without QLD FTLT | 35.8% | 30.8% | 1.13 | 1.00 | −32% | 33x | +0.07 / +7.3 | −0.06 / +1.7 | +0.00 / −0.8 | 70% |  | rejected |
| H5 | Anti-chop in place of Simple S&P 500 | 42.5% | 36.6% | 1.15 | 1.02 | −44% | 39x | −0.02 / −6.9 | +0.06 / −3.8 | −0.04 / −8.7 | 6% |  | rejected |
| H5 | Anti-chop in place of QLD FTLT | 40.0% | 34.6% | 1.11 | 0.99 | −39% | 32x | +0.02 / −2.0 | −0.03 / −3.7 | −0.01 / −8.5 | 0% |  | rejected |
| H5 | Anti-chop as a 5th rule (20% each) | 40.2% | 34.7% | 1.10 | 0.98 | −42% | 33x | −0.02 / −5.6 | −0.01 / −4.0 | −0.01 / −7.5 | 0% |  | rejected |
| H6 | target vol 20.0% (20 d) | 27.3% | 23.4% | 1.16 | 1.02 | −29% | 33x | +0.02 / +8.0 | +0.03 / +9.6 | −0.04 / +31.8 | 83% | 43% | rejected (loses to the frontier) |
| H6 | cut 50% if drawdown exceeds 29.0% | 36.4% | 31.4% | 1.11 | 0.99 | −37% | 33x | +0.00 / +0.0 | −0.02 / −1.0 | −0.04 / +13.7 | 7% |  | rejected |

### Blend 4 (no leverage)

| Hyp. | Candidate | CAGR | CAGR after tax | Sharpe | Sharpe after tax | Max drawdown | Turnover/yr | Δ inside (Sharpe / drawdown p.p.) | Δ outside | Δ pre-2011 | Bootstrap | Synthetics | Verdict |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| | **Reference** | 21.6% | 18.5% | 1.15 | 0.99 | −21% | 33x | | | | | | |
| H1 | risk parity L=91 | 22.2% | 19.0% | 1.20 | 1.03 | −20% | 35x | +0.06 / +0.9 | +0.02 / −0.6 | −0.01 / +4.4 | 73% | 31% | rejected |
| H1 | 1/max drawdown L=871 | 21.8% | 18.6% | 1.17 | 1.01 | −20% | 34x | +0.02 / +1.3 | +0.02 / +0.6 | +0.01 / +0.6 | 52% | 39% | rejected |
| H1 | inv-vol L=91 | 21.8% | 18.7% | 1.16 | 1.01 | −21% | 34x | +0.05 / +0.5 | −0.02 / −0.9 | −0.01 / +4.0 | 45% |  | rejected |
| H2 | partial remap λ=0.5 | 29.5% | 25.3% | 1.13 | 0.99 | −29% | 32x | +0.01 / −8.1 | −0.01 / −7.5 | +0.02 / −13.5 | 0% | 91% | rejected |
| H2 | QQQ→QLD only | 33.2% | 28.6% | 1.08 | 0.96 | −34% | 32x | −0.01 / −13.1 | −0.06 / −12.6 | +0.02 / −25.6 | 0% |  | rejected |
| H2 | QLD→TQQQ only (QQQ stays QQQ) | 25.5% | 21.8% | 1.19 | 1.03 | −24% | 33x | +0.04 / −2.5 | +0.04 / −2.0 | +0.02 / −4.1 | 7% | 78% | rejected |
| H3 | min_change=0.30 | 20.6% | 17.7% | 1.14 | 1.00 | −22% | 10x | +0.04 / −0.6 | −0.02 / +1.2 | −0.01 / +6.2 | 44% |  | rejected |
| H3 | confirm the signal for 2 days | 19.0% | 16.2% | 1.03 | 0.88 | −27% | 17x | −0.00 / +5.0 | −0.19 / −8.2 | −0.13 / −16.8 | 13% |  | rejected |
| H4 | defense: all in BIL | 21.6% | 18.5% | 1.15 | 1.00 | −21% | 32x | −0.00 / −0.2 | +0.00 / −0.4 | −0.01 / −0.0 | 0% |  | rejected |
| H4 | defense: all in IEF | 21.7% | 18.6% | 1.16 | 1.00 | −21% | 32x | +0.06 / +0.6 | −0.04 / +0.7 | +0.04 / +0.2 | 41% |  | rejected |
| H4 | PSQ → cash (BIL) | 20.4% | 17.5% | 1.09 | 0.94 | −21% | 33x | −0.01 / +0.1 | −0.09 / +0.0 | +0.00 / +2.8 | 5% |  | rejected |
| H4 | PSQ removed (up: QQQ; down: SHY) | 20.2% | 17.3% | 1.08 | 0.93 | −21% | 30x | −0.01 / +0.2 | −0.11 / +0.2 | +0.01 / +2.9 | 4% |  | rejected |
| H5 | without Simple S&P 500 | 22.8% | 19.5% | 1.22 | 1.05 | −22% | 41x | −0.01 / −0.6 | +0.10 / +0.5 | −0.03 / −0.5 | 71% | 36% | inconclusive |
| H5 | without Pop Bot | 20.3% | 17.3% | 1.01 | 0.87 | −25% | 24x | −0.14 / −4.0 | −0.11 / −2.2 | +0.02 / −6.2 | 1% |  | rejected |
| H5 | without Beat The Market V2 | 22.5% | 19.4% | 1.16 | 1.02 | −22% | 33x | +0.02 / −0.6 | +0.03 / −3.6 | −0.01 / −3.8 | 39% |  | rejected |
| H5 | without QLD FTLT | 20.5% | 17.6% | 1.14 | 0.98 | −18% | 32x | +0.08 / +5.3 | −0.09 / +1.1 | −0.01 / −1.0 | 53% |  | rejected |
| H5 | Anti-chop in place of Simple S&P 500 | 26.2% | 22.4% | 1.15 | 0.99 | −28% | 39x | −0.04 / −7.2 | +0.03 / −4.5 | −0.04 / −11.7 | 0% |  | rejected |
| H5 | Anti-chop in place of QLD FTLT | 24.5% | 21.0% | 1.12 | 0.97 | −24% | 32x | +0.02 / −3.2 | −0.06 / −4.0 | −0.01 / −11.4 | 0% |  | rejected |
| H5 | Anti-chop as a 5th rule (20% each) | 24.5% | 21.0% | 1.12 | 0.97 | −27% | 33x | −0.03 / −5.5 | −0.02 / −4.0 | −0.01 / −9.2 | 0% |  | rejected |
| H6 | target vol 10.0% (20 d) | 14.9% | 12.7% | 1.18 | 1.00 | −16% | 33x | +0.01 / +5.7 | +0.02 / +6.4 | −0.07 / +21.8 | 76% | 35% | rejected (only deleverages) |
| H6 | cut 50% if drawdown exceeds 17.4% | 21.4% | 18.3% | 1.15 | 0.99 | −21% | 33x | +0.00 / +0.0 | +0.00 / +0.0 | −0.00 / +7.3 | 2% |  | rejected |

**In the three drawdowns** (after-tax return over the period; the leveraged version is the one that
matters):

| | Covid (Feb-Mar 2020) | 2022 bear market | 2025 tariffs | Since 1988: CAGR after tax / Sharpe / drawdown |
|---|---:|---:|---:|---:|
| Leveraged Blend 4 (reference) | −32% | −1% | −31% | 28.0% / 0.75 / −62% |
| without Simple S&P 500 | −24% | +18% | −29% | 27.4% / 0.75 / −62% |
| 1/max drawdown L=871 | −31% | +6% | −30% | 28.4% / 0.76 / −63% |
| 50/50 blend | −25% | +5% | −24% | 23.1% / 0.74 / −50% |
| QLD→TQQQ only | −19% | +22% | −19% | 20.3% / 0.75 / −41% |

In the history since 1988 they all have the same Sharpe (0.74 to 0.76). That is the strongest
evidence that the differences in 2011-2026 belong to the period and not to the rules.

![Equity and drawdown: leveraged](figures/blend4opt_equity_dd_leveraged.png)

![Equity and drawdown: Blend 4](figures/blend4opt_equity_dd_blend4.png)

## 3. What each hypothesis showed

**H1. Weights across the rules (48 attempts).** Inverse-vol, risk parity and weighting by max
drawdown, recomputed at the end of each month using only the past. The historical gain is +0.02 to
+0.04 of Sharpe and 1 to 2 p.p. of drawdown. Risk parity loses the gain out of sample (+0.01 and
0.0 p.p.). Weighting by drawdown passes inside and outside, but worsens pre-2011, the +20%
neighbor does not hold the gain and, in the synthetics, it loses to the reference in 62% of paths.
**Equal weight stays.**

**H2. Degree of leverage (30).** "Only touch the leverage" frontier:

| | CAGR after tax | Sharpe after tax | Max drawdown |
|---|---:|---:|---:|
| 70% Blend 4 + 30% cash | 13.0% | 0.96 | −15% |
| Blend 4 | 18.5% | 0.99 | −21% |
| remap 20% | 21.2% | 0.99 | −25% |
| **50/50 blend** (same as "remap 1.5x") | 25.3% | 0.99 | −29% |
| remap 80% | 29.4% | 0.99 | −34% |
| Leveraged Blend 4 | 32.1% | 1.00 | −37% |

- Each 1 p.p. less drawdown costs about 0.9 p.p. of CAGR. There is no "optimal" point: it is a
  preference.
- **Partial remap QQQ→QLD only** (no TQQQ) is worse than the frontier: Sharpe −0.04. Rejected.
- **QLD→TQQQ only, with QQQ unleveraged** (3x only on the buy-the-dip legs): 21.8% after tax,
  Sharpe 1.03, drawdown −24%. Historically it beats the frontier by 1.5 p.p. of drawdown. In the
  synthetics it falls exactly on the frontier (Sharpe −0.01). **Inconclusive**, and it earns 10
  p.p. less than the leveraged version.

![Frontier](figures/blend4opt_frontier.png)

**H3. Turnover and tax (26).** `min_change` between 1% and 20% gives an **identical** result: the
targets move in steps of 25 p.p., so the 5 p.p. band never holds anything back. At 30% the
turnover drops from 33x to 10x and the Sharpe does not change inside, but worsens outside (−0.03).
Confirming the signal for 2 days halves the turnover and destroys the result (Sharpe −0.12,
drawdown −48%): the rules are fast on purpose. **Do not touch.** Tax costs 5 p.p. of CAGR in the
leveraged version and I found no way to reduce it without losing more than it costs.

**H4. Defense and PSQ (12).** SHY, BIL and SGOV give the same result (0.00 difference in Sharpe).
IEF helps inside and hurts outside (2022). **It makes no difference; keep SHY and BIL.** Removing
PSQ or swapping it for cash worsens the Sharpe by 0.03 to 0.06, almost all out of sample. **PSQ
stays.**

**H5. Composition (28).**

| Removing | Δ after-tax Sharpe (lev.) | Δ drawdown (lev.) |
|---|---:|---:|
| Simple S&P 500 | +0.07 | 0.0 p.p. |
| **Pop Bot** | **−0.12** | **−6.7 p.p.** |
| Beat The Market V2 | +0.02 | −2.5 p.p. |
| QLD FTLT | 0.00 | +4.9 p.p. |

- **Anti-chop** comes in worse in all 5 forms tested (drawdown 2 to 12 p.p. larger). Rejected.
- **Without Simple S&P 500** is the strongest candidate of the study: Sharpe +0.07, same drawdown,
  +1.6 p.p. of CAGR after tax, passes the bootstrap (89%), the parameter perturbation (97%) and MOC
  (+0.09). But: inside the sample the gain is +0.01, pre-2011 it is −0.03, and in the synthetics
  it wins in 49% of paths (a coin flip). All the gain comes from 2019-2026. Turnover rises from
  33x to 41x. **Inconclusive.** It is the Finding 1 pattern: choosing what did best in the recent
  period.

**H6. Risk layer (26).** Vol targeting reduces drawdown (−29%) and return (23.4% after tax). On
the frontier, the same return costs −27% of drawdown: **it loses to simply using less leverage**.
In the walk-forward the chosen target changes with each window and the Sharpe ends 0.06 below the
reference. Drawdown cut: neutral or negative. **Rejected.**

**H7. Sleeve rebalancing (24).** 55 GDE / 45 RSST core, 25% sleeve, after tax:

| Rule | CAGR after tax | Max drawdown | Sleeve (min-max) | Sales per year |
|---|---:|---:|---:|---:|
| **Band 20-30%** (reference) | 19.2% | −35% | 20-30% | 0.5 |
| Band 15-35% | 19.5% | −35% | 21-35% | 0.25 |
| Annual | 19.3% | −35% | 21-34% | 0.95 |
| Never sells (only the contribution rebalances) | 23.1% | −34% | 24-77% | 0 |

- Bands of ±4 to ±12 p.p.: a difference of 0.5 p.p. of CAGR and 0.01 of Sharpe, without changing
  the drawdown. In the 10-year Monte Carlo the median goes from 19.3% to 19.6% with the same
  drawdown (−32%).
- "Contribution only" earns more because the sleeve reaches 54-77% of the portfolio. With a
  monthly contribution of 10% of the initial equity it still reaches 54%. In the Monte Carlo the
  chance of a drawdown worse than −40% rises from 16% to 19%.
- **Keep 20-30%.** 15-35% is equivalent and sells half as often; the choice is operational.

## 4. Robustness of the finalists

| Finalist (leveraged) | Bootstrap | Synthetics: P(higher Sharpe) | Synthetics: median Δ Sharpe | Perturbed rules: P(higher Sharpe) | MOC since 2016: Δ Sharpe / drawdown | Walk-forward: Δ Sharpe |
|---|---:|---:|---:|---:|---:|---:|
| without Simple S&P 500 | 89% | 49% | −0.00 | 97% | +0.09 / +2.2 | n/a |
| risk parity L=91 | 81% | 35% | −0.02 | 73% | +0.00 / +2.5 | +0.02 |
| 1/max drawdown L=871 | 73% | 38% | −0.01 | 43% | +0.01 / +2.2 | +0.03 |
| QLD→TQQQ only | 98% | 42% | −0.01 | 87% | +0.08 / +13.3 | n/a |
| 50/50 blend | 100% | 6% | −0.01 | 5% | +0.00 / +7.5 | n/a |
| target vol 20% | 83% | 43% | −0.02 | 98% | −0.01 / +10.7 | −0.06 |

- **Bootstrap and perturbation resample the same history.** A candidate that nailed 2019-2026
  passes both. The **synthetics run the rule on new sequences**, and there none beats the
  reference in more than half of the paths.
- **Deflated Sharpe (194 attempts):** the Sharpe of the best candidate's gain is 0.18 (leveraged)
  and 0.33 (Blend 4). The maximum expected from chance among 194 attempts is 0.8 to 1.5. **DSR =
  0.00 to 0.02.** Without deflating anything, the probability that the gain is real is 77% and
  91%: below 95% even if it were the only attempt.
- Also counting the ~2,000 strategies of the universe, the reference's own DSR remains 0.00. That
  was already in `00-summary.md` and has not changed.
- **MOC** (15:45 signal, order at the close, since Mar 2016): the leveraged reference goes from
  36.3% to 39.9% a year after tax. The ordering of the candidates does not change.

## 5. Recommendation: the complete rule (no change)

```
EVERY DAY, AFTER THE CLOSE (adjusted prices, data only up to the day):

RULE 1  Simple S&P 500                               (25%)
  IF MA21(SPY) > MA210(SPY)       -> QLD
  ELSE IF RSI10(QQQ) < 30         -> QLD
  ELSE IF SPY > MA31(SPY)         -> QLD
  ELSE                            -> SHY

RULE 2  Pop Bot                                      (25%)
  TEST = RSI20(BND) > RSI20(SPY)
  IF RSI60(SPY) > 50
      IF TEST -> TQQQ   ELSE -> BIL
  ELSE IF RSI200(IEF) < RSI200(TLT)
      IF TEST -> TQQQ   ELSE -> BIL
  ELSE                            -> BIL

RULE 3  Beat The Market V2                           (25%)
  IF MA21(SPY) > MA210(SPY)
      IF RSI10(QQQ) > 80          -> SHY
      ELSE IF RSI60(QQQ) > 60     -> SHY
      ELSE IF Vol7(QQQ) > 3%      -> SHY
      ELSE                        -> QLD
  ELSE
      IF RSI10(QQQ) < 30
          IF RSI2(QQQ) < 30       -> QLD
          ELSE                    -> SHY
      ELSE IF SPY > MA31(SPY)     -> QLD
      ELSE                        -> SHY

RULE 4  QLD For The Long Term                        (25%)
  IF SPY > MA200(SPY)
      IF RSI10(QQQ) > 81          -> PSQ
      ELSE                        -> QLD
  ELSE
      IF RSI10(QQQ) < 30          -> TQQQ
      ELSE IF RSI10(SPY) < 30     -> SSO
      ELSE IF QQQ < MA20(QQQ)     -> the one with the higher RSI10 between PSQ and SHY
      ELSE                        -> QLD

COMBINE
  target[asset] = sum of 25% for each rule that picked the asset
  IF some asset moved more than 5 p.p. since the last executed target
      -> at the NEXT DAY'S OPEN, sell and buy until the target
  ELSE -> do nothing

SLEEVE IN THE PORTFOLIO
  target 25%; the monthly contribution goes to the side below target;
  sell only if the sleeve leaves 20-30%, going back to 25%.
```

The signals always use the original assets (SPY, QQQ, BND, IEF, TLT). Only the asset bought is
the leveraged one: QQQ becomes QLD, QLD becomes TQQQ, SPY becomes SSO.

**For a smaller drawdown** (the only alternative the study supports): in each order, half of the
money goes into the original asset and half into the leveraged one (QQQ+QLD, QLD+TQQQ, SPY+SSO).
It gives 25.3% a year after tax and a −29% drawdown, with the same Sharpe. Do not use vol
targeting or a drawdown cut for this.

**In paper trading**, it is worth logging two shadow curves, without trading them: "without Simple
S&P 500" and "QLD→TQQQ only". They are the two that only time can settle.

## 6. Protocol used and deviations

- **Acceptance:** after-tax Sharpe ≥ +0.02 **or** drawdown ≥ 1 p.p. better, without worsening the
  other by more than 0.05 / 1 p.p., over the full period, out of sample and pre-2011, in ≥ 70% of
  the bootstrap, with the ±20% neighbors keeping the gain. Then: comparison with the frontier and
  with the synthetics.
- **Deviation 1, materiality.** The floor of +0.02 / 1 p.p. was set **after** the first round,
  which flagged gains of 0.005 of Sharpe as an "improvement". It is a decision made while looking
  at the result. It only made the filter harsher: without it, risk parity and weighting by
  drawdown would pass the literal criterion and would fall in the synthetics all the same.
- **Deviation 2, frontier.** By the literal criterion, every reduction in leverage "passes" (falls
  less, same Sharpe). I separated those cases as a "risk choice" and required the others to beat
  the frontier by ≥ 1 p.p. of drawdown at the same CAGR.
- **Deviation 3, walk-forward.** `tbt/optimize.walk_forward` only accepts classes from
  `tbt.strategy`, not Composer trees. I did the same design on the daily returns: every 2 years,
  starting in 2015, it picks the parameter with the highest after-tax Sharpe in the past and uses
  it for the next 2 years.
- **Grids** in steps of a 1.2 ratio, so that each point's neighbor is at ±20%.
- **Bug in `tbt/`:** I found none. One observation that is not a bug: in Blend 4 at equal weight
  the 5 p.p. `min_change` is inert (any value below 25 p.p. gives the same result).

## 7. What was left untested

- **Combinations** of hypotheses (e.g. 3 rules + risk weights). On purpose: each combination
  multiplies the attempts and no piece passed on its own.
- **Internal parameters of the rules** (averaging windows, RSI thresholds). Out of scope; the
  perturbation in `00-summary.md` already shows they sit at a peak.
- **MOC before 2016** and MOC for Anti-chop (there are no 15:45 weights in cache for it).
- **SGOV before 2020:** BIL was used in its place. In the long history (1988+) SGOV does not
  enter.
- **Synthetics with 120-day blocks** and for hypotheses H3, H4 and the rest of H5. 20-day blocks
  break long trends, which weighs against 200-day average rules (equally for the reference and
  for the candidates).
- **Other windows** for vol targeting (fixed at 20 days) and other factors for the drawdown cut
  (fixed at 50%).
- **Whole shares, minimum commission and tax computed in reais.** They change the level, not the
  order.
- **H7 in the Monte Carlo with contributions** (the portfolio bootstrap does not model
  contributions) and with a core other than 55/45.
- **Other defense assets** (TLT, gold) and another inverse in place of PSQ.
- **23-hour trading day** (2026-12-06): no data.

## 8. Files (sections 1-7)

| File | Contents |
|---|---|
| `trials.csv` | The 194 attempts, with all metrics |
| `candidates.csv` | One row per candidate, with verdict, frontier, synthetics, perturbation and MOC |
| `reference.csv`, `ref_u.csv`, `ref_l.csv` | Reference metrics and curves |
| `frontier.csv`, `synthetic.csv`, `perturbation.csv`, `moc.csv`, `dsr.csv` | Tests of section 4 |
| `trials_h1..h7.csv`, `candidates_h1..h6.csv`, `ret_h*.pkl`, `*_paths.csv` | Intermediates |
| `blend4opt_equity_dd_leveraged.png`, `blend4opt_equity_dd_blend4.png`, `blend4opt_frontier.png` | Figures |

All in `output/blend4/optimization/`. To redo everything (about 5 minutes):

```
uv run python -m scripts.blend4.optimize_blend4 all
uv run python -m scripts.blend4.optimize_blend4_final front h7 synth pert moc dsr merge front verdict figs
```

---

## 9. Unified Blend 4: standardized defense, regime trigger and consolidated exposure

**Result: none of the 56 new configurations improves Blend 4 robustly.** What can be gained is
simplicity: a version with 4 ETFs instead of 6 and the same result.

Period Feb 2011-Nov 2026, manual execution (signal at the close, order at the next open), after
tax. Same protocol as sections 1 to 8. Script: `scripts/blend4/optimize_blend4_unified.py` (38 s). Total
attempts: 250.

### 9.1 Why the ceiling is low

The defense (SHY + BIL) takes on average **26% of the portfolio** (40% in 2022, 17% in 2019).
Changing the defense asset only touches that slice. Even the best asset seen after the fact (gold)
would add about 2 p.p. a year, with its own volatility of 6%.

### 9.2 Leveraged (reference: 32.1% a year, Sharpe 0.997, drawdown −36.8%)

| Idea | Return | Sharpe | Drawdown | Δ Sharpe 2011-18 | Δ Sharpe 2019-26 | Bootstrap | Verdict |
|---|---:|---:|---:|---:|---:|---:|---|
| Defense only in BIL | 32.1% | 0.997 | −36.9% | −0.00 | +0.00 | 0% | same |
| Defense only in SHY | 32.1% | 0.996 | −36.7% | +0.00 | −0.00 | 0% | same |
| Defense only in IEF | 32.2% | 1.000 | −36.3% | +0.03 | −0.02 | 34% | rejected (loses in 2022) |
| Defense only in TLT | 32.4% | 0.997 | −36.2% | +0.08 | −0.07 | 38% | rejected (2022: −21% against −1%) |
| Defense only in gold (GLD) | 33.6% | 1.010 | −35.8% | +0.00 | +0.02 | 39% | rejected (no test before 2011) |
| 50% BIL + 25% IEF + 25% GLD | 32.6% | 1.005 | −36.4% | +0.01 | +0.01 | 27% | rejected (below the floor) |
| **IEF if above MA200, else BIL** | 32.4% | 1.006 | −36.6% | +0.02 | +0.00 | 34% | rejected (below the floor) |
| TLT if above MA200, else BIL | 32.6% | 1.010 | −36.1% | +0.05 | −0.02 | 45% | rejected |
| IEF if SPY×TLT correlation < 0, else BIL | 32.4% | 1.006 | −36.3% | +0.04 | −0.01 | 40% | rejected |
| Highest 126 d return among BIL/IEF/TLT/GLD/UUP | 33.9% | 1.032 | −37.2% | −0.00 | +0.07 | 60% | rejected (the 105 d neighbor falls −40.6%) |
| Highest 60-151 d return among BIL/IEF/GLD | 32.0-32.7% | 0.99-1.00 | −37.2% | −0.03 to −0.01 | +0.00 to +0.03 | 29-37% | rejected |
| **Consolidated exposure + BIL** | 32.2% | 0.998 | −36.9% | −0.01 | +0.01 | 2% | same |

Materiality floor: +0.02 of Sharpe or 1 p.p. of drawdown. Bootstrap: fraction of 2,000 paths in
which the candidate passes the acceptance criterion (needs 70%). The version without leverage
gives the same picture (`candidates.csv`).

### 9.3 What the numbers say

1. **Standardizing the defense is free.** BIL everywhere gives an identical result. The SHY × BIL
   difference between the rules is just inheritance from the authors.
2. **Long bonds as a defense is a bet on interest rates.** It helped in 2011-2018 and gave it all
   back in 2022.
3. **The best-behaved trigger is "IEF only in an uptrend".** It gains a little in 2011-18,
   2019-26 and before 2011, with all three windows (167, 200, 240). But the gain is +0.01 of
   Sharpe: below the floor and with 6 more switches a year.
4. **Momentum rotation with gold and the dollar does not hold up.** The best point (126 d) has bad
   neighbors and a gain only out of sample.
5. **Netting PSQ against QQQ changes nothing**, but it takes two ETFs out of the portfolio.

### 9.4 Unified Blend 4 (equivalent, simpler)

Same 4 rules and same signals. Only the assembly changes: from 6 ETFs (QLD, TQQQ, SSO, PSQ, SHY,
BIL) to 4.

```
every day, after the close:
  run the 4 rules (R1..R4, see section 5); each is worth 25%
  B = 2 × (weight in QQQ + weight in SPY) + 3 × (weight in QLD) − (weight in PSQ)   # Nasdaq exposure
  if B > 2:        TQQQ = B − 2 ; QLD = 3 − B
  else if B ≥ 0:   QLD = B / 2
  else:            PSQ = −B
  BIL = whatever is left
  only send an order at the next open if some asset moved more than 5 p.p.

optional (gain below the floor, not yet recommended):
  swap BIL for IEF while IEF > MA200(IEF)
```

Result: 32.2% a year, Sharpe 0.998, drawdown −36.9%, 35 switches a year (reference: 33).

### 9.5 Untested

- Consolidated + IEF trigger together.
- Gold, dollar and momentum before 2011 (the long history has neither GLD nor UUP).
- Synthetic markets for the new candidates (none reached that stage).
- Redesign of the risk-on rules, which are the other 74% of the portfolio.

---

## 10. Round 2: long history (testfol.io), sector and simple bases

Names: **M4X** = the original leveraged Blend 4 (6 ETFs). **M4U** = the unified version (4 ETFs).
Scripts: `scripts/data/testfolio.py` (collector, 26 series in `data/testfolio/`) and
`scripts/blend4/optimize_blend4_long.py` (15 s). Everything after tax and with the order at the next
open. Before 2011 the ETFs are reconstructed and the order executes at the close of the signal day
itself (optimistic), the same for every row.

### 10.1 M4U × M4X

| | M4X | M4U |
|---|---:|---:|
| Return per year, 2011-2026 | 32.1% | 32.2% |
| Sharpe, 2011-2026 | 0.997 | 0.998 |
| Max drawdown, 2011-2026 | −36.8% | −36.9% |
| Sharpe, 1987-2026 | 0.752 | 0.744 |
| Max drawdown, 1987-2026 | −62.2% | −63.8% |
| Days with TQQQ in the portfolio | 29% | 24% |
| Days with PSQ in the portfolio | 6% | 2% |
| Average weight | 65% QLD, 7% TQQQ, 26% SHY/BIL, 1.5% PSQ | 66% QLD, 6% TQQQ, 27% BIL, 0.5% PSQ |

Year by year the largest difference is 1.6 p.p. (2022: −1.2% × +0.4%); see `unified_by_year.csv`
and `fig_unified.png`. They are the same strategy; M4U just has fewer assets and fewer small
orders.

### 10.2 Was 2022 an exception? No.

Every drop of 15% or more in the S&P 500 since 1962, peak to trough (`market_drawdowns.csv`):

| Drawdown | S&P 500 | Cash | IEF | TLT | Gold |
|---|---:|---:|---:|---:|---:|
| 1962 | −26% | +1% | +1% | +2% | n/a |
| 1966 | −21% | +3% | +1% | 0% | n/a |
| 1968-70 | −33% | +10% | −5% | **−15%** | −10% |
| 1973-74 | −45% | +14% | +1% | **−6%** | +139% |
| 1980 | −16% | +2% | −5% | **−4%** | −30% |
| 1980-82 | −20% | +26% | +21% | +16% | −46% |
| 1987 | −33% | +1% | −6% | **−10%** | +5% |
| 1990 | −19% | +2% | 0% | **−4%** | +7% |
| 1998 | −19% | +1% | +4% | +6% | −7% |
| 2000-02 | −47% | +10% | +38% | +35% | +12% |
| 2007-09 | −55% | +2% | +20% | +25% | +25% |
| 2018 | −19% | +1% | +3% | +5% | +5% |
| 2020 | −34% | 0% | +6% | +14% | −4% |
| 2022 | −24% | +1% | −15% | **−29%** | −7% |
| 2025 | −19% | +1% | +3% | +1% | +2% |

Long bonds fell together with the stock market in 6 of the 15 drawdowns. The daily correlation
between stocks and TLT was positive from 1960 to 1999 (+0.06 to +0.38 per decade) and negative
only from 2000 to 2019 (−0.19 and −0.42). What was atypical were those two decades; 2022 was just
the worst case of the old regime. Gold also fails: −30% and −46% in the 1980-82 drawdowns.

#### Defense inside the strategy, 1987-2026 (after-tax Sharpe; `long_defense.csv`)

| Defense | 1987-99 | 2000-10 | 2011-18 | 2019-26 | 1987-2026 | Return 1987-2026 |
|---|---:|---:|---:|---:|---:|---:|
| M4X (SHY + BIL) | 0.70 | 0.61 | 0.88 | 1.10 | 0.752 | 28.0% |
| BIL | 0.69 | 0.60 | 0.88 | 1.10 | 0.748 | 27.7% |
| IEF | 0.70 | 0.67 | 0.92 | 1.08 | 0.771 | 28.9% |
| TLT | 0.70 | 0.69 | 0.96 | 1.03 | 0.776 | 29.2% |
| ZROZ | 0.69 | 0.74 | 1.09 | 0.99 | 0.796 | 30.6% |
| TMF | 0.66 | 0.79 | 1.17 | 0.79 | 0.781 | 30.7% |
| Gold | 0.63 | 0.66 | 0.90 | 1.14 | 0.758 | 28.6% |
| IEF if above MA200, else BIL | 0.69 | 0.65 | 0.90 | 1.10 | 0.765 | 28.6% |
| Highest 126 d return among 5 assets | 0.65 | 0.56 | 0.93 | 1.17 | 0.737 | 27.3% |

Reading: over 40 years, long bonds added +0.02 to +0.04 of Sharpe and 1 to 2.6 p.p. a year. But
those 40 years are the fall in interest rates from 9% to 1%, which does not repeat starting from
4%. When rates rise (2019-26), the gain turns into a loss: TMF falls to 0.79 and the max drawdown
goes to −57%. **IEF is the defensible middle ground**: it never lost more than 0.02 in a period
and gained 0.02 overall. Momentum rotation was the worst over the long run, and its gain in
2019-26 was sample luck.

### 10.3 Sector (TECL, SOXL, ROM, USD) in place of QLD/TQQQ

2011-2026 with real ETFs (`trials_sector.csv`); before 2011 with simulated series
(`long_sector.csv`).

| Swap | Return | Sharpe | Drawdown | Sharpe 1987-99 | Sharpe 2000-10 | Verdict |
|---|---:|---:|---:|---:|---:|---|
| M4X | 32.1% | 0.997 | −36.8% | 0.70 | 0.61 | |
| TQQQ → TECL | 32.4% | 0.995 | −36.7% | 0.66 | 0.55 | same since 2011, worse before |
| TQQQ → SOXL | 34.7% | 1.003 | −38.6% | n/a | n/a | more return and more drawdown; no data before 2001 |
| QLD → ROM | 32.8% | 0.957 | −38.4% | 0.51 | 0.57 | rejected (−73% drawdown in 1987-99) |
| QLD → ROM and TQQQ → TECL | 33.1% | 0.952 | −39.2% | 0.46 | 0.48 | rejected |
| QLD → USD | 38.4% | 0.913 | −55.1% | n/a | n/a | rejected |

None improves the Sharpe. The extra return is paid for with a larger drawdown, and the signals are
still measured on QQQ, so the swap is just concentration in a sector that did well in the sample.

### 10.4 Are the rules worth the complexity? Yes.

| Basis | Return 2011-26 | Sharpe | Drawdown | Sharpe 1987-2026 | Drawdown 1987-2026 |
|---|---:|---:|---:|---:|---:|
| **M4X** | 32.1% | 0.997 | −36.8% | 0.752 | −62% |
| Constant exposure (66% QLD + 6% TQQQ + 27% BIL) | 25.7% | 0.746 | −66.9% | 0.468 | −99% |
| Hold QLD only | 27.4% | 0.781 | −63.7% | 0.490 | −99% |
| QLD if SPY > MA200, else BIL | 18.1% | 0.652 | −44.0% | 0.509 | −85% |

The 4 rules add +0.25 of Sharpe over the same average exposure without a signal and cut the
drawdown in half. The simple 200-day-average rule does not come close.

### 10.5 Untested (round 2)

- Redesign of the internal conditions of the 4 rules (RSI thresholds, averages). This is where the
  overfitting risk is greatest.
- Symphonies in the study that use TECL/SOXL with signals of their own; here only the asset bought
  was swapped.
- Simulated series have no open price: before 2011 the execution is optimistic.

---

## 11. Round 3: idle cash, gold and managed futures as a defense

Names: **M4** = Blend 4; **M4X** = leveraged; **M4U** = unified; **M4UX** = unified and leveraged.
Table for M4X, after tax (from an earlier version of `optimize_blend4_unified.py`; its CSVs are kept in the private archive). KMLM and DBMF use
the simulated series from testfol.io (real KMLM only since Dec 2020, DBMF since May 2019).

| Defense | Return 2011-26 | Sharpe | Drawdown | Δ Sharpe 2011-18 | Δ Sharpe 2019-26 | Covid | 2022 | Bootstrap | Sharpe 2000-10 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| M4X (SHY + BIL) | 32.1% | 0.997 | −36.8% | | | −31.8% | −0.6% | | 0.61 |
| Idle cash (0%) | 31.6% | 0.985 | −37.1% | −0.01 | −0.02 | −32.2% | +0.4% | 0% | 0.59 |
| BIL | 32.1% | 0.997 | −36.9% | −0.00 | +0.00 | −32.1% | +0.9% | 0% | 0.60 |
| Gold | 33.6% | 1.010 | −35.8% | +0.00 | +0.02 | −33.1% | −7.6% | 39% | 0.66 |
| **KMLM** | 33.3% | 1.026 | −35.9% | +0.01 | +0.05 | −24.5% | +13.5% | 68% | 0.65 |
| DBMF | 32.2% | 0.985 | −39.1% | −0.05 | +0.02 | −34.0% | +11.3% | 15% | n/a |
| 50% gold + 50% KMLM | 33.5% | 1.025 | −35.4% | +0.01 | +0.04 | −28.9% | +2.6% | 64% | 0.66 |
| 50% BIL + 50% KMLM | 32.7% | 1.014 | −36.2% | +0.01 | +0.03 | −28.4% | +7.1% | 59% | 0.63 |

- **Idle cash costs 0.5 p.p. a year** against BIL: it is the interest that stops coming in on 26%
  of the portfolio.
- **KMLM is the best defense tested and ends up inconclusive:** +0.03 of Sharpe, it wins in the
  three periods with data and ends 2 points short of the bootstrap's 70% cutoff. Against it:
  before Dec 2020 it is a simulated index, the 2011-18 gain is only +0.01, and DBMF, which is the
  same asset class, gives the opposite result (−0.01).
- **Gold:** gain below the floor and worse than BIL in 1987-99 (0.63 against 0.69).

---

## 12. Round 4: final M4UX (ZROZ/BIL defense via MA200)

Definition in `scripts/blend4/m4ux.py`; numbers in `m4ux_final.csv`. After tax.

```
every day, after the close:
  run the 4 Blend 4 rules, 25% each
  B = 2 × (weight in QQQ + SPY) + 3 × (weight in QLD) − (weight in PSQ)
  if B > 2:        TQQQ = B − 2 ; QLD = 3 − B
  else if B ≥ 0:   QLD = B / 2
  else:            PSQ = −B
  defense = the rest, in ZROZ if ZROZ > MA200(ZROZ), else in BIL
  order at the next open only if some asset moved more than 5 p.p.
```

| | M4X | M4UX with BIL | M4UX (ZROZ/BIL) |
|---|---:|---:|---:|
| Sharpe 1987-99 | 0.70 | 0.69 | 0.70 |
| Sharpe 2000-10 | 0.61 | 0.59 | 0.66 |
| Sharpe 2011-18 | 0.88 | 0.88 | 1.02 |
| Sharpe 2019-26 | 1.10 | 1.11 | 1.14 |
| Sharpe 1987-2026 | 0.752 | 0.744 | 0.792 |
| Return per year 1987-2026 | 28.0% | 27.6% | 30.2% |
| Max drawdown 1987-2026 | −62% | −64% | −63% |
| 2011-2026, real ETFs: return | 32.1% | 32.2% | 34.2% |
| 2011-2026, real ETFs: Sharpe | 0.997 | 0.998 | 1.042 |
| 2011-2026, real ETFs: drawdown | −36.8% | −36.9% | −35.7% |
| Switches per year | 53 | 53 | 58 |

Joint test with the 55 GDE / 45 RSST core: `03-core-portfolio-m4ux.md`.

---

## 13. Round 5: M4UX simplifications (QLD only, TQQQ only, inverse at −1x/−2x/−3x)

Script: `scripts/blend4/m4ux_variants.py`; numbers in `m4ux_variants.csv`. After tax. Bootstrap against the
current M4UX.

| Variant | 2011-26: return | Sharpe | Drawdown | 2022 | Sharpe 1988-2026 | Drawdown 1988-2026 | Bootstrap | Average weight |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| **Current M4UX** (QLD + TQQQ, PSQ) | 34.2% | 1.04 | −35.7% | −3% | 0.827 | −63% | | QLD 66%, TQQQ 6%, ZROZ 12%, BIL 15%, PSQ 1% |
| QLD only (2x ceiling) | 31.7% | 1.01 | −34.8% | −6% | 0.820 | −61% | 58% | QLD 72%, ZROZ 12%, BIL 15%, PSQ 1% |
| TQQQ only (weight = B / 3) | 34.0% | 1.05 | −35.8% | −4% | 0.833 | −60% | 39% | TQQQ 50%, ZROZ 23%, BIL 26%, PSQ 1% |
| Inverse in QID, same exposure | 34.3% | 1.04 | −35.7% | −3% | 0.829 | −63% | 0% | same, no PSQ |
| Inverse in SQQQ, same exposure | 34.3% | 1.04 | −35.7% | −3% | 0.831 | −63% | 0% | same, no PSQ |
| 2x hedge (QID at PSQ's weight) | 35.2% | 1.06 | −35.8% | +8% | 0.831 | −65% | 54% | QID 1% |
| 3x hedge (SQQQ at PSQ's weight) | 36.1% | 1.08 | −35.9% | +19% | 0.832 | −66% | 63% | SQQQ 1% |
| No hedge (PSQ becomes cash) | 33.3% | 1.02 | −35.6% | −13% | 0.825 | −62% | 5% | no inverse |
| TQQQ only + 3x hedge in SQQQ | 36.0% | 1.09 | −35.9% | +18% | 0.841 | −64% | 57% | TQQQ 50%, SQQQ 1% |

- **TQQQ only is equivalent to the current M4UX.** Same exposure with half the capital in TQQQ and
  the other half in the defense. It takes one ETF out of the portfolio.
- **QLD only loses 2.5 p.p. a year**: it cuts the 24% of days in which the exposure goes above
  2x.
- **Swapping PSQ for QID or SQQQ with the same exposure changes nothing**: the net short position
  shows up on 2% of days.
- **A stronger hedge (PSQ's weight applied to SQQQ) gains +0.04 of Sharpe since 2011, but almost
  all of it comes from 2022** (+19% against −3%). From 1988 to 1999 it loses (0.77 against 0.80)
  and the max drawdown worsens by 3 p.p. Bootstrap of 63%: inconclusive.
- **Removing the hedge makes it worse**: 2022 becomes −13%.

---

## 14. Round 6: final M4UX (TQQQ only)

Definition in `scripts/blend4/m4ux.py`. Four assets: TQQQ, PSQ, ZROZ and BIL.

```
every day, after the close:
  run the 4 Blend 4 rules, 25% each
  B = 2 × (weight in QQQ + SPY) + 3 × (weight in QLD) − (weight in PSQ)
  if B ≥ 0:  TQQQ = B / 3
  else:      PSQ = −B                      # net short: about 2% of days
  defense = the rest, in ZROZ if ZROZ > MA200(ZROZ), else in BIL
  order at the next open only if some asset moved more than 5 p.p.
```

After tax: 34.0% a year, Sharpe 1.05 and drawdown of −35.8% in 2011-2026 (real ETFs); Sharpe 0.80
and drawdown of −60% in 1987-2026. Average weight: TQQQ 50%, ZROZ 23%, BIL 26%, PSQ 1%. About 60
switches a year.

PSQ stays at −1x. Swapping it for QID or SQQQ with the same exposure changes nothing; a stronger
hedge was inconclusive (gain concentrated in 2022); removing PSQ and staying in cash on days of
negative exposure worsens 2022 from −4% to −11%.

---

## 15. Round 7: can PSQ be dropped? (a step that may be simplified)

M4UX with TQQQ only, after tax. "Without PSQ" = on days of negative net exposure it stays in cash
(defense).

**When PSQ is active**

| | 2011-2026 (real ETFs) | 1988-2026 |
|---|---:|---:|
| Days with PSQ | 86 of 3,965 (2.2%) | 249 of 9,800 (2.5%) |
| Episodes | 29 | 98 |
| Average duration | 3 days | 2.5 days |
| Weight when active | 25% | 25% |

Days per year since 1988: 1988: 26, 1990: 5, 1994: 15, 1998: 1, 1999: 5, 2000: 2, 2001: 23, 2002:
23, 2003: 6, 2004: 2, 2007: 3, 2008: 30, 2009: 17, 2010: 5, 2011: 10, 2015: 8, 2016: 2, 2018: 2,
2022: 61, 2023: 3.

**Effect over the whole period**

| | 2011-26 with PSQ | without | 1988-2026 with PSQ | without |
|---|---:|---:|---:|---:|
| Return per year | 34.0% | 33.4% | 32.2% | 32.0% |
| Sharpe | 1.048 | 1.034 | 0.833 | 0.828 |
| Max drawdown | −35.8% | −35.4% | −60.4% | −60.8% |
| Days below −20% | 6.2% | 6.4% | 20.8% | 20.8% |
| Average drawdown | −6.1% | −6.2% | −11.7% | −11.9% |
| 12-month windows in which PSQ helps | 55% | | 48% | |
| 2022 bear market (2021-11-19 to 2022-12-28) | −3.9% | −11.3% | | |
| Calendar year 2022 | −3.8% | −10.8% | | |

Annual difference (with − without), in p.p., in the years where it exceeded 0.5: 1994: −0.9; 1998:
−2.6; 1999: −3.2; 2001: +2.5; 2002: +6.3; 2007: −2.4; 2008: +0.9; 2010: −3.0; 2011: +1.3; 2016:
+0.6; 2018: −0.6; 2022: +7.0; 2023: −2.2. From 1988 to 2026 it helped in 12 years, hurt in 11 and
did not move in 15. The sum is +4.1 p.p.; without the best year (2022) it becomes −2.9 p.p.

**Reading:** PSQ is a small bear-market insurance. It pays in 2002 and 2022, costs a little in
the up years, and does not change the max drawdown. Removing it costs 0.2 to 0.6 p.p. a year and
the difference is not statistically distinguishable. **Decision: keep.** The three-asset version
(TQQQ, ZROZ, BIL) is on record as a valid simplification.

---

## 16. Round 8: simplest possible version, with two assets (case study)

Same signals and same weight in TQQQ (B / 3, zero when B < 0). The rest always sits in a single
asset. After tax. Numbers from an earlier version of the script (CSV kept in the private archive).

| | M4UX (4 assets) | 3 assets (no PSQ) | TQQQ + ZROZ | TQQQ + BIL |
|---|---:|---:|---:|---:|
| Return per year 2011-26 (real ETFs) | 34.0% | 33.4% | 33.0% | 31.7% |
| Sharpe 2011-26 | 1.05 | 1.03 | 0.99 | 0.99 |
| Max drawdown 2011-26 | −35.8% | −35.4% | −40.3% | −36.3% |
| Worst year 2011-26 | −15% | −15% | −39% | −10% |
| 2022 bear market | −4% | −11% | −39% | −6% |
| Covid 2020 | −23% | −23% | −23% | −31% |
| Return per year 1988-2026 | 32.2% | 32.0% | 33.3% | 29.0% |
| Sharpe 1988-2026 | 0.833 | 0.828 | 0.842 | 0.775 |
| Max drawdown 1988-2026 | −60% | −61% | −59% | −63% |
| Sharpe 2000-10 | 0.66 | 0.65 | 0.75 | 0.59 |
| Sharpe 2019-26 | 1.07 | 1.05 | 0.94 | 1.10 |
| Switches per year | 60 | 59 | 52 | 52 |

- **TQQQ + BIL is the simple and safe version:** it loses 2.3 p.p. a year and 0.06 of Sharpe,
  with no surprise in any period. It is M4UX without the long-bond premium.
- **TQQQ + ZROZ earns the same over the long run, but has a 2022 of −39%.** Without the
  200-day-average filter, a fixed ZROZ falls together with the stock market when rates rise.
- **The ZROZ/BIL filter is what is worth the complexity:** it keeps almost all of ZROZ's gain and
  BIL's 2022. PSQ is the dispensable item (round 7).
