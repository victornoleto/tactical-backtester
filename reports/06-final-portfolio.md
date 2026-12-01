# Final portfolio: 55 GDE / 45 RSST core with a 30% M4UX sleeve

*Produced by `scripts/portfolio/final_portfolio.py` (`data`, `figs`, `report`; `data` takes about 4 minutes); CSVs in `output/portfolio/final/`. It follows the [full study](01-full-study.md), where I re-ran ~2,000 public Composer strategies with realistic execution, the [Blend 4 optimization](02-blend4-optimization.md) that produced M4UX, and the [core portfolio with an M4UX sleeve](03-core-portfolio-m4ux.md), which models taxes. Those were about which rules survive and how the sleeve behaves after tax. This report is about the single portfolio I ended up running.*

## Summary

- **What I run:** 70% in a return-stacked core (**55% GDE / 45% RSST**) and 30% in **M4UX**, a tactical TQQQ sleeve.
- **M4UX** is the four-rule blend from the [Blend 4 optimization](02-blend4-optimization.md), one leverage step up, netted into **a single TQQQ position**. Whatever is not in TQQQ sits in ZROZ when ZROZ is above its 200-day average, otherwise in BIL. On the rare net-short days it holds PSQ.
- **Split into its four rules,** the best one alone did 40.4% a year but with a -76% drawdown; together, netted into M4UX: 37.5% and -60%. Section below, with charts for the last 10/20/30 years.
- Simulated with $10k at the start + $1k a month, 1988–2026, no taxes, 5 bps per trade, signal at the close and fill at the next open.
- **Core alone:** 15.3% IRR, Sharpe 0.65, max drawdown -47%. **70/30 core/M4UX:** 23.3% IRR, Sharpe 0.88, max drawdown **-36%**.
- Return rises almost linearly with the M4UX share. **Drawdown is U-shaped:** lowest around 20–30%, -60% at 100%.
- **If M4UX's historical edge disappears completely, a 30% sleeve beats the core alone in only 43% of 10-year Monte Carlo paths.** With half the edge: 82%. With all of it: 98%.
- Optional bonds: moving 20% of the portfolio into IEF cut max drawdown from -36% to -27% for about 3.4 points of IRR.
- **Almost all of this is simulated history.** GDE and RSST have only a few years of live data. Caveats at the bottom.

Not financial advice.

## The portfolio on one screen

| Bucket | Target | What it holds |
|:--|--:|--:|
| Core | 70% | GDE 38.5% + RSST 31.5% of the portfolio |
| M4UX | 30% | on average 15% TQQQ, 9% ZROZ, 6% BIL, 0.2% PSQ of the portfolio |

The rules, all of them:

```
every day after the close:
  compute M4UX's target weights (next section), trade at the next open if a weight moved > 5 pp
  if the M4UX share drifted more than 5 pp from 30%, transfer between M4UX and the core to get back to 30%
on contribution day (first trading day of the month):
  send the new money to whichever of GDE / RSST / M4UX is furthest below target
never:
  sell GDE to buy RSST or the other way around; contributions keep them near 55/45
```

The core is the part I never touch. M4UX is the part that trades, about 60 times a year. The 5 pp band is what keeps it at 30%; without it the sleeve takes over the account (more on that below).

## The core: GDE + RSST

**Return stacking** means a fund gives you more than $1 of exposure per $1 invested, by holding the second asset through futures. You do not choose between stocks and a diversifier; you hold both on the same dollar. The cost is the financing rate embedded in the futures (roughly T-bills) plus the fund's fee.

- **GDE** (WisdomTree Efficient Gold Plus Equity Strategy Fund): 90% S&P 500 + 90% gold futures.
- **RSST** (Return Stacked U.S. Stocks & Managed Futures ETF): $1 of US large-cap equity + $1 of managed futures (trend following) per $1 invested, per the issuer.

![Figure 1](figures/final_01_return_stacking.png)

**Why 55/45?** It keeps the two diversifiers about the same size: 0.55 × 90% ≈ 50% gold and 0.45 × 100% = 45% managed futures, on top of roughly 95% stocks. So each $100 holds about $190 of exposure: stocks, plus two things that historically did not care much about stocks, and that do not move together either.

On its own, simulated back to 1988, the core did 15.3% a year (IRR) with a -47% max drawdown (2008–09). Holding QQQ with the same contributions: 14.3% and -83%; SPY: 10.7% and -55%.

## From M4 to M4UX

**M4.** The [full study](01-full-study.md) ended with a blend of four simple, public Composer rules, 25% each, trading only QQQ/QLD/SPY, short Treasuries and sometimes PSQ (Blend 4; I call it M4 here). First condition that is true wins:

```
UP = SMA21(SPY) > SMA210(SPY)

R1 Simple S&P 500      UP -> QQQ | RSI10(QQQ) < 30 -> QQQ | SPY > SMA31(SPY) -> QQQ | else cash
R2 Pop Bot             RSI20(BND) <= RSI20(SPY) -> cash | RSI60(SPY) > 50 -> QLD
                       | RSI200(IEF) < RSI200(TLT) -> QLD | else cash
R3 Beat The Market V2  UP and (RSI10(QQQ) > 80 or RSI60(QQQ) > 60 or 7d vol(QQQ) > 3%) -> cash
                       | UP -> QQQ | RSI10(QQQ) < 30 and RSI2(QQQ) < 30 -> QQQ
                       | RSI10(QQQ) < 30 -> cash | SPY > SMA31(SPY) -> QQQ | else cash
R4 QLD FTLT            SPY > SMA200 and RSI10(QQQ) > 81 -> PSQ | SPY > SMA200 -> QQQ
                       | RSI10(QQQ) < 30 -> QLD | RSI10(SPY) < 30 -> SPY
                       | QQQ < SMA20(QQQ) -> higher RSI10 of (PSQ, cash) | else QQQ
```

Mostly unlevered (QLD shows up in only two branches), it did 21.3% a year with a -37% max drawdown since 1988 and 21.6% / -21% on the real ETFs since 2011.

**M4X.** Same signals, one leverage step up: QLD where a rule says QQQ, TQQQ where it says QLD, SSO where it says SPY. That is six ETFs across four rules. Return goes to 34.1% and the drawdown to -62%; Sharpe barely moves (0.88 vs 0.89). That is the point of the last finding of the [Blend 4 optimization](02-blend4-optimization.md): the extra return is leverage.

**M4UX.** Four rules holding six ETFs is really one number: how much Nasdaq exposure the blend wants today. So I add it up and hold it with one fund:

```
every day after the close:
  run R1..R4, 25% each
  B = 2 x (weight in QQQ + SPY) + 3 x (weight in QLD) - (weight in PSQ)
  if B >= 0:   TQQQ = B / 3
  else:        PSQ = -B        # net short, 2.5% of days
  rest -> ZROZ if ZROZ > SMA200(ZROZ) else BIL
  trade at the next open, only if some weight moved more than 5 pp
```

![Figure 2](figures/final_02_m4ux_flow.png)

Netting by itself changes nothing (33.7% vs 34.1% for M4X). Holding the exposure in TQQQ alone uses less capital for the same exposure than the QLD/TQQQ mix, and leaves more for the defensive leg. The one change that moves the numbers is that leg: ZROZ when long Treasuries are above their 200-day average, BIL otherwise (37.1% vs 33.7%). Result: 37.4% a year, Sharpe 0.94, max drawdown -60% since 1988; 39.5%, 1.18 and -36% on the real ETFs since 2011.

**Simpler versions.** The number after the dash is how many tickers it holds.

- **M4UX-3** drops PSQ (TQQQ, ZROZ, BIL) and sits in the defensive leg on net-short days. It costs 0.3 points a year since 1988 and 0.7 since 2011, with the same max drawdown. PSQ is active on only 2.5% of days, in short bursts, but those are the bear markets: the 2022 bear went -5% instead of +3%. A perfectly reasonable choice if you want one ticker fewer.
- **M4UX-2** also drops ZROZ (TQQQ and BIL). It costs 3.7 points a year since 1988 and 2.6 since 2011, Sharpe 0.87 vs 0.94. No surprises in any period: it is M4UX without the long-bond premium.
- **TQQQ + ZROZ always**, with no 200-day filter, is the version that fails. Its long-run numbers look best (38.9% since 1988), but in the 2022 bear it lost 35%: long bonds fell with stocks while rates went up. That is exactly what the filter is for.

I run the four-ticker version: the 200-day filter on ZROZ is where nearly all the improvement comes from, and PSQ is cheap insurance for the two bear markets where trend rules hurt most.

| Version (no taxes) | Tickers | CAGR 1988–2026 | Sharpe | Max DD | CAGR 2011–2026 (real ETFs) | Sharpe | Max DD | 2022 bear | Trades/yr |
|:--|--:|--:|--:|--:|--:|--:|--:|--:|--:|
| M4 | QQQ, QLD, SPY, PSQ, SHY, BIL | 21.3% | 0.89 | -37% | 21.6% | 1.15 | -21% | +16% | 53 |
| M4X | QLD, TQQQ, SSO, PSQ, SHY, BIL | 34.1% | 0.88 | -62% | 37.2% | 1.12 | -37% | +7% | 53 |
| M4UX | TQQQ, PSQ, ZROZ, BIL | 37.4% | 0.94 | -60% | 39.5% | 1.18 | -36% | +3% | 60 |
| M4UX-3 | TQQQ, ZROZ, BIL | 37.2% | 0.93 | -61% | 38.8% | 1.17 | -35% | -5% | 59 |
| M4UX-2 | TQQQ, BIL | 33.7% | 0.87 | -63% | 36.9% | 1.12 | -36% | +1% | 52 |

(2022 bear = Nov 19, 2021 to Dec 28, 2022. Before 2011 the leveraged and inverse funds are simulated; see caveats.)

![Figure 3](figures/final_03_m4ux_steps.png)

**What did not help** (several hundred configurations, each checked in- and out-of-sample, with a paired block bootstrap and on pre-2011 data): reweighting the four rules (inverse vol, risk parity), volatility targeting, drawdown cut-offs, wider trade bands, gold or a momentum rotation as the defensive leg, a stronger hedge with SQQQ (nearly all of its gain was 2022), and swapping the Nasdaq funds for TECL, SOXL, ROM or USD.

## What M4UX holds over time

![Figure 4](figures/final_04_m4ux_composition.png)

| Decade | TQQQ | ZROZ | BIL | PSQ | Days with ZROZ as the defense | Days fully out of TQQQ |
|:--|--:|--:|--:|--:|--:|--:|
| 1988–89 | 53% | 37% | 8% | 1.3% | 84% | 6% |
| 1990–99 | 55% | 27% | 17% | 0.3% | 66% | 3% |
| 2000–09 | 46% | 37% | 16% | 1.1% | 69% | 15% |
| 2010–19 | 51% | 28% | 20% | 0.3% | 62% | 4% |
| 2020–26 | 48% | 16% | 36% | 0.9% | 33% | 5% |
| 1988–2026 | 50% | 29% | 20% | 0.6% | 61% | 7% |

On average half of M4UX is TQQQ, which is about 1.5x Nasdaq exposure for the sleeve. The rest is the defensive leg, in ZROZ on 61% of days. The sleeve is rarely all-in or all-out: the four rules disagree often, and that is where the smoothing comes from.

## Inside M4UX: the four rules as four sleeves

M4UX is four rules at 25% each, so each rule can also be run on its own, built the same way: where a rule says QQQ or SPY, hold 2/3 TQQQ and 1/3 in the defensive leg; QLD becomes all TQQQ; PSQ stays PSQ; cash goes to the defensive leg (ZROZ above its 200-day average, else BIL). Holding the four sleeves at 25% each is M4UX without netting the PSQ hedge against the long positions.

![Figure 5](figures/final_05_sleeves.png)

| No taxes, 5 bps | CAGR full | Sharpe full | Max DD full | CAGR last 30 years | CAGR last 20 years | CAGR last 10 years | Max DD last 10y |
|:--|--:|--:|--:|--:|--:|--:|--:|
| R1 Simple S&P 500 | 35.5% | 0.82 | -70% | 37.0% | 36.1% | 31.1% | -54% |
| R2 Pop Bot | 23.6% | 0.64 | -86% | 27.3% | 35.9% | 32.6% | -30% |
| R3 Beat The Market V2 | 35.8% | 0.88 | -60% | 35.7% | 39.8% | 38.9% | -45% |
| R4 QLD FTLT | 40.4% | 0.86 | -76% | 45.9% | 48.1% | 50.6% | -55% |
| M4UX (all four, netted) | 37.5% | 0.94 | -60% | 40.7% | 42.7% | 41.5% | -36% |

R4 has the highest CAGR of the four in every window. The rules are far from interchangeable: R2 (Pop Bot) has a daily correlation of only 0.45–0.52 with the others, while R1, R3 and R4 sit at 0.80–0.87. That is why M4UX (37.5%) ends up above the average of the four sleeves' CAGRs (33.8%), with a max drawdown of -60% against -60% to -86% for the rules alone.

So why not just run R4? Because it also has deeper drawdowns than M4UX (-76% over the full period, -55% in the last 10 years), and picking the best of four backtests is exactly the mistake the [full study](01-full-study.md) measured. I keep 25% each.

**And why not drop R2, the weakest rule alone?** I tested it: the same M4UX built from three rules at 33% each, same netting, same defensive leg.

| No taxes, 5 bps | M4UX (all four) | Without R2 (R1/R3/R4) | Without R4 (R1/R2/R3) |
|:--|--:|--:|--:|
| CAGR 1988–2026 | 37.4% | 39.0% | 34.9% |
| Sharpe 1988–2026 | 0.94 | 0.91 | 0.91 |
| Max DD, last 10 years | -36% | -42% | -31% |
| 2000–02 | -19% | 3% | -41% |
| 2022 bear | +3% | -18% | -11% |
| CAGR 2011–2026 (real ETFs) | 39.5% | 38.2% | 37.8% |
| Sharpe 2011–2026 | 1.18 | 1.06 | 1.18 |

Without R2 the long-run CAGR goes up (39.0% vs 37.4%), and almost all of that is 2000–02 (3% vs -19%), a simulated period with fills at the close. Everything else gets worse: Sharpe 0.91 vs 0.94, the last 10 years' drawdown -42% vs -36%, the 2022 bear -18% vs +3%, and on the real ETFs since 2011 a Sharpe of 1.06 vs 1.18. In a paired block bootstrap the three-rule version beat M4UX on Sharpe in only 2% of resamples. R2 is the worst rule alone and the most useful one inside the blend: it is the one that disagrees with the others, and that is what held up in 2022. (Dropping R4 instead loses on return almost everywhere.)

Cross-check: I rebuilt the four sleeves as tactical strategies on testfol.io (ZROZ always as the cash leg, trades at the close). Before 2011, where both simulations trade at the close, R1, R3 and R4 come out close to mine; R2, which runs on bond RSIs, does a few points a year better on testfol, so treat its long-run number with some care.

## How much M4UX? Every split from 0% to 100%

Same rules as above with the M4UX target B set from 0% to 100%; the core takes the rest, 55/45.

![Figure 6](figures/final_06_sweep_m4ux.png)

| M4UX share | Final value | IRR | Sharpe | Max DD | Worst year | Transfers/yr | IRR since 2000 | Max DD since 2000 |
|:--|--:|--:|--:|--:|--:|--:|--:|--:|
| 0% | $23.9M | 15.3% | 0.65 | -47% | -27% | 0.0 | 16.0% | -47% |
| 10% | $52.4M | 18.1% | 0.75 | -40% | -17% | 0.4 | 18.6% | -39% |
| 20% | $110.4M | 20.7% | 0.82 | -35% | -10% | 0.9 | 20.8% | -36% |
| 30% | $233.7M | 23.3% | 0.88 | -36% | -9% | 1.4 | 23.0% | -37% |
| 40% | $462.7M | 25.8% | 0.91 | -39% | -9% | 1.7 | 25.3% | -40% |
| 50% | $896.7M | 28.1% | 0.93 | -44% | -10% | 1.7 | 27.7% | -43% |
| 60% | $1.80B | 30.7% | 0.94 | -46% | -13% | 1.7 | 29.9% | -46% |
| 70% | $3.41B | 33.0% | 0.94 | -49% | -16% | 1.3 | 32.2% | -49% |
| 80% | $6.02B | 35.1% | 0.94 | -54% | -19% | 0.7 | 34.4% | -53% |
| 90% | $11.56B | 37.6% | 0.94 | -57% | -22% | 0.3 | 36.5% | -57% |
| 100% | $18.00B | 39.3% | 0.94 | -60% | -25% | 0.0 | 38.3% | -60% |

Total contributed: $476k. "Since 2000" restarts the whole simulation in January 2000, where the RSST series needs no reconstruction.

![Figure 7](figures/final_07_risk_return.png)

- **Return is close to linear:** about 2.4 points of IRR per 10 points of M4UX.
- **Drawdown is U-shaped.** The core's worst was 2008–09 and M4UX's was 2000–02, so a moderate mix had a shallower worst case (-35% at 20%) than either side alone.
- **Sharpe flattens out around 50%** (0.93 vs 0.94 at 100%). Past that you buy return with drawdown, one for one.
- **I picked 30%** because it keeps the max drawdown at or below the core's, the level I had already accepted.

![Figure 8](figures/final_08_equity.png)

**The transfer rule matters more than how you route contributions.** I tested fixed-split contributions vs "send it to the laggard", and transfers never / annually / on a ±5 pp band. Contribution routing made no measurable difference and annual vs band was a statistical tie. **Never transferring is a different portfolio:** M4UX compounds much faster than the core, so a "30%" sleeve drifted to 100% of the account (average 74%). The return looks great because it quietly became mostly M4UX, with M4UX's drawdown.

![Figure 9](figures/final_09_share_drift.png)

## Stress tests

**Drawdowns**, time-weighted so contributions do not hide them.

![Figure 10](figures/final_10_drawdowns.png)

| M4UX share | 1990 | 1998 | 2000-02 | 2007-09 | 2018 | 2020 | 2022 | 2025 |
|:--|--:|--:|--:|--:|--:|--:|--:|--:|
| 0% | -11% | -14% | -33% | -40% | -18% | -34% | -11% | -22% |
| 30% | -21% | -18% | -23% | -14% | -23% | -30% | -5% | -25% |
| 50% | -28% | -21% | -21% | 5% | -26% | -27% | -2% | -27% |
| 100% | -43% | -28% | -19% | 68% | -33% | -20% | 5% | -32% |

(Peak-to-trough windows of the S&P 500. 2022 is Nov 2021 to Dec 2022.)

**Telltale charts.** Value of 70/30 divided by the value of a benchmark. Above 1 means ahead; the slope tells you who is winning at that moment.

![Figure 11](figures/final_11_telltale.png)

The honest part of that chart is the late 1990s: against QQQ the ratio fell for years and only recovered in the crash. Anyone running this would have spent the dot-com bubble feeling stupid. The same happens against TQQQ in every strong bull run.

**Rolling 10-year windows** (29 start years, 1988–2016). Here $1k a month actually matters relative to the balance.

![Figure 12](figures/final_12_rolling_10y.png)

| M4UX share | Median IRR | Worst IRR | Median max DD | Worst max DD | Median final | Worst final | Windows beating 0% |
|:--|--:|--:|--:|--:|--:|--:|--:|
| 0% | 14.2% | 6.6% | -35% | -47% | $286k | $185k |  |
| 10% | 17.4% | 9.8% | -33% | -39% | $343k | $223k | 100% |
| 20% | 20.0% | 12.8% | -32% | -36% | $401k | $263k | 100% |
| 30% | 23.5% | 15.3% | -32% | -38% | $490k | $305k | 100% |
| 50% | 29.8% | 20.8% | -32% | -43% | $707k | $419k | 100% |
| 70% | 36.2% | 24.9% | -31% | -51% | $1.0M | $532k | 100% |
| 100% | 44.5% | 28.9% | -36% | -60% | $1.6M | $669k | 100% |

($130k contributed per window.)

**Monte Carlo.** 3,000 paths per scenario. Daily returns of the core and of M4UX are resampled *together* in blocks averaging 20 days, so their correlation in crashes is preserved. Each path replays the monthly contribution and the band. Three scenarios:

- **Historical edge:** returns as they were.
- **Half the edge:** take away half of what M4UX earned above the core (11.6% a year).
- **No edge:** take away all of it (23.2% a year). M4UX then earns the same as the core, with its own volatility.

![Figure 13](figures/final_13_monte_carlo.png)

| 30% M4UX, 10 years | Final 5th pct | Median | 95th pct | Median max DD | Chance of DD worse than 40% | Chance of beating core alone |
|:--|--:|--:|--:|--:|--:|--:|
| historical edge | $230k | $486k | $1.1M | -30% | 12% | 98% |
| half the edge | $183k | $379k | $813k | -32% | 18% | 82% |
| no edge | $149k | $299k | $624k | -34% | 25% | 43% |
| core alone | $167k | $309k | $582k | -30% | 17% |  |

This is the table I would look at before relying on any of this. The sleeve is a bet that the rules keep *some* edge. With none, it is a slightly losing bet with more drawdown. And resampling the past cannot invent a crisis that never happened.

**Risk.** Daily correlation between the core and M4UX: 0.57 (0.36 on days the core falls). Annual volatility: core 20%, M4UX 39%, 70/30 23%. Both are long US stocks; the diversification comes from *when* M4UX is out of the market, not from being a different asset.

## Bonds, if you want them

Optional. If -36% (or the -45% that the worst 5% of Monte Carlo paths saw) is more than you can sit through, add a third bucket of US Treasuries. I tested four bond funds at 10/20/30/40% of the portfolio, with M4UX fixed at 30%:

![Figure 14](figures/final_14_bond_choice.png)

| Bond fund | 20% bonds: IRR | Max DD | Worst year | 2022 | 40% bonds: IRR | Max DD | Worst year | 2022 |
|:--|--:|--:|--:|--:|--:|--:|--:|--:|
| IEF | 21.5% | -28% | -7% | -6% | 19.3% | -25% | -7% | -7% |
| TLT | 21.7% | -28% | -9% | -10% | 19.6% | -25% | -14% | -14% |
| ZROZ | 22.2% | -30% | -12% | -13% | 20.7% | -27% | -18% | -19% |
| BND | 21.4% | -28% | -7% | -6% | 19.2% | -24% | -7% | -7% |

No bonds, for comparison: 23.3% IRR, -36% max drawdown, -9% worst year, -5% in 2022.

ZROZ is the most capital-efficient at small sizes but makes 2022 and the worst year much worse at 40%. TLT sits in between; BND behaves like IEF. **I would use IEF:** about as much drawdown removed as the long bonds at 30–40%, without turning 2022 into a second problem.

![Figure 15](figures/final_15_sweep_bonds.png)

| IEF share | Core / M4UX / bonds | IRR | Sharpe | Max DD | Worst year | 2000-02 | 2007-09 | 2022 |
|:--|--:|--:|--:|--:|--:|--:|--:|--:|
| 0% | 70 / 30 / 0 | 23.3% | 0.88 | -36% | -9% | -23% | -14% | -5% |
| 10% | 63 / 27 / 10 | 21.6% | 0.88 | -34% | -9% | -20% | -11% | -7% |
| 20% | 56 / 24 / 20 | 19.9% | 0.90 | -27% | -7% | -11% | -8% | -8% |
| 30% | 49 / 21 / 30 | 18.2% | 0.92 | -22% | -8% | -6% | -5% | -9% |
| 40% | 42 / 18 / 40 | 16.4% | 0.93 | -20% | -9% | -2% | -1% | -9% |
| 50% | 35 / 15 / 50 | 14.5% | 0.94 | -16% | -10% | 7% | 2% | -10% |

In the 10-year Monte Carlo, 50/30/20 (core/M4UX/IEF) has a median max drawdown of -26% against -30% for 70/30/0, and a 3% chance of a drawdown worse than 40% against 12%. Median final value: $432k vs $486k. It still beats the core alone in 92% of paths with the historical edge and 26% with no edge. With a bond bucket I also rebalance core vs bonds when either drifts 5 pp from target.

## Caveats

- **Simulated funds.** GDE is live since March 2022 and RSST since September 2023. Before that I use testfol.io's GDESIM and RSSTSIM. RSSTSIM only goes back to 2000, so for 1988–1999 I rebuilt it as SPYSIM + KMLMSIM − cash; over 2000–2026 that reconstruction has a 0.84 daily correlation with RSSTSIM and a 12.5% tracking error. That is mediocre, which is why the sweep also shows results starting in 2000. Managed-futures index history before late 2020 is itself a backtest.
- **Simulated leverage before 2011.** QLD/TQQQ/PSQ before inception are modeled as L × index − (L − 1) × T-bill − a drag calibrated on the live period, and the orders fill at the signal's own close (no opening price). From 2011 on it is the real next open.
- **Selection bias, again.** M4 came out of ~2,000 backtests, and M4UX out of several hundred more configurations on top of it. Some of the edge is luck. That is what the "half" and "no edge" scenarios are for.
- **TQQQ's whole real life is a bull market.** Everything before 2010 is a model. The [full study](01-full-study.md) showed plain 3x does not survive 2000–2002; in simulation M4UX alone lost 19% in that window because its trend filters were mostly out.
- **Taxes are not in these numbers.** M4UX realizes gains dozens of times a year. In a taxable account that costs real return; in a tax-advantaged one, ignore this.
- **Costs:** 5 bps per trade, nothing for slippage on size.
- **A fixed $1k contribution is not inflation-adjusted** and stops mattering after 15–20 years; the 10-year windows cover the period where it does.

Data: Alpaca (ETF prices), testfol.io (long simulated series), FRED (yields). Simulator: the `tbt` package of this repository.

