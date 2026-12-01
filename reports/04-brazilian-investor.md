# A/B/C portfolio for the Brazilian case: contributions in reais and IPCA-linked fixed income

> **Note (2026-11-30):** the tables in this file are from the previous M4UX (QLD + TQQQ). The
> current M4UX uses only TQQQ and changes each number by up to 0.3 p.p.; the CSVs and figures in
> `output/portfolio/brazil/` are already on the new version.

> **With the final portfolio (70/30, [`06-final-portfolio.md`](06-final-portfolio.md)).** The M4UX share used here
> (30%) is the final one. The optional bond bucket in 06 is measured in dollars (IEF); for someone measuring in
> reais, this report's finding stands: IMA-B 5 fits that bucket and IEF/ZROZ do not.

**Result: in reais, the portfolio falls less than in dollars (the exchange rate cushions the
crises), and the best fixed income for bucket C is Brazilian and short: IMA-B 5 (ETF B5P211).
Treasuries (IEF, ZROZ) worsen the portfolio when measured in reais.**

Simulation: R$ 10k initial + R$ 1k on the first trading day of each month, converted at the day's
PTAX rate. Everything is measured in reais, and the 15% tax applies to the gain in reais
(exchange-rate change included). Main window: May 2004 to Nov 2026 (the IMA-B starts on
2004-04-30). Script: `scripts/portfolio/portfolio_brazil.py` (20 s).

Over the period, the dollar went from R$ 2.96 to R$ 5.54 (2.8% a year) and the IPCA ran at 5.5%
a year.

## 1. M4UX sleeve, in reais and in dollars (no fixed income)

![Reais and dollars](figures/brazil_f01_sleeve_brl_usd.png)

| M4UX sleeve | Final equity | IRR in R$ | Real IRR (above IPCA) | Max drawdown in R$ | Worst year | 2008 | 2022 | IRR in US$ | Max drawdown in US$ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0% | R$ 5.6M | 21.3% | 15.0% | −28% | −16% | −22% | −17% | 15.8% | −47% |
| 10% | R$ 7.9M | 23.6% | 17.2% | −26% | −14% | −13% | −14% | 18.1% | −39% |
| 20% | R$ 10.5M | 25.6% | 19.0% | −27% | −14% | −5% | −14% | 20.0% | −32% |
| **30%** | R$ 14.5M | 27.7% | 21.0% | −29% | −12% | +4% | −12% | 22.0% | −32% |
| 40% | R$ 20.0M | 29.8% | 23.0% | −30% | −11% | +14% | −11% | 24.1% | −32% |
| 50% | R$ 26.9M | 31.8% | 24.9% | −32% | −11% | +24% | −10% | 26.1% | −32% |
| 70% | R$ 49.9M | 36.0% | 28.9% | −36% | −13% | +48% | −9% | 30.3% | −32% |
| 100% | R$ 116.8M | 41.8% | 34.4% | −48% | −17% | +86% | −6% | 36.1% | −35% |

Total contributed: R$ 280k. Complete in `sleeve_m4ux_2004.csv`; the window since 1995 is in
`sleeve_m4ux_1995.csv` and gives the same picture (70/30: 28.0% IRR, drawdown of −29%).

- **The exchange rate cushions.** The pure core falls 28% in reais against 47% in dollars: in 2008
  the dollar rose while the stock market fell. With 30% in M4UX, the 2008 drawdown in reais
  becomes +4%.
- **In reais, the 30% sleeve does not reduce the drawdown** (−29% against −28%); it only raises the
  return. The worst drawdown in reais is the one at the end of 2018, and 2025's comes close: in
  both, stocks and the dollar fell together.
- **The IRR in reais is higher than in dollars** because the real depreciated and because fixed
  contributions in reais bought more dollars from 2005 to 2012.

## 2. Which fixed income in bucket C? (M4UX fixed at 30%)

| Fixed income | With 20%: IRR | Drawdown | Worst year | 2022 | With 40%: IRR | Drawdown | Worst year | 2022 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| No fixed income (70/30) | 27.7% | −29% | −12% | −12% | | | | |
| IMA-B | 25.8% | −23% | −10% | −9% | 23.9% | −19% | −6% | −5% |
| **IMA-B 5** | 25.8% | −23% | −9% | −8% | 24.0% | −18% | −3% | −2% |
| CDI | 25.5% | −25% | −8% | −7% | 23.3% | −19% | −2% | −1% |
| IEF (in reais) | 25.2% | −25% | −14% | −14% | 22.5% | −28% | −15% | −14% |
| ZROZ (in reais) | 25.3% | −26% | −19% | −19% | 22.6% | −32% | −26% | −25% |

- **IMA-B 5 and IMA-B earn the same inside the portfolio; IMA-B 5 falls less.** Alone: 10.8% and
  10.6% a year, with a max drawdown of −5% and −14%.
- **CDI** cuts the drawdown almost equally and earns 0.5 to 0.7 p.p. less.
- **Treasuries do not work in reais.** They add currency risk without adding return: with 40% in
  IEF the drawdown goes back to −28%.

## 3. Bucket C from 0% to 100% (the rest stays 70/30 between GDE/RSST and M4UX)

![Bucket C](figures/brazil_f02_bucket_c.png)

| IMA-B 5 | A / B / C | Final equity | IRR | Real IRR | Max drawdown | Worst year |
|---|---|---:|---:|---:|---:|---:|
| 0% | 70 / 30 / 0 | R$ 14.5M | 27.7% | 21.0% | −29% | −12% |
| 10% | 63 / 27 / 10 | R$ 11.6M | 26.2% | 19.6% | −26% | −10% |
| 20% | 56 / 24 / 20 | R$ 9.1M | 24.6% | 18.1% | −23% | −9% |
| 30% | 49 / 21 / 30 | R$ 7.2M | 23.0% | 16.6% | −19% | −8% |
| 40% | 42 / 18 / 40 | R$ 5.5M | 21.3% | 14.9% | −16% | −5% |
| 50% | 35 / 15 / 50 | R$ 4.3M | 19.7% | 13.4% | −14% | −3% |
| 70% | 21 / 9 / 70 | R$ 2.7M | 16.5% | 10.4% | −10% | +1% |
| 100% | 0 / 0 / 100 | R$ 1.2M | 10.8% | 5.0% | −5% | +3% |

Each 10 p.p. of IMA-B 5 costs about 1.6 p.p. of IRR and removes about 3 p.p. of drawdown.
Tables for IMA-B and CDI in `bucket_C_IMAB.csv` and `bucket_C_CDI.csv`. Curves in
`brazil_f03_curves.png`.

References since 2004, in reais: 100% CDI 9.5% a year; QQQ only 21.3% with a drawdown of −47%; SPY
only 16.9% with a drawdown of −51%.

## 4. Data

| Series | Source | Period | Note |
|---|---|---|---|
| Dollar (PTAX sell) | Central Bank, SGS 1 | 1986 → today | `scripts/data/bcb.py` |
| Daily CDI | Central Bank, SGS 12 | 1986 → today | |
| Monthly IPCA | Central Bank, SGS 433 | 1986 → today | only for the real IRR |
| IMA-B, IMA-B 5, IMA-B 5+ | Central Bank, SGS 12466/7/8 | 2004-04-30 → 2023-05-22 | the Central Bank stopped republishing |
| IMA-B, IMA-B 5, IMA-B 5+ | ANBIMA, summary table | 05/2023 → today | `scripts/data/anbima.py`; one sample per week, interpolated |
| IMAB11, B5P211, IB5M11, IMBB11 | Yahoo | 2019 → today | **discarded**: stalled stretches and ±30% jumps |

The ANBIMA index matches the Central Bank's on the date they share (zero difference).

## 5. Limits

- **Currency cost left out.** IOF and the remittance spread (today around 1% to 2%) are not
  included, neither on contributions nor on transfers between the bucket in reais and the dollar
  ones. This slightly favors portfolios with more dollars and rules with more transfers.
- **Index, not ETF.** IMA-B 5 has no fee; B5P211 charges 0.20% a year and may trade at a premium or
  discount.
- **Simplified tax.** 15% on the gain realized in the year, a single account. In practice the
  fixed-income ETF pays 15% on sale and does not offset against foreign gains.
- **The IMA after May 2023 is weekly**, interpolated within the week.
- **Nominal contribution**: R$ 1k in 2004 is worth about R$ 3.4k today.
- All the limits of the dollar study apply: GDE, RSST and the leveraged assets are largely
  simulated over the period.
