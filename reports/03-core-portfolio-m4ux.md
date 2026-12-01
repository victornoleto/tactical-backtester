# 55 GDE / 45 RSST core portfolio with an M4UX sleeve

*The numbers are produced by `scripts/portfolio/portfolio_m4ux.py` and `scripts/portfolio/portfolio_m4ux_report.py`
(1 min + 30 s); the second one writes a plain version of this report to
`output/portfolio/m4ux/REPORT.md`. Sections 1-10 are the full generated report; section 11 holds
the reading notes and the recommendation.*

Simulation from 1988 to Nov 2026: 10,000 initial + 1,000 per month, 15% tax, 5 bps cost,
liquidating at the end.

## 1. Summary

- **The sleeve improves the core portfolio at any size up to about 50%.** From 0% to 20%, the IRR
  goes from 14.6% to 18.9%, the Sharpe from 0.64 to 0.77 and the max drawdown from −47% to −34%.
- **The smallest drawdown is at 20%** (−34%) and **the highest Sharpe at 70%** (0.85). Above 50%
  the drawdown rises again up to the −60% of pure M4UX.
- **The return grows almost in a straight line with the sleeve**: each 10 p.p. adds about 1.9 p.p.
  of IRR.
- **Everything depends on M4UX's historical edge continuing.** In the Monte Carlo without edge,
  the sleeve stops beating the pure core (section 7).
- **Almost all of the history is simulated**: the real GDE and RSST exist since 2022 and 2023
  (section 10).

## 2. What is being tested

**Long-term core portfolio:** 55% GDE (0.9 × S&P 500 + 0.9 × gold) and 45% RSST (S&P 500 + managed
futures). One is never sold to buy the other; the contribution fixes the proportion.

**M4UX:** unified and leveraged Blend 4, built only with TQQQ (and PSQ on the rare days of negative
exposure).

```
every day, after the close:
  run the 4 Blend 4 rules, 25% each
  B = 2 × (weight in QQQ + SPY) + 3 × (weight in QLD) − (weight in PSQ)
  if B ≥ 0:  TQQQ = B / 3
  else:      PSQ = −B
  defense = the rest, in ZROZ if ZROZ > MA200(ZROZ), else in BIL
  order at the next open only if some asset moved more than 5 p.p.
```

![M4UX composition](figures/m4ux_f11_composition.png)

| Average weight (%) | TQQQ | ZROZ | BIL | PSQ | Days with ZROZ in the defense | Days without TQQQ |
|---|---:|---:|---:|---:|---:|---:|
| 1980s | 53.1 | 37.4 | 8.1 | 1.3 | 84% | 6.3% |
| 1990s | 55.5 | 27.1 | 17.1 | 0.3 | 66% | 3.0% |
| 2000s | 45.6 | 37.1 | 16.2 | 1.1 | 69% | 14.5% |
| 2010s | 51.2 | 28.4 | 20.2 | 0.3 | 62% | 4.0% |
| 2020s | 47.9 | 15.6 | 35.5 | 0.9 | 33% | 5.2% |
| 1988-2026 | 50.4 | 28.5 | 20.5 | 0.6 | 61% | 6.8% |

TQQQ stays almost always between 33% and 75% of M4UX; the remainder is the defense, which
alternates between ZROZ and BIL according to ZROZ's 200-day average.

**A step that may be simplified: PSQ.** The net exposure is negative on about 2.5% of days (249 of
9,800 since 1988, in episodes of about 3 days; 61 of them in 2022). Swapping PSQ for cash on those
days, after tax: from 1988 to 2026 the return goes from 32.2% to 32.0% a year, the Sharpe from
0.833 to 0.828 and the max drawdown stays the same (−60%); from 2011 to 2026, 34.0% to 33.4% and
Sharpe from 1.05 to 1.03. PSQ's gain comes from two down years (+6.3 p.p. in 2002 and +7.0 in
2022); without the best year the balance is negative. It was kept as cheap bear-market insurance,
but the three-asset version (TQQQ, ZROZ, BIL) is a valid choice. Details in
`02-blend4-optimization.md`, round 7 (section 15).

**Core rule** (the one used throughout the report, except in section 8):

```
on contribution day (1st trading day of the month):
  target = F in M4UX, (1 − F) × 55% in GDE, (1 − F) × 45% in RSST
  split the contribution in proportion to what each bucket lacks to reach the target
every day:
  if the M4UX sleeve left F ± 5 p.p. of the total, transfer to go back to F
```

## 3. Sleeve from 0% to 100%

![Sweep](figures/m4ux_f01_sweep.png)

| Sleeve | Final equity | IRR | Sharpe | Max drawdown | Worst year | Actual sleeve (min-max) | Sales/year | Bootstrap × 0% |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 0% | 19.3M | 14.6% | 0.64 | −47% | −27% |  | 0.0 |  |
| 10% | 36.3M | 16.8% | 0.72 | −39% | −17% | 5%-15% | 0.3 | 87% |
| 20% | 65.5M | 18.9% | 0.77 | −34% | −12% | 15%-25% | 0.8 | 76% |
| 30% | 117.8M | 20.9% | 0.80 | −35% | −12% | 25%-35% | 1.5 | 62% |
| 40% | 204.1M | 22.9% | 0.82 | −39% | −13% | 35%-45% | 1.6 | 48% |
| 50% | 366.7M | 24.9% | 0.84 | −43% | −15% | 45%-55% | 1.8 | 34% |
| 60% | 648.1M | 27.0% | 0.85 | −46% | −15% | 55%-65% | 1.8 | 23% |
| 70% | 1.13B | 29.0% | 0.85 | −49% | −19% | 65%-75% | 1.5 | 15% |
| 80% | 1.88B | 30.8% | 0.85 | −53% | −22% | 75%-85% | 0.9 | 10% |
| 90% | 2.91B | 32.4% | 0.84 | −58% | −25% | 85%-95% | 0.2 | 6% |
| 100% | 4.36B | 33.9% | 0.83 | −60% | −29% |  | 0.0 | 4% |

Total contributed: 476k. Bootstrap: fraction of 2,000 paths in which the portfolio with a sleeve
passes the acceptance criterion against the pure core (an improvement of 0.02 of Sharpe or 1 p.p.
of drawdown without worsening the other); the cutoff is 70%.

![Risk and return](figures/m4ux_f02_risk_return.png)

The same test starting in 2000 (without the reconstructed stretch of RSST) and in 2011 (real ETFs
in M4UX):

| Sleeve | IRR 2000-26 | Sharpe | Drawdown | IRR 2011-26 | Sharpe | Drawdown |
|---|---:|---:|---:|---:|---:|---:|
| 0% | 14.9% | 0.61 | −47% | 16.5% | 0.77 | −34% |
| 10% | 17.0% | 0.68 | −39% | 18.4% | 0.85 | −33% |
| 20% | 18.8% | 0.74 | −36% | 20.1% | 0.91 | −32% |
| 30% | 20.8% | 0.79 | −37% | 22.1% | 0.97 | −32% |
| 40% | 22.6% | 0.81 | −40% | 23.9% | 1.01 | −32% |
| 50% | 24.5% | 0.83 | −43% | 25.5% | 1.03 | −32% |
| 60% | 26.4% | 0.84 | −46% | 27.4% | 1.05 | −32% |
| 70% | 28.1% | 0.85 | −49% | 29.2% | 1.06 | −31% |
| 80% | 29.8% | 0.84 | −53% | 31.1% | 1.07 | −32% |
| 90% | 31.7% | 0.85 | −57% | 32.8% | 1.07 | −34% |
| 100% | 33.1% | 0.84 | −60% | 34.6% | 1.07 | −36% |

## 4. Curves and drawdowns

![Equity](figures/m4ux_f03_equity.png)

|  | Final equity | IRR | Sharpe | Max drawdown | Worst year |
|---|---:|---:|---:|---:|---:|
| GDE/RSST only | 19.3M | 14.6% | 0.64 | −47% | −27% |
| 20% M4UX | 65.5M | 18.9% | 0.77 | −34% | −12% |
| 100% M4UX | 4.36B | 33.9% | 0.83 | −60% | −29% |
| QQQ only | 15.5M | 13.8% | 0.54 | −83% | −42% |
| SPY only | 5.7M | 10.2% | 0.51 | −55% | −37% |

![Drawdowns](figures/m4ux_f04_drawdowns.png)

Result of the unit value in each stock-market drawdown (peak to trough of the S&P 500):

| Sleeve | 1990 | 1998 | 2000-02 | 2007-09 | 2018 | Covid 2020 | 2022 | 2025 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 0% | −11% | −14% | −31% | −41% | −18% | −34% | −11% | −21% |
| 10% | −14% | −16% | −29% | −34% | −20% | −32% | −10% | −23% |
| 20% | −18% | −17% | −26% | −27% | −22% | −31% | −10% | −23% |
| 30% | −21% | −18% | −23% | −19% | −23% | −30% | −8% | −25% |
| 50% | −28% | −21% | −20% | −3% | −26% | −27% | −6% | −27% |
| 100% | −43% | −28% | −20% | 52% | −33% | −20% | −2% | −32% |

![By year](figures/m4ux_f06_by_year.png)

The portfolio with 20% beat the pure core in 24 of 38 years. Negative years: 9 in the pure core
and 9 with 20%.

## 5. Telltale

Ratio between the unit value of one portfolio and another's. Above 1, the first is ahead; the
slope shows who wins in that stretch.

![Telltale](figures/m4ux_f05_telltale.png)

- Against the pure core, the ratio ends at 3.64 and its worst setback was −14% (trough in Oct
  1990).
- Against QQQ, it ends at 4.23; the lowest point was 0.43 in Mar 2000, at the height of the
  technology bubble.

## 6. Rolling 10-year windows

29 windows, starting from January 1988 to 2016. Here the 1,000 contribution really matters.

![Windows](figures/m4ux_f07_windows.png)

| Sleeve | Median IRR | Worst IRR | Median drawdown | Worst drawdown | Median final | Worst final | Windows in which it beats 0% |
|---|---:|---:|---:|---:|---:|---:|---:|
| 0% | 12.7% | 5.7% | −35% | −47% | 262k | 177k |  |
| 10% | 15.3% | 8.6% | −33% | −39% | 305k | 208k | 100% |
| 20% | 17.6% | 11.1% | −32% | −36% | 347k | 239k | 100% |
| 30% | 20.7% | 13.4% | −31% | −38% | 416k | 272k | 100% |
| 40% | 23.2% | 15.9% | −31% | −40% | 481k | 316k | 100% |
| 50% | 25.9% | 18.2% | −32% | −44% | 562k | 359k | 100% |
| 60% | 28.7% | 20.2% | −32% | −47% | 661k | 404k | 100% |
| 70% | 31.5% | 21.6% | −32% | −50% | 779k | 439k | 100% |
| 80% | 33.9% | 22.2% | −33% | −54% | 894k | 454k | 100% |
| 90% | 36.3% | 23.3% | −34% | −58% | 1.0M | 484k | 100% |
| 100% | 38.4% | 24.5% | −36% | −60% | 1.2M | 521k | 100% |

Total contributed over 10 years: 129k.

## 7. Monte Carlo

3,000 paths per scenario. The daily returns of the core and of M4UX are resampled together, in
blocks of 20 days on average, which preserves the correlation between the two, including in
drawdowns. Each path redoes the monthly contribution and the band.

Scenarios: **historical**; **half the edge** (takes from M4UX half of what it earned over the
core, 9.8% a year); **no edge** (takes it all, 19.5% a year: M4UX earns the same as the core, with
its risk).

![Fan](figures/m4ux_f08_mc_fan.png)

**10 years, historical scenario** (contributed: 130k):

| Sleeve | Final 5% | Median final | Final 95% | Median drawdown | Drawdown 5% worst | Chance of drawdown > 40% | Chance of beating 0% |
|---|---:|---:|---:|---:|---:|---:|---:|
| 0% | 163k | 308k | 585k | −31% | −49% | 18% |  |
| 10% | 181k | 351k | 698k | −29% | −46% | 13% | 95% |
| 20% | 199k | 396k | 819k | −30% | −45% | 13% | 95% |
| 30% | 212k | 445k | 983k | −31% | −46% | 14% | 95% |
| 40% | 222k | 497k | 1.2M | −33% | −48% | 20% | 95% |
| 50% | 230k | 554k | 1.4M | −35% | −51% | 28% | 94% |
| 60% | 231k | 616k | 1.8M | −38% | −55% | 41% | 94% |
| 70% | 227k | 679k | 2.2M | −41% | −58% | 55% | 93% |
| 80% | 224k | 740k | 2.6M | −44% | −62% | 66% | 93% |
| 90% | 221k | 802k | 3.3M | −47% | −66% | 77% | 92% |
| 100% | 213k | 875k | 3.9M | −51% | −70% | 85% | 92% |

**20 years, historical scenario** (contributed: 250k):

| Sleeve | Final 5% | Median final | Final 95% | Median drawdown | Drawdown 5% worst | Chance of drawdown > 40% | Chance of beating 0% |
|---|---:|---:|---:|---:|---:|---:|---:|
| 0% | 603k | 1.5M | 4.3M | −36% | −52% | 33% |  |
| 10% | 771k | 2.0M | 6.1M | −34% | −49% | 25% | 100% |
| 20% | 927k | 2.7M | 8.6M | −34% | −49% | 23% | 99% |
| 30% | 1.1M | 3.4M | 12.3M | −35% | −50% | 28% | 100% |
| 40% | 1.2M | 4.5M | 17.7M | −37% | −53% | 38% | 99% |
| 50% | 1.4M | 5.7M | 25.7M | −40% | −56% | 51% | 99% |
| 60% | 1.5M | 7.2M | 37.9M | −43% | −59% | 67% | 99% |
| 70% | 1.6M | 8.9M | 57.1M | −47% | −63% | 79% | 99% |
| 80% | 1.7M | 11.0M | 83.0M | −50% | −67% | 89% | 98% |
| 90% | 1.7M | 13.3M | 118.6M | −53% | −71% | 96% | 98% |
| 100% | 1.7M | 15.8M | 161.5M | −57% | −75% | 98% | 98% |

![Scenarios](figures/m4ux_f09_mc_scenarios.png)

Chance of ending above the pure core, by scenario:

| Sleeve | Historical 10 y | 20 y | Half 10 y | 20 y | No edge 10 y | 20 y |
|---|---:|---:|---:|---:|---:|---:|
| 10% | 95% | 100% | 78% | 87% | 45% | 43% |
| 20% | 95% | 99% | 77% | 86% | 44% | 41% |
| 30% | 95% | 100% | 76% | 85% | 43% | 40% |
| 50% | 94% | 99% | 74% | 83% | 40% | 35% |
| 100% | 92% | 98% | 68% | 74% | 33% | 25% |

With 120-day blocks (crises stay whole), 20% sleeve over 10 years: median final of 392k (20-day
blocks: 396k), median drawdown of −29% (−30%) and 97% chance of beating the pure core (95%).

## 8. Contribution and transfer rules

![Actual sleeve](figures/m4ux_f10_actual_sleeve.png)

| Rule (target sleeve of 20%) | Final | IRR | Sharpe | Drawdown | Actual sleeve | Sales/year | Bootstrap × basis |
|---|---:|---:|---:|---:|---:|---:|---:|
| fixed contribution + no transfer | 888.1M | 28.1% | 0.862 | −49% | 12%-98% | 0.0 |  |
| balancing contribution + no transfer | 759.7M | 27.5% | 0.863 | −47% | 15%-98% | 0.0 |  |
| fixed contribution + annual transfer | 71.7M | 19.2% | 0.775 | −37% | 13%-45% | 1.0 | basis |
| balancing contribution (annual) | 72.4M | 19.2% | 0.777 | −37% | 14%-45% | 1.0 | 0% |
| 5 p.p. band (fixed contribution) | 63.3M | 18.7% | 0.765 | −34% | 15%-25% | 0.8 | 17% |
| 5 p.p. band + balancing contribution | 65.5M | 18.9% | 0.769 | −34% | 15%-25% | 0.8 | 21% |
| 10 p.p. band + balancing contribution | 67.1M | 18.9% | 0.771 | −36% | 12%-30% | 0.2 | 14% |
| 5 p.p. band + balancing + GDE×RSST selling at 5 p.p. | 65.9M | 18.9% | 0.768 | −35% | 15%-25% | 0.8 | 42% |

- **Without a transfer, the sleeve takes over**: M4UX earns double the core and the contribution
  does not hold it back.
- **Fixed contribution or balancing contribution give the same result.**
- **5 p.p. band and annual adjustment tie**; no bootstrap reaches 70%.
- **Selling GDE or RSST to fix the 55/45 only increases the tax.**

## 9. Risk

| Measure (daily returns, 1988-2026) | Value |
|---|---:|
| Correlation between the core and M4UX | 0.56 |
| Correlation on the core's down days | 0.36 |
| Correlation on the worst 5% of the core's days | 0.13 |
| M4UX's beta vs the core | 1.08 |
| Share of total risk coming from the 20% sleeve | 28% |
| Annual volatility with 20% | 21.6% |
| Annual volatility of the pure core | 20.3% |
| Annual volatility of M4UX | 39.0% |

The 20% sleeve accounts for 28% of the risk. The max drawdown falls anyway because the worst
drawdowns of the two sides do not coincide: the pure core has its trough in 2008-09, and M4UX in
2000-02.

## 10. Data and limits

- **GDE:** GDESIM series from testfol.io (since 1968). Real ETF since 2022.
- **RSST v2:** RSSTSIM from 2000 onward; before that, SPYSIM + KMLMSIM − CASHX, with a calibrated
  rate of −0.34% a year. Over the common stretch, the daily correlation with RSSTSIM is 0.84 and
  the tracking error 12.5% a year. Real ETF since 2023.
- **M4UX:** real ETFs since 2011; before that, reconstructed (leveraged by the study's model,
  ZROZ and KMLM from testfol.io).
- **Execution:** before 2011 there is no open price for the simulated series, so the order
  executes at the signal's close (optimistic).
- **KMLMSIM before Dec 2020 is a simulated index**; RSST v2 inherits that uncertainty before 2000.
- **Monte Carlo:** uses returns that are already net of each side's tax and charges no extra tax
  on the transfer between the sides. Resampling the past does not create crises that never
  happened.
- **Selection:** M4UX came out of about 300 configurations tested. Part of the historical edge is
  sample luck; the "half" and "no edge" scenarios exist for that.
- **Fixed dollar contribution:** not adjusted for inflation; after 15 to 20 years it weighs
  little.

## 11. Reading notes and recommendation

> **Note (2026-11-30):** the tables in this section (11.1 and 11.2) are from the previous M4UX
> (QLD + TQQQ). The current M4UX uses only TQQQ and changes each number by up to 0.3 p.p.; the
> CSVs and figures in `output/portfolio/m4ux/` are already on the new version.

**Result: a sleeve of 10% to 30% in M4UX improves the core portfolio's return, Sharpe and drawdown
in every starting period tested. Among the contribution and rebalancing rules that keep the sleeve
on target, none beats the others robustly.** What matters is having some transfer rule: without
one, the sleeve takes over the portfolio.

### 11.1 Is the sleeve worth having? Yes.

Rule used: contribution to the bucket furthest below target + transfer by 5 p.p. band
(`sleeve_by_period.csv`). Bootstrap: fraction of 2,000 paths in which the portfolio with a sleeve
passes the acceptance criterion against the pure core (70% cutoff).

| Start | Sleeve | IRR | Sharpe | Max drawdown | Worst year | Bootstrap |
|---|---:|---:|---:|---:|---:|---:|
| 1988 | 0% | 14.6% | 0.64 | −47% | −27% | |
| 1988 | 10% | 16.8% | 0.71 | −40% | −18% | 85% |
| 1988 | **20%** | 18.8% | 0.77 | −33% | −10% | 75% |
| 1988 | 30% | 21.0% | 0.81 | −36% | −12% | 63% |
| 2000 | 0% | 14.9% | 0.61 | −47% | −27% | |
| 2000 | 20% | 19.0% | 0.74 | −36% | −11% | 81% |
| 2011 | 0% | 16.5% | 0.77 | −34% | −10% | |
| 2011 | 20% | 20.6% | 0.92 | −32% | −11% | 81% |
| 2019 | 0% | 19.8% | 0.93 | −34% | −10% | |
| 2019 | 20% | 23.6% | 1.05 | −32% | −7% | 79% |

10-year windows (29 starts, 1988 to 2016), 20% sleeve with band: median IRR of 17.8% against 12.7%
for the pure core; worst window 10.9% against 5.7%; worst drawdown −36% against −47%
(`windows_10y.csv`).

### 11.2 Which contribution and transfer rule?

20% sleeve, 1988-2026 (`rules.csv`, `pairs.csv`). Δ and bootstrap against the basis "fixed
contribution + annual transfer".

| Rule | Final equity | IRR | Sharpe | Drawdown | Actual sleeve (min-max) | Sales per year | Bootstrap |
|---|---:|---:|---:|---:|---:|---:|---:|
| Fixed contribution, **no transfer** | 828M | 27.9% | 0.87 | −48% | 12%-98% | 0 | |
| Balancing contribution, no transfer | 741M | 27.5% | 0.87 | −47% | 15%-98% | 0 | |
| Fixed contribution + annual transfer (basis) | 70.0M | 19.1% | 0.770 | −37% | 13%-44% | 1.0 | |
| Balancing contribution + annual | 70.7M | 19.1% | 0.772 | −37% | 14%-44% | 1.0 | 0% |
| Fixed contribution + 5 p.p. band | 64.1M | 18.8% | 0.765 | −35% | 15%-25% | 0.8 | 16% |
| **Balancing contribution + 5 p.p. band** | 64.9M | 18.8% | 0.767 | −33% | 15%-25% | 0.7 | 22% |
| Balancing contribution + 10 p.p. band | 67.9M | 19.0% | 0.770 | −35% | 11%-30% | 0.2 | 28% |
| Balancing + band + GDE×RSST selling | 64.0M | 18.8% | 0.763 | −35% | 15%-25% | 0.7 | 42% |

Reading:

1. **Without a transfer it is not a 20% sleeve.** M4UX earns double the core and the 1,000
   contribution does not hold it back: the average sleeve becomes 61% and reaches 98%. The higher
   return is just "it became almost all M4UX", with its drawdown. In the 10-year windows the
   sleeve already reaches 56%-66%.
2. **Fixed contribution × balancing contribution: a tie** (a difference of 0.000 in IRR). The
   balancing one makes slightly fewer sales.
3. **Band × annual: a statistical tie.** The annual one earns 0.3 p.p. more; the band cuts 2 to 5
   p.p. of drawdown on the 20% and 30% sleeves and worsens it by 3 p.p. on the 10% one. No
   bootstrap goes above 51%.
4. **Selling to fix GDE × RSST does not help** and pays 40% more tax. The contribution handles it.

### 11.3 Recommendation

> **Final decision:** the portfolio uses a **30%** sleeve (band 25%-35%), not the 20% below: it earns about 2
> p.p. more a year for the same max drawdown (−35% against −34%, section 3). See
> [`06-final-portfolio.md`](06-final-portfolio.md).

Target sleeve of **20%** (the one with the smallest drawdown; 30% earns more and passes less in
the bootstrap).

```
every month, on contribution day:
  target = 20% M4UX, 44% GDE, 36% RSST          # 80% × 55/45
  compute how much each bucket lacks to reach the target, already counting the contribution
  split the contribution in proportion to what is lacking (a bucket above target gets nothing)
  inside M4UX, new money goes in in proportion to the day's positions

every day (along with the M4UX signal):
  if the M4UX sleeve left 15%-25% of the total:
      sell the excess (or buy the shortfall) and go back to 20%
      the other side receives in the proportion it is in

never sell GDE or RSST just to fix the 55/45
```

If looking once a year is preferred over every day, "balancing contribution + back to 20% in
January" gives the same result within the noise.

### 11.4 RSST v2 and extra limits

- **RSST v2** (`data/testfolio/RSST_v2.csv`): beyond the construction in section 10, the monthly
  correlation with RSSTSIM is 0.75: RSSTSIM's trend leg is not KMLM. Return by decade (RSST v2 ×
  RSSTSIM): 5.4% × 4.6% (2000-09), 13.3% × 14.1% (2010-19), 18.7% × 18.9% (2020-26). That is why
  the table in section 3 repeats the test starting in 2000, without the reconstructed stretch; the
  conclusion does not change.
- The bootstrap resamples the unit-value returns of each rule; it does not redo the transfer
  decisions.
- The 10-year windows cover the case in which the fixed dollar contribution weighs more.

### 11.5 Verification

- 100% sleeve in the new simulator: annual return 31.88%, equal to `tbt.sim`'s, daily correlation
  1.00000.
- 0% sleeve with monthly rebalancing, no cost: 13.83% a year, equal to the direct monthly 55/45
  calculation.

## Files

`sweep_sleeve.csv`, `sweep_windows_10y.csv`, `windows_10y.csv`, `monte_carlo.csv`,
`return_by_year.csv`, `rules.csv`, `pairs.csv`, `sleeve_by_period.csv` and the figures
`m4ux_f01` to `m4ux_f11`, all in `output/portfolio/m4ux/`.
