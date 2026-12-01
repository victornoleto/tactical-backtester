# Summary: what the study concluded and what to do

*Short version of `01-full-study.md` (2026-11-29). All numbers come from there; the sections in
parentheses point to the details.*

> **Final decision (later than this summary):** 70% core (55 GDE / 45 RSST) + **30% M4UX**, kept at 30% with a
> 5 p.p. band. M4UX replaced the leveraged Blend 4 and the 25% sleeve recommended below. See
> [`06-final-portfolio.md`](06-final-portfolio.md); the path there is in section 12.

---

## 1. The answer on one page

**What to do**

- **Long-term core portfolio:** 55 GDE / 45 RSST.
- **Tactical sleeve:** target of **25%** of the total portfolio, kept between 20% and 30%.
- **Sleeve strategy:** **leveraged Blend 4** (four simple trend-following and buy-the-dip rules,
  traded in QLD, TQQQ and SSO).
- **Execution:** manual. Signal at the close, order at the next day's open.
- **Rebalancing:** each monthly contribution goes to whichever side is below target. Sell only
  when the sleeve leaves the 20-30% range, bringing it back to 25%.
- **Before putting money in:** 3 to 6 months of paper trading.

**What to expect**

- Historically (2011-2026), the portfolio goes from 14.7% to **19.3% a year after tax**, with the
  same maximum drawdown (−35%).
- If the backtest edge does not exist, the return equals that of the core alone and the risk
  rises only slightly (chance of a drawdown worse than −40% in 10 years: from 20% to 24%).
- Do not expect the 40-60% a year of the 3x strategy backtests.

**The five findings behind this**

1. **A good Composer backtest predicts nothing.** The better the backtest, the worse the result
   afterwards.
2. **Execution timing changes the result** of fast strategies and barely changes that of slow
   ones.
3. **No strategy passed the rigorous statistical test.** What holds up, modestly, is simple rules
   blended together, which reduce drawdown.
4. **The extra return of the leveraged versions is leverage.** The rules are there to fall less.
5. **In the history since 1987, the leveraged Blend 4 ended with more money than QQQ in every
   window of 10 years or more**, with a smaller drawdown than QQQ. Going forward, that depends on
   how much of the edge survives.

## 2. What was done

1. Downloaded the public Composer catalog (**2,702 strategies**) and wrote an interpreter for
   their decision trees. In 34 of 38 checked, the daily allocation matches the official backtest
   on 96-100% of days.
2. Built a simulator of its own: signal at the close, order at the next open, 5 bps cost, 15%
   Brazilian capital-gains tax on the gain realized in the year.
3. Ran **2,036 strategies** and split each one's history into "before" and "after" the author's
   last edit. The "after" is the closest thing to an out-of-sample test.
4. Picked a shortlist, built blends and put everything through a robustness battery: parameter
   perturbation, permutation, Monte Carlo, synthetic markets, simulated 2008.
5. Tested three execution modes with 15-minute bars.
6. Re-asked the question at the level of the whole portfolio, with the investor's core portfolio
   and a single annual tax.
7. Measured the telltale (strategy ÷ benchmark) since 1987 and compared rebalancing rules.

## 3. Finding 1: the better the backtest, the worse the aftermath

Across the 1,571 strategies with real volatility and at least 1 year after the edit (section 8):

| | Before the last edit | After |
|---|---:|---:|
| Beat QQQ on Sharpe | 79% | **31%** |
| Beat QQQ on after-tax return | 77% | **36%** |

- The correlation between the Sharpe before and after is **negative (−0.22)**. The best decile of
  the past became the worst of the future.
- The Reality Check and SPA tests find **no** strategy that beats QQQ out of sample beyond what
  chance explains.
- The mechanism is selection bias: thousands of people tuning trees on the same history, and the
  best ones become "public".

![Full universe](figures/fig11_full_universe.png)

**Practical consequence:** picking by backtest does not work. What remains is picking by design:
simple rules, few conditions, diversified signals.

## 4. Finding 2: execution and tax

Composer shows execution at the close using the close's own signal, which is impossible.
After-tax CAGR in three modes (2016-2026, sections 4.3 and 9.3):

| | Ideal close (Composer) | 15:45 signal + MOC order | Next open |
|---|---:|---:|---:|
| First strategy tested (fast, 3x) | 46% | 37% | 28% |
| Blend 4 | 25.6% | 23.1% | 21.1% |

- "Buy the dip" rules with 3x lose a third of the return at the next open. Slow trend rules
  barely notice.
- A MOC order sent at 15:45 recovers about half of the gap, but it requires automation, a margin
  account and whole shares.
- For the leveraged Blend 4, MOC yields about 3.6 p.p. a year more on the sleeve (0.7 p.p. on the
  portfolio). Worth automating later; not a condition for starting.
- **Tax:** the 15% tax on annual profit costs 2 to 5 p.p. of CAGR in active strategies, against
  about 1 p.p. in buy and hold. Every comparison in the study is made with tax on both sides.
- **23-hour trading day (from 2026-12-06):** does not change the signals or the conclusion. It may
  open a fourth execution mode, still without data (section 4.3).

## 5. The chosen strategy: how it works

**Blend 4** is not a single rule. It is **four public Composer rules running in parallel, each
with 25% of the money**. Each rule looks at indicators at the day's close and answers a single
question: "which asset do I want to be in tomorrow?".

**The indicators** (all computed on the adjusted close, using only data up to that day):

- **MA(n):** simple moving average of the last *n* closes. Price above the average = uptrend.
- **RSI(n):** *n*-day relative strength index, from 0 to 100 (Wilder smoothing). Below 30 = fell a
  lot and fast ("oversold"). Above 80 = rose a lot and fast ("stretched").
- **Vol(n):** standard deviation of the daily returns of the last *n* days, in %.

**The assets:** QQQ (Nasdaq-100), QLD (2x Nasdaq), SPY (S&P 500), PSQ (inverse Nasdaq, −1x),
SHY (1-3 year bonds), BIL (cash, T-bills). TLT, IEF and BND (bonds) only enter as signals.

### Rule 1: Simple S&P 500

The S&P trend decides; Nasdaq is the vehicle. Sits in QQQ 94% of the time and switches 4 times a
year.

```
IF MA21(SPY) > MA210(SPY)  -> QQQ  (uptrend)
ELSE IF RSI10(QQQ) < 30    -> QQQ  (buy the dip)
ELSE IF SPY > MA31(SPY)    -> QQQ  (short recovery)
ELSE                       -> SHY  (out of the market)
```

### Rule 2: Pop Bot (SPY against BND)

Buys only when bonds are stronger than stocks (a sign that the rally is not stretched). Sits 72%
of the time in cash and 28% in QLD; switches 29 times a year.

```
TEST = RSI20(BND) > RSI20(SPY)

IF RSI60(SPY) > 50                 (S&P strong)
    IF TEST -> QLD   ELSE -> BIL
ELSE IF RSI200(IEF) < RSI200(TLT)  (long bonds stronger
                                    than medium ones)
    IF TEST -> QLD   ELSE -> BIL
ELSE                               -> BIL
```

### Rule 3: Beat The Market V2

The same trend filter as rule 1, but it leaves the market when Nasdaq is stretched or nervous.
Sits 77% of the time in QQQ; switches 15 times a year.

```
IF MA21(SPY) > MA210(SPY)        (uptrend)
  IF RSI10(QQQ) > 80       -> SHY  (stretched)
  ELSE IF RSI60(QQQ) > 60  -> SHY  (stretched, long)
  ELSE IF Vol7(QQQ) > 3%   -> SHY  (nervous)
  ELSE                     -> QQQ
ELSE                             (downtrend)
  IF RSI10(QQQ) < 30
    IF RSI2(QQQ) < 30      -> QQQ  (buy the dip)
    ELSE                   -> SHY
  ELSE IF SPY > MA31(SPY)  -> QQQ  (short recovery)
  ELSE                     -> SHY
```

### Rule 4: QLD For The Long Term

Above the 200-day average it stays long; below it, it buys sharp drops with leverage or protects
itself. Sits 88% of the time in QQQ; switches 17 times a year.

```
IF SPY > MA200(SPY)                (bull market)
    IF RSI10(QQQ) > 81        -> PSQ   (stretched: bet
                                        on a drop)
    ELSE                      -> QQQ
ELSE                               (bear market)
    IF RSI10(QQQ) < 30        -> QLD   (sharp drop: 2x)
    ELSE IF RSI10(SPY) < 30   -> SPY
    ELSE IF QQQ < MA20(QQQ)   -> the one with the higher
                                 RSI10 between PSQ and SHY
    ELSE                      -> QQQ
```

### How the four become one

1. **At the close**, each rule picks its asset. Each one is worth 25%.
2. **The targets are summed per asset.** If three rules want QQQ and one wants BIL, the target is
   75% QQQ + 25% BIL.
3. **Trade only if some asset moved more than 5 p.p.** from the last executed target. This avoids
   small orders.
4. **At the next day's open**, sell and buy what is needed to reach the target. The orders of the
   four rules offset each other: if one leaves QQQ and another enters, there is no order at all.

That is about **53 days with a switch per year** (one a week, on average). Where the portfolio
spent its time since 2011:

| % of days | Blend 4 | Leveraged Blend 4 |
|---:|---|---|
| 50% | 75% QQQ + 25% cash | 75% QLD + 25% cash |
| 24% | 75% QQQ + 25% QLD | 75% QLD + 25% TQQQ |
| 12% | 50% QQQ + 25% SHY + 25% cash | 50% QLD + 25% SHY + 25% cash |
| 3% | 50% QQQ + 25% QLD + 25% SHY | 50% QLD + 25% TQQQ + 25% SHY |
| 2% | 75% SHY + 25% cash | same |

### The leveraged version

**The signals are exactly the same**, computed on the same assets (SPY, QQQ, BND etc.). Only what
is bought changes:

| The rule says to buy | The leveraged version buys |
|---|---|
| QQQ | **QLD** (2x Nasdaq) |
| QLD | **TQQQ** (3x Nasdaq) |
| SPY | **SSO** (2x S&P) |
| SHY, BIL, PSQ | same |

Equity-market exposure, since 2011:

| | Mean | Max | Min |
|---|---:|---:|---:|
| Blend 4 | 0.78x | 1.5x | −0.25x |
| Leveraged Blend 4 | 1.5x | 2.5x | −0.25x |

That is: on average, the leveraged version is **1.5 times Nasdaq with a brake**. On 90% of days
its exposure is 1x or more; on 6% of days it is practically out.

**Why blend four rules instead of picking the best one?** Because finding 1 says there is no way
to know which one is best. Each rule is wrong at different moments (one exits early, another
late), and the sum is wrong less. The blend was the only one with a Sharpe significantly higher
than QQQ's.

### Results

Standalone, pre-tax, signal at the close and order at the open (Feb 2011-Nov 2026, section 9.2):

| | CAGR | Sharpe | Max drawdown |
|---|---:|---:|---:|
| **Blend 4** | 21.6% | 1.15 | −21% |
| Blend 3x A (Blend 4 + FDN vs XLU) | 24.5% | 1.20 | −18% |
| **Leveraged Blend 4** | 37.2% | 1.12 | −37% |
| Blend 3x C (three pure 3x rules) | 50.9% | 1.14 | −48% |
| TQQQ FTLT | 62.0% | 1.10 | −68% |
| Hold QQQ | 17.8% | 0.82 | −35% |
| Hold QLD (2x) | 28.8% | 0.78 | −64% |
| Hold TQQQ (3x) | 35.6% | 0.78 | −82% |

After tax, the leveraged Blend 4 made 32% a year. Since Jun 2008, Blend 4 made 20.6% a year after
tax, with a drawdown of −21%, against 15.1% and −48% for QQQ.

![Variants](figures/fig12_3x_curves.png)

**How they behaved in the drawdowns:**

| | Covid (Feb-Mar 2020) | 2022 bear market | 2025 tariffs |
|---|---:|---:|---:|
| Blend 4 | −17% | +16% | −17% |
| Leveraged Blend 4 | −32% | +7% | −31% |
| TQQQ FTLT | −60% | +125% | −27% |
| QQQ | −28% | −35% | −23% |

The rules protect in slow drawdowns (2022) and do not protect in fast ones (Covid, 2025): in
those, the leveraged version falls more than QQQ.

## 6. What passed and what did not pass the tests

| Test | Question | Result |
|---|---|---|
| Parameter perturbation | Are the parameters at a lucky peak? | Yes: only 0-2% of the variations match the original. But Blend 4's bad variation (worst 5%) still has a Sharpe above 1 |
| Timing permutation | Is the timing better than entering and leaving at random? | Yes (p = 0.003). It is a weak test |
| Sharpe against QQQ, same window | Is the Sharpe really higher? | Only **Blend 4** passes (p = 0.007). Leveraged: p = 0.12 |
| Deflated Sharpe, counting the ~2,000 tested | Does it survive the fact that the best was picked out of thousands? | **No, none** |
| Synthetic markets (10 years) | What about a shuffled future? | Blend 4: 54% chance of beating QQQ and 93% of falling less |
| Control | Does a 3x picked without peeking at the recent period work? | **No.** It earned less than QQQ after the edit |

**Honest reading:** Blend 4 reduces drawdown, and there is no evidence that it raises return. The
leveraged version earns more because it carries more exposure. The pure 3x strategies (TQQQ FTLT,
YYPT, Blend 3x C) were picked by looking at the period in which they worked, and the only one
picked without peeking failed.

## 7. The core portfolio and the sleeve

**The 55 GDE / 45 RSST core alone** (2011-2026; before the ETFs launched it is a model built from
the components, section 9.8):

- Exposure per US$ 1: 0.945 in stocks, 0.495 in gold and 0.45 in trend. Total of 1.89.
- CAGR of 15.7% (14.7% after tax), volatility of 20.5%, maximum drawdown of −36%.
- **It is already the risk part:** it has QQQ's volatility. That is why Blend 4 without 3x, here,
  acts as a stabilizer and not as "high risk".
- On the proportion: with 55/45 gold is 10% larger than trend. To equalize it would be
  52.6 / 47.4. The difference in the result is nil (15.73% against 15.70% a year).

**With a 25% sleeve and annual rebalancing** (after tax):

| Sleeve | CAGR | Sharpe | Max drawdown | If there is no edge: chance of a drawdown worse than −40% in 10 years |
|---|---:|---:|---:|---:|
| None (core alone) | 14.7% | 0.75 | −36% | 20% |
| Blend 4 (no 3x) | 15.7% | 0.84 | −31% | 7% |
| **Leveraged Blend 4** | **19.3%** | 0.88 | −35% | **23%** |
| Blend 3x C | 23.0% | 0.93 | −39% | 40% |
| TQQQ FTLT | 26.2% | 0.94 | −45% | 57% |
| Hold TQQQ only | 21.7% | 0.80 | −46% | 71% |

- The **leveraged Blend 4** is the one that fills the "high risk, high return" role without
  worsening the portfolio: more return historically, same drawdown, and nearly neutral if the
  edge does not exist.
- The **pure 3x strategies** earn more historically and worsen the portfolio a lot if the edge
  does not exist. They only make sense with automation (MOC) and a smaller sleeve.
- An investor who accepts a 40-50% drawdown in the portfolio has Blend 3x C with 20-30%,
  automated, as the next option.

## 8. Telltale: does it end with more money than QQQ?

The telltale is the strategy's equity divided by the benchmark's. To get long windows, the rules
were run since **1987**, reconstructing the ETFs that did not exist (section 9.9).

**The benchmark falls too.** In the long history, QQQ fell **83%** (2000-2002). Blend 4 fell 37%
and the leveraged version 62% over the same period. That is: the blends' drawdown was smaller
than QQQ's, not larger.

![Telltale against QQQ](figures/fig17_telltale_curves.png)

**In how many windows it ended ahead of QQQ** (monthly starts, 1987-2026, pre-tax):

| | 3 years | 5 | 10 | 15 | 20 | 30 |
|---|---:|---:|---:|---:|---:|---:|
| Blend 4 (no 3x) | 51% | 59% | 76% | 100% | 100% | 100% |
| **Leveraged Blend 4** | 87% | 92% | 100% | 100% | 100% | 100% |
| Hold QLD only | 67% | 65% | 65% | 41% | 28% | 83% |
| Hold TQQQ only | 60% | 61% | 59% | 38% | 26% | 0% |

- **The real cost was time behind QQQ.** Blend 4 without 3x spent 13 years behind in the 1990s.
  All of its edge came from three episodes: 2000-2002, 2008 and 2022.
- **Leverage alone is not enough.** Holding QLD or TQQQ lost to QQQ in most 15- and 20-year
  windows. QLD is still below its March 2000 peak relative to QQQ.
- In 10-year windows, the leveraged version ended with 6.5 times QQQ at the median and 1.1 times
  at the worst.

**Going forward** (Monte Carlo, chance of beating QQQ in 10 years):

| | Full edge | Half | None |
|---|---:|---:|---:|
| Blend 4 (no 3x) | 75-91% | 63-74% | 53-55% |
| Leveraged Blend 4 | 98-100% | 74-84% | 29-32% |
| Hold TQQQ only | 37-48% | 19-23% | 6-7% |

![How much of the edge has to survive](figures/fig20_telltale_edge.png)

- The leveraged version needs about **20% of the historical excess return** to survive in order
  to pass 50%.
- With no edge at all, the more volatile one ends behind, because volatility eats compounded
  return. That is why the one without 3x becomes a coin flip and the leveraged one loses in 70%
  of cases.
- Finding 1 says that losing a good part of the edge is the typical case. The "half" and "none"
  scenarios are not pessimism.

**In the investor's portfolio (2011-2026):**

| | Against QQQ: 10-year windows ahead | Final equity ÷ QQQ | ÷ SPY |
|---|---:|---:|---:|
| 55/45 core alone | 7% | 0.76 | 1.38 |
| + 25% leveraged Blend 4 | 89% | 1.59 | 2.90 |
| + 25% Blend 3x C | 100% | 2.77 | 5.04 |

The core alone beat SPY and lost to QQQ. It is the sleeve that puts the total ahead of QQQ.

## 9. Rebalancing: annual, band or both?

Target of 25%, band of ±5 p.p., leveraged Blend 4, after tax (section 9.10):

| Rule | CAGR | Max drawdown | Sleeve (min-max) | Trades per year |
|---|---:|---:|---:|---:|
| Never | 23.1% | −34% | 22-77% | 0 |
| Annual | 19.3% | −35% | 21-34% | 0.95 |
| Annual, only if outside the band | 19.4% | −35% | 22-35% | 0.38 |
| **Band** | 19.2% | −35% | **20-30%** | 0.51 |
| Annual + band | 19.3% | −35% | 20-30% | 1.52 |

![Sleeve weight under each rule](figures/fig22_rebalancing.png)

- **Return and drawdown are the same** among the rules that rebalance, in the history and in
  Monte Carlo. The choice is operational.
- **The band alone** is the only one that keeps the sleeve always between 20% and 30%, with 8
  trades in 16 years.
- **"Both together"** triples the trades with no gain.
- **"Never"** earns more historically because the sleeve becomes 77% of the portfolio. It stops
  being the portfolio that was designed.
- With directed monthly contributions, selling becomes even rarer (0.4 per year).
- Selling the sleeve generates almost no new tax, because the strategy already realizes all the
  gain every year. What generates tax is selling the core to rebuild the sleeve after a drawdown.

## 10. Risks and caveats

- **Selection bias, twice.** The shortlist was picked after looking at ~2,000 backtests, and the
  blend was built after seeing the list. The Deflated Sharpe says exactly that.
- **TQQQ's entire life is a bull market.** The history before 2011 is reconstructed: nobody
  traded a 3x ETF in 2000.
- **Fast drawdowns.** The rules react in days, not hours. In Covid and 2025 the leveraged version
  fell more than QQQ.
- **The core's ETFs are new.** GDE and RSST have only a few years of life. The real RSST earned
  4.6 p.p. a year less than the components suggest. In March 2020 the stacking did not protect:
  the modeled drawdown was larger than the S&P 500's.
- **Combined leverage.** Core and sleeve together exceed 1.9 of exposure per US$ 1.
- **Overlapping windows.** 20-year windows taken from 40 years of history are about two
  independent observations.
- **Two to three years of real results prove nothing**, for either side.

## 11. Practical plan

1. **Paper trading for 3 to 6 months** of the leveraged Blend 4, comparing against "hold QLD
   only" and "hold TQQQ only". A daily script that prints "what to do tomorrow at the open" can
   be built.
2. **Minimum capital in the sleeve:** about US$ 10k, on IBKR's tiered plan. Below that, the
   minimum commission and whole shares eat the edge.
3. **Daily routine:** after the close, compute the four rules' target. If some asset moved more
   than 5 p.p., send the orders for the next open. That is about 53 days with a switch and 180
   orders a year.
4. **Monthly routine:** on contribution day, send the money to the side below target. Sell only
   if the sleeve is outside 20-30%.
5. **Later, if wanted:** automate with a 15:45 signal and a MOC order (margin account).
6. **Talk to an accountant** about computing the tax in reais and about estate tax before sizing
   the position in US assets.

## 12. Later work

- **`02-blend4-optimization.md`:** of 194 configurations tested on Blend 4 (7 hypotheses), none
  passed as a robust improvement, so the leveraged Blend 4 stays as is. A 50/50 blend of Blend 4
  and the leveraged version gives 25.3% a year after tax with a −29% drawdown. The unified Blend
  4 (4 ETFs instead of 6) gives the same result, and the final M4UX (TQQQ, PSQ, ZROZ, BIL) reaches
  34.0% a year after tax with a −35.8% drawdown in 2011-2026 (real ETFs).
- **`03-core-portfolio-m4ux.md`:** a sleeve in M4UX on top of the 55 GDE / 45 RSST core improves
  return, Sharpe and drawdown up to about 50%; a 20% sleeve takes the IRR from 14.6% to 18.9% and
  the max drawdown from −47% to −34% (1988-2026, mostly simulated). In the Monte Carlo with no
  edge, the sleeve stops beating the core alone.
- **`04-brazilian-investor.md`:** measured in reais, the portfolio's drawdown is smaller than in
  dollars. The best fixed income for a third bucket is IMA-B 5 (ETF B5P211); Treasuries (IEF, ZROZ)
  worsen the portfolio in reais.
- **`05-daily-signal-validation.md`:** `scripts/signal/blend4_today.py` (day's allocation of Blend 4; options
  `--date`, `--normal`, `--json`) shows 0 divergences against the full calculation and against the
  study's backtest over 1,988 trading days. `scripts/signal/m4ux_today.py` (the M4UX sleeve, with `--share` for the
  sleeve band) passes the same checks against `scripts/blend4/m4ux.py`.
- **`06-final-portfolio.md`:** the final decision. 70% core (55 GDE / 45 RSST) + 30% M4UX, kept at 30% with a
  5 p.p. band; 30% was picked because it keeps the max drawdown at or below the core's (1988-2026, pre-tax:
  23.3% IRR, Sharpe 0.88, max drawdown −36%, against 15.3%, 0.65 and −47% for the core alone).
