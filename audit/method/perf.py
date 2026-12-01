"""Optimizations: where the time is spent and how much simple changes gain (nothing is applied to the project).

    python -m audit.method.perf
"""
import cProfile
import io
import pstats
import time
import warnings

from audit.infra._common import h, np, panels, pd, report

from tbt import composer as qc
from tbt.sim import simulate
from scripts.robust.robustness import SPECS, Spec

warnings.filterwarnings("ignore")


def mdd_fast(s: pd.Series, n: int) -> pd.Series:
    """max-drawdown over a rolling window, vectorized (same definition as tbt/composer.py:53)."""
    x = s.to_numpy(float)
    out = np.full(len(x), np.nan)
    if len(x) >= n:
        w = np.lib.stride_tricks.sliding_window_view(x, n)
        out[n - 1:] = (1 - w / np.maximum.accumulate(w, axis=1)).max(axis=1)
    return pd.Series(out * 100, s.index)


def timeit(f, n=3):
    best = 1e9
    for _ in range(n):
        t = time.perf_counter(); f(); best = min(best, time.perf_counter() - t)
    return best


with report("perf"):
    spec = Spec(SPECS["blend"]["ids"])
    C, O = panels(spec.tickers())
    W = spec(C)
    h("1. tbt/sim.py: cost of one simulation (Blend 4, ~4,600 days × 9 assets)")
    t_sim = timeit(lambda: simulate(W, O, C, start=C.index[260], exec="next_open"))
    t_gross = timeit(lambda: simulate(W, O, C, start=C.index[260], exec="next_open", with_net=False))
    t_w = timeit(lambda: spec(C))
    print(f"simulate (gross + tax): {t_sim * 1e3:.0f} ms · gross only: {t_gross * 1e3:.0f} ms · generate weights (4 symphonies): {t_w * 1e3:.0f} ms")
    pr = cProfile.Profile(); pr.enable(); simulate(W, O, C, start=C.index[260], exec="next_open"); pr.disable()
    s = io.StringIO(); pstats.Stats(pr, stream=s).sort_stats("cumulative").print_stats(12)
    print("\n".join(l[:150] for l in s.getvalue().splitlines()[4:26]))
    print("\n=> `simulate` runs _run twice (gross and after tax) and rebuilds the taxes DataFrame with pd.concat per year;")
    print("   the daily loop itself is cheap. The time of a battery is dominated by the NUMBER of simulations")
    print("   (permutation: 300; synthetic: 200; perturbation: 100), not by the cost of each one.")

    h("2. tbt/composer.py:53: max-drawdown with rolling.apply (Python lambda per window)")
    s_ = C["QQQ"]
    for n in (10, 60, 252):
        a = timeit(lambda: qc._fn("max-drawdown", s_, n), 1)
        b = timeit(lambda: mdd_fast(s_, n), 3)
        d = float((qc._fn("max-drawdown", s_, n) - mdd_fast(s_, n)).abs().max())
        print(f"window {n:3d}: rolling.apply {a * 1e3:7.1f} ms · sliding_window_view {b * 1e3:6.2f} ms · {a / b:5.0f}× · max diff. {d:.1e}")

    h("3. Interpreter: intermediate frames")
    import json
    from audit.infra._common import COMPOSER
    full = pd.read_csv("output/composer/composer_full_ok.csv").sort_values("nodes")
    for q in (0.5, 0.9, 0.99):
        r = full.iloc[int(q * (len(full) - 1))]
        tree = json.load(open(COMPOSER / f"{r['id']}_symphony.json", encoding="utf-8"))
        sym = qc.Symphony(tree)
        Cx, Ox = panels(sym.tickers())
        t = timeit(lambda: qc.Symphony(tree).weights(Cx), 1)
        print(f"size percentile {q:.0%} ({int(r['nodes'])} nodes, {Cx.shape[1]} tickers): weights in {t * 1e3:.0f} ms")
    print("=> each node returns a dates × tickers DataFrame and the children are summed with DataFrame.add(fill_value=0);")
    print("   on large trees this dominates. Evaluating in numpy over a fixed set of columns would solve it, but the")
    print("   whole universe already runs in ~2 minutes with 12 processes (audit/method/oos_decay_fix.py), so it is low priority.")
