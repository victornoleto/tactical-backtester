# tactical-backtester

Backtests of tactical and leveraged-ETF strategies with realistic execution, Brazilian capital-gains tax and
robustness tests. The repository holds the framework (`tbt/`), the scripts that ran every study, and the
reports with what was learned.

The study started from Composer's public catalog: about 2,400 community strategies ("symphonies") rebuilt with
an independent interpreter and re-run with a signal at the close and a fill at the next open, a 15% annual tax on
realized gains, and costs. From there it moved to a small blend of simple rules, its leveraged version, and how
much of it belongs next to a long-term portfolio.

> **Not investment advice.** The reports make concrete recommendations for one investor's situation (a
> Brazilian resident trading US ETFs at IBKR). Backtests, including these, overstate what you will get.

## What the study found

1. **A better backtest predicted a worse future.** Across 1,571 symphonies, the Sharpe ratio before the
   author's last edit is negatively rank-correlated (−0.22) with the Sharpe after it. Before the edit, 79% beat
   QQQ on Sharpe; after it, 31%.
2. **Execution timing matters for fast rules.** Dip-buying rules on 3x ETFs lose about a third of their return
   when traded at the next open instead of the same close; slow trend rules barely notice.
3. **Nothing passes a strict multiple-testing bar** (White's Reality Check, Deflated Sharpe). What holds up,
   modestly, is a blend of a few simple trend and mean-reversion rules ("Blend 4"), which mainly cuts drawdown.
4. **The extra return of the leveraged versions is leverage.** The rules buy a smaller drawdown for it.
5. **Telltale back to 1987:** the leveraged Blend 4 ended ahead of QQQ in every rolling window of 10 years or
   more; holding TQQQ did not. Going forward, that depends on how much of the edge survives.
6. **Optimizing Blend 4 further found nothing robust** (7 hypotheses, 194 trials); a unified, simpler version
   (M4UX) keeps the same behavior.
7. **Final portfolio:** 70% core (55 GDE / 45 RSST) + 30% M4UX sleeve, kept at 30% with a 5 p.p. band and
   contributions sent to the bucket furthest below target. 1988–2026 simulated, pre-tax: 23.3% IRR, Sharpe 0.88,
   max drawdown −36%, against 15.3%, 0.65 and −47% for the core alone. If the sleeve's edge disappears, it beats
   the core alone in only 43% of 10-year Monte Carlo paths.

## Reports

Read them in order; [`reports/README.md`](reports/README.md) says what each one answers.

| Report | Topic |
|---|---|
| [`00-summary.md`](reports/00-summary.md) | The conclusions and the practical plan, in a few pages |
| [`01-full-study.md`](reports/01-full-study.md) | The full study: data, framework, Composer screening, execution, tax, robustness, 3x variants, telltale, rebalancing |
| [`02-blend4-optimization.md`](reports/02-blend4-optimization.md) | Trying to improve Blend 4, and the unified M4UX rule |
| [`03-core-portfolio-m4ux.md`](reports/03-core-portfolio-m4ux.md) | 55 GDE / 45 RSST core plus an M4UX sleeve, with monthly contributions |
| [`04-brazilian-investor.md`](reports/04-brazilian-investor.md) | Contributions in BRL, PTAX, and Brazilian inflation-linked bonds |
| [`05-daily-signal-validation.md`](reports/05-daily-signal-validation.md) | How the daily signal script is checked against the backtest |
| [`06-final-portfolio.md`](reports/06-final-portfolio.md) | **The final decision:** 70% GDE/RSST core + 30% M4UX, its rules, stress tests and optional bonds |
| [`audit.md`](reports/audit.md) | Independent technical audit that led to the fixes in the current numbers |

## Setup

Requires [uv](https://docs.astral.sh/uv/) and Python 3.11+.

```
uv sync
```

Then download the data: [`data/README.md`](data/README.md) lists every source and the script that fetches it
(testfol.io, Composer, Alpaca, Yahoo Finance, FRED, Banco Central do Brasil, ANBIMA). Only Alpaca needs an
account. After that:

```
uv run pytest -q
```

## Quick use

```
uv run python -m scripts.tools.run --list                         # strategies and parameters
uv run python -m scripts.tools.run -s sma_regime -p n=200 -p enter_band=0.04 -p exit_band=0.03 --sens
uv run python -m scripts.tools.run -s rsi_dip -p risk_on=QLD --start 2000-01-01 --cash-rate 0.03
uv run python -m scripts.tools.optimize -s sma_regime -g n=100,150,200,250 -g enter_band=0,0.02,0.04 --wf
uv run python -m scripts.tools.examples                           # Python API: Rules, Custom, Blend
uv run python -m scripts.signal.m4ux_today --share 0.31           # today's M4UX orders + sleeve band (needs Alpaca)
uv run python -m scripts.signal.blend4_today                       # today's Blend 4 weights (needs Alpaca)
```

Generated CSV and self-contained HTML reports go to `output/` (git-ignored); figures used by the reports go to
`reports/figures/`.

## Layout

| Path | Role |
|---|---|
| `tbt/indicators.py` | SMA/EMA/WMA/HMA/KAMA, RSI, CMO, MACD, PPO, TRIX, stochastic, Williams %R, ROC, momentum, z-score, Bollinger, Donchian, Keltner, realized vol, ATR\*, slope, crossover, `hysteresis` |
| `tbt/strategy.py` | `Strategy` base → target weights; BuyHold, SMARegime, MACross, RSIDipInTrend, MACDTrend, DonchianBreakout, LeverageLadder, VolTarget, Rules, Custom, Blend |
| `tbt/engine.py` | Vectorized research engine (`backtest`, `run`): close only, no tax |
| `tbt/sim.py` | Share-based simulator with next-open or close execution, average cost, Brazilian tax; every number in the reports comes from here |
| `tbt/portfolio.py` | Core portfolio + tactical sleeve in one account, rebalancing policies, contributions, joint Monte Carlo |
| `tbt/composer.py` | Composer symphony interpreter, with public-API download and cache |
| `tbt/ohlc.py`, `tbt/intraday.py` | Adjusted OHLC (Alpaca + Yahoo), raw prices and dividends, PTAX, risk-free, 15:45 ET prices |
| `tbt/robust.py` | Bootstrap, permutation, synthetic markets, perturbation, PSR/DSR, Reality Check |
| `tbt/metrics.py`, `tbt/optimize.py`, `tbt/report.py`, `tbt/simreport.py` | Metrics, grid search / walk-forward, HTML reports |
| `scripts/data/` | Data collectors (testfol.io, Composer, Alpaca, Yahoo, BCB, ANBIMA) |
| `scripts/composer/` | Composer catalog: reproduction, screening, out-of-sample decay |
| `scripts/robust/` | Robustness battery, synthetic markets, 15:45 signal, tax scenarios |
| `scripts/blend4/` | Blend 4 optimization, unified Blend 4 and M4UX |
| `scripts/portfolio/` | Core + sleeve studies: 3x variants, telltale, M4UX sleeve, BRL investor, final portfolio |
| `scripts/signal/` | Daily signals (`m4ux_today`, `blend4_today`) and their stress test |
| `scripts/tools/` | Generic CLI (`run`, `optimize`), examples, report figures, PDF export |
| `audit/` | The audit's scripts by folder (`infra`, `sim`, `composer`, `ohlc`, `robust`, `method`, `gaps`; index in `reports/audit.md` §8) and the prompt that commissioned it (`audit/PROMPT.md`) |
| `tests/` | Unit and regression tests |

\*The long simulated series only have closes, so ATR, stochastic, Williams %R and Donchian use the close there.

### Engine conventions

- Weights are decided at the close of day t. `delay=1` executes at that close (MOC) and earns day t+1's return;
  `delay=2` executes the next day. In `tbt/sim.py`, `exec="next_open"` fills at the next open.
- Leftover weight is cash (`cash_rate`, default 0). Cost = `cost_bps` × turnover (default 5 bps).
- Rebalances only when the target changes (weights drift in between); `min_change` (default 0.05) avoids
  trading tiny weight changes.
- Signals are computed on the signal asset (e.g. QQQ) and applied to the traded asset (`risk_on`).
- **Compute weights on the full panel, then trim** (`load_panels` → `trim_panels`): trimming first resets the
  indicators' warm-up.
- Tax: **15% × max(0, net realized gain of the calendar year)**, average cost per ticker, no loss carry-forward,
  paid on the first session of the next year. `cagr_liq` liquidates everything at the end and pays the pending
  tax, so **compare strategy and buy & hold by `cagr_liq`**. Options (off by default): `carry_loss`, `fx` (tax in
  BRL), `div`/`div_tax`, `lots` (whole shares), `commission` (`IBKR_FIXED`, `IBKR_TIERED`), `trade_map`,
  `schedule`.
- Negative weights or weights summing above 1 raise an error (no shorting, no margin).
- Validated: buy & hold QQQ/QLD/TQQQ reproduces testfol.io's CAGR and max drawdown (±0.01 p.p.).

### A new strategy

```python
from tbt import ind, load_prices
from tbt.engine import run
from tbt.strategy import Strategy, state_to_weights

class MyStrategy(Strategy):
    defaults = dict(signal="QQQ", n=50, risk_on="TQQQ", risk_off="CASH")
    def weights(self, prices):
        s = self.src(prices)
        state = ind.hysteresis(ind.crossover(s, ind.ema(s, self.p["n"])), s < ind.ema(s, self.p["n"]))
        return state_to_weights(state, self.p["risk_on"], self.p["risk_off"])

print(run(MyStrategy(n=30), load_prices()).stats())
```

## Reproduce

With the data in place, this order rebuilds every output and figure (about 20 minutes on 24 cores; most steps
take seconds):

```
uv run python -m scripts.composer.composer_manual baeJiuASyGwMZGYRfQmn
uv run python -m scripts.composer.composer_screen eval
uv run python -m scripts.composer.composer_screen validate --cached-only
uv run python -m scripts.composer.composer_screen report
uv run python -m scripts.composer.composer_screen eval --universe all
uv run python -m scripts.composer.composer_screen report_full
uv run python -m scripts.composer.oos_decay
uv run python -m scripts.robust.robustness
uv run python -m scripts.robust.synth_blocks
uv run python -m scripts.robust.near_close
uv run python -m scripts.robust.brazil_tax_scenarios
S3X="fdn_xlu yypt tqqq_ftlt xlu_jnk blend3x_a blend3x_b blend3x_c blend_lev blend"
uv run python -m scripts.robust.robustness --only $S3X --out output/portfolio/leveraged_3x
uv run python -m scripts.robust.synth_blocks $S3X --out output/portfolio/leveraged_3x
for c in modes ext shares port portmodes html; do uv run python -m scripts.portfolio.leveraged_3x $c; done
for c in calib port contrib html; do uv run python -m scripts.portfolio.core_portfolio $c; done
for c in build check roll mc edge stats port rebal figs; do uv run python -m scripts.portfolio.telltale $c; done
uv run python -m scripts.tools.make_report_figs
uv run python -m scripts.blend4.optimize_blend4 all
uv run python -m scripts.blend4.optimize_blend4_final front h7 synth pert moc dsr merge verdict figs
uv run python -m scripts.blend4.optimize_blend4_unified
uv run python -m scripts.blend4.optimize_blend4_long
uv run python -m scripts.blend4.m4ux
uv run python -m scripts.blend4.m4ux_variants
uv run python -m scripts.portfolio.portfolio_m4ux
uv run python -m scripts.portfolio.portfolio_m4ux extras
uv run python -m scripts.portfolio.portfolio_m4ux_report
uv run python -m scripts.portfolio.portfolio_brazil
uv run python -m scripts.portfolio.final_portfolio data figs report
uv run python -m scripts.signal.blend4_stress            # needs Alpaca
uv run python -m scripts.blend4.blend4_diagram
```

The scripts in `audit/` are a record of the audit described in `reports/audit.md`. Several of them test the
pre-fix code on purpose or read outputs of that time, so they don't all run against the current code.

## License

MIT. See [LICENSE](LICENSE).
