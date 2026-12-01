"""Interpreter of Composer symphonies (JSON from the public API) -> daily target weights.

Evaluation is vectorized: each tree node returns a DataFrame (dates × tickers) of weights.
Supported nodes: root, group, wt-cash-equal, wt-cash-specified, wt-inverse-vol (assets only),
if / if-child, filter (assets only) and asset.

Functions (on the adjusted price):
  current-price, moving-average-price, exponential-moving-average-price,
  relative-strength-index (Wilder), cumulative-return (%), moving-average-return (%),
  standard-deviation-return (%), standard-deviation-price, max-drawdown (%).

Download of a public symphony:
  GET  https://backtest-api.composer.trade/api/v1/public/symphonies/<id>/score?score_version=v1
  POST https://backtest-api.composer.trade/api/v2/public/symphonies/<id>/backtest   (official curve)
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from tbt import indicators as ind

COMPARATORS = {
    "gt": lambda a, b: a > b, "gte": lambda a, b: a >= b,
    "lt": lambda a, b: a < b, "lte": lambda a, b: a <= b, "eq": lambda a, b: a == b,
}


def _fn(name: str, s: pd.Series, n) -> pd.Series:
    n = int(n) if n not in (None, "") else None
    r = s.pct_change()
    if name == "current-price":
        return s
    if name == "moving-average-price":
        return ind.sma(s, n)
    if name == "exponential-moving-average-price":
        return ind.ema(s, n)
    if name == "relative-strength-index":
        return ind.rsi(s, n)
    if name == "cumulative-return":
        return (s / s.shift(n) - 1) * 100
    if name == "moving-average-return":
        return r.rolling(n).mean() * 100
    if name == "standard-deviation-return":
        return r.rolling(n).std() * 100
    if name == "standard-deviation-price":
        return s.rolling(n).std()
    if name == "max-drawdown":
        # largest peak→trough drawdown within the n-day window (sliding windows: up to 30× faster
        # than rolling.apply on short windows, same result)
        x = s.to_numpy(float)
        out = np.full(len(x), np.nan)
        if len(x) >= n:
            w = np.lib.stride_tricks.sliding_window_view(x, n)
            out[n - 1:] = (1 - w / np.maximum.accumulate(w, axis=1)).max(axis=1)
        return pd.Series(out, s.index) * 100
    raise NotImplementedError(f"Composer function not supported: {name}")


_PERIODS = {"weekly": "W", "monthly": "M", "quarterly": "Q", "yearly": "Y"}


def _window(node: dict, prefix: str):
    """Window of a function (the fields vary between Composer versions)."""
    for key in (f"{prefix}-window-days", f"{prefix}-fn-params"):
        v = node.get(key)
        if isinstance(v, dict):
            v = v.get("window")
        if v not in (None, ""):
            return v
    return None


def norm_ticker(t):
    """Ticker name as it is in the price cache: 'EQUITIES::BIL//USD' -> 'BIL'; 'BRK/B' -> 'BRK-B'."""
    if not isinstance(t, str):
        return t
    if "::" in t:
        t = t.split("::", 1)[1]
    if t.endswith("//USD"):
        t = t[:-5]
    return t.replace("/", "-")


def _norm_tree(n: dict) -> None:
    if n.get("step") == "asset" and "ticker" in n:
        n["ticker"] = norm_ticker(n["ticker"])
    if n.get("step") == "if-child":
        if n.get("lhs-val"):
            n["lhs-val"] = norm_ticker(n["lhs-val"])
        if n.get("rhs-val") and not n.get("rhs-fixed-value?"):
            n["rhs-val"] = norm_ticker(n["rhs-val"])
    for c in (n.get("children") or []):
        _norm_tree(c)


class Symphony:
    def __init__(self, tree: dict, overrides: dict | None = None):
        """overrides: {node_id: {field: value}} for parameter-sensitivity tests."""
        _norm_tree(tree)        # the catalog uses three ticker spellings; without this ~7% of the symphonies were left out
        self.tree = tree
        self.overrides = overrides or {}
        self._cache: dict = {}

    @classmethod
    def load(cls, path: str | Path, **kw) -> "Symphony":
        return cls(json.loads(Path(path).read_text(encoding="utf-8")), **kw)

    @property
    def name(self) -> str:
        return self.tree.get("name", "symphony")

    # ------------------------------------------------------------ introspection
    def tickers(self) -> set[str]:
        out = set()

        def walk(n):
            if n.get("step") == "asset":
                out.add(n["ticker"])
            for k in ("lhs-val", "rhs-val"):
                if n.get("step") == "if-child" and not n.get("is-else-condition?"):
                    if k == "rhs-val" and n.get("rhs-fixed-value?"):
                        continue
                    if n.get(k):
                        out.add(n[k])
            for c in (n.get("children") or []):
                walk(c)

        walk(self.tree)
        return out

    def if_nodes(self, active_only: bool = True) -> list[dict]:
        """Reachable `if` nodes (respecting branches forced in overrides)."""
        out = []

        def walk(n):
            if n.get("step") == "if":
                f = self.overrides.get(n.get("id"), {}).get("force")
                if active_only and f is not None:
                    walk((n.get("children") or [])[f])
                    return
                out.append(n)
            for c in (n.get("children") or []):
                walk(c)

        walk(self.tree)
        return out

    def describe_if(self, n: dict) -> str:
        c = (n.get("children") or [])[0]
        lhs = f"{c.get('lhs-fn')}({c.get('lhs-val')},{c.get('lhs-window-days') or ''})"
        rhs = c.get("rhs-val") if c.get("rhs-fixed-value?") else             f"{c.get('rhs-fn')}({c.get('rhs-val')},{c.get('rhs-window-days') or ''})"
        return f"{lhs} {c.get('comparator')} {rhs}"

    def conditions(self) -> list[dict]:
        """List of all conditions (to generate parameter variations)."""
        out = []

        def walk(n):
            if n.get("step") == "if-child" and not n.get("is-else-condition?"):
                out.append(n)
            for c in (n.get("children") or []):
                walk(c)

        walk(self.tree)
        return out

    # ------------------------------------------------------------ evaluation
    def _get(self, node, key):
        return self.overrides.get(node.get("id"), {}).get(key, node.get(key))

    def _series(self, fn, ticker, window):
        key = (fn, ticker, window)
        if key not in self._cache:
            self._cache[key] = _fn(fn, self.prices[ticker], window)
        return self._cache[key]

    def _cond(self, n) -> pd.Series:
        lhs = self._series(self._get(n, "lhs-fn"), self._get(n, "lhs-val"), self._get(n, "lhs-window-days")
                           or _window(n, "lhs"))
        if self._get(n, "rhs-fixed-value?"):
            rhs = float(self._get(n, "rhs-val"))
        else:
            rhs = self._series(self._get(n, "rhs-fn"), self._get(n, "rhs-val"),
                               self._get(n, "rhs-window-days") or _window(n, "rhs"))
        return COMPARATORS[self._get(n, "comparator")](lhs, rhs).fillna(False)

    def _zero(self):
        return pd.DataFrame(index=self.prices.index, dtype=float)

    @staticmethod
    def _add(a: pd.DataFrame, b: pd.DataFrame) -> pd.DataFrame:
        return a.add(b, fill_value=0.0)

    def _equal(self, kids):
        out = self._zero()
        if not kids:
            return out
        for k in kids:
            out = self._add(out, self._eval(k) / len(kids))
        return out

    def _eval(self, n) -> pd.DataFrame:
        step = n["step"]
        if step == "asset":
            return pd.DataFrame({n["ticker"]: 1.0}, index=self.prices.index)
        if step in ("root", "group", "wt-cash-equal", "if-child"):
            return self._equal((n.get("children") or []))
        if step == "wt-cash-specified":
            out = self._zero()
            for k in (n.get("children") or []):
                w = float(k["weight"]["num"]) / float(k["weight"]["den"])
                out = self._add(out, self._eval(k) * w)
            return out
        if step == "if":
            force = self.overrides.get(n.get("id"), {}).get("force")
            if force is not None:  # ablation: always uses the `force` branch (0 = first, -1 = else)
                return self._eval((n.get("children") or [])[force])
            out, remaining = self._zero(), pd.Series(True, index=self.prices.index)
            for ch in (n.get("children") or []):
                take = remaining if ch.get("is-else-condition?") else remaining & self._cond(ch)
                out = self._add(out, self._eval(ch).mul(take.astype(float), axis=0))
                remaining = remaining & ~take
            return out
        if step == "filter":
            kids = (n.get("children") or [])
            fn = self._get(n, "sort-by-fn")
            win = (n.get("sort-by-fn-params") or {}).get("window") or n.get("sort-by-window-days")
            vals = pd.DataFrame({i: self._kid_series(k, fn, win) for i, k in enumerate(kids)})
            sel_n = int(self._get(n, "select-n"))
            asc = self._get(n, "select-fn") == "bottom"
            rank = vals.rank(axis=1, ascending=asc, method="first")
            chosen = ((rank <= sel_n) & vals.notna()).astype(float)
            chosen = chosen.div(chosen.sum(axis=1).replace(0, np.nan), axis=0).fillna(0.0)
            out = self._zero()
            for i, k in enumerate(kids):
                out = self._add(out, self._kid_weights(k).mul(chosen[i], axis=0))
            return out
        if step == "wt-inverse-vol":
            kids = (n.get("children") or [])
            win = int(n.get("window-days") or 20)
            inv = pd.DataFrame({i: 1 / self._kid_equity(k).pct_change().rolling(win).std()
                                for i, k in enumerate(kids)})
            inv = inv.replace([np.inf, -np.inf], np.nan)
            wk = inv.div(inv.sum(axis=1), axis=0).fillna(0.0)
            out = self._zero()
            for i, k in enumerate(kids):
                out = self._add(out, self._kid_weights(k).mul(wk[i], axis=0))
            return out
        raise NotImplementedError(f"Composer node not supported: {step}")

    # ---- children of filter / inverse-vol: direct asset or group (synthetic group curve)
    def _kid_weights(self, k) -> pd.DataFrame:
        key = ("w", id(k))
        if key not in self._cache:
            self._cache[key] = self._eval(k)
        return self._cache[key]

    def _kid_equity(self, k) -> pd.Series:
        if k.get("step") == "asset":
            return self.prices[k["ticker"]]
        key = ("eq", id(k))
        if key not in self._cache:
            w = self._kid_weights(k)
            cols = [c for c in w.columns if c in self.prices]
            r = self.prices[cols].pct_change().fillna(0.0)
            pr = (w[cols].shift(1).fillna(0.0) * r).sum(axis=1)
            self._cache[key] = (1 + pr).cumprod()
        return self._cache[key]

    def _kid_series(self, k, fn, win) -> pd.Series:
        if k.get("step") == "asset":
            return self._series(fn, k["ticker"], win)
        key = ("fn", id(k), fn, win)
        if key not in self._cache:
            self._cache[key] = _fn(fn, self._kid_equity(k), win)
        return self._cache[key]

    def weights(self, prices: pd.DataFrame) -> pd.DataFrame:
        missing = self.tickers() - set(prices.columns)
        if missing:
            raise KeyError(f"missing prices for {missing}")
        self.prices, self._cache = prices, {}
        w = self._eval(self.tree).fillna(0.0)
        freq = _PERIODS.get(self.tree.get("rebalance"))
        if freq:  # periodic symphonies only recompute on the 1st trading day of each period
            per = w.index.to_period(freq)
            first = pd.Series(per, index=w.index) != pd.Series(per, index=w.index).shift()
            w = w.where(first, np.nan).ffill().fillna(0.0)
        return w

    # ------------------------------------------------------------ rebalancing rule
    def corridor(self) -> float | None:
        """Band of `rebalance: none` (rebalance-corridor-width), or None."""
        c = self.tree.get("rebalance-corridor-width")
        return float(c) if self.tree.get("rebalance") == "none" and c not in (None, "", 0) else None

    def schedule(self, index: pd.DatetimeIndex) -> pd.DatetimeIndex | None:
        """Rebalance days of a periodic symphony (1st trading day of each period), or None."""
        freq = _PERIODS.get(self.tree.get("rebalance"))
        if not freq:
            return None
        per = pd.Series(index.to_period(freq), index=index)
        return index[(per != per.shift()).to_numpy()]

    def sim_kwargs(self, exec: str, index: pd.DatetimeIndex | None = None) -> dict:
        """Arguments of `tbt.sim.simulate` that reproduce the symphony's rebalancing rule.

        - `none` + band: only rebalances when some held weight moves away from the target by more than the band
          (never just because the target changed a little). Applies to both execution modes.
        - periodic: rebalances on the 1st trading day of each period, even with an unchanged target.
        - daily: at the close, 1% band (equivalent to rebalancing every day); at the open (manual), only when
          the target changes by more than `min_change`, so the portfolio does not turn over needlessly."""
        cor = self.corridor()
        if cor is not None:
            return {"rebalance": "threshold", "threshold": cor, "min_change": 10.0}
        if index is not None and self.schedule(index) is not None:
            return {"rebalance": "on_change", "min_change": 1e-9, "schedule": self.schedule(index)}
        if exec == "close":
            return {"rebalance": "threshold", "threshold": 0.01, "min_change": 1e-9}
        return {"rebalance": "on_change"}


def composer_backtest_frames(path: str | Path) -> tuple[pd.Series, pd.DataFrame]:
    """Reads the response of the Composer backtest endpoint -> (equity, weights)."""
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    to_dt = lambda k: pd.Timestamp("1970-01-01") + pd.Timedelta(days=int(k))  # noqa: E731
    cap = next(iter(d["dvm_capital"].values()))
    eq = pd.Series({to_dt(k): v for k, v in cap.items()}).sort_index()
    w = pd.DataFrame({t: {to_dt(k): v for k, v in s.items()} for t, s in d["tdvm_weights"].items()}).sort_index()
    return eq, w.reindex(eq.index).fillna(0.0)


# ---------------------------------------------------------------- download (public API, cached)
API = "https://backtest-api.composer.trade/api"
CACHE_DIR = Path(__file__).resolve().parent.parent / "data" / "composer"


def _http(url: str, body: dict | None = None, timeout: int = 180):
    import urllib.request

    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method="POST" if body is not None else "GET",
                                 headers={"content-type": "application/json", "user-agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def fetch_score(sid: str, refresh: bool = False) -> dict:
    p = CACHE_DIR / f"{sid}_symphony.json"
    if refresh or not p.exists():
        p.write_text(json.dumps(_http(f"{API}/v1/public/symphonies/{sid}/score?score_version=v1")), encoding="utf-8")
    return json.loads(p.read_text(encoding="utf-8"))


def fetch_backtest(sid: str, end: str, start: str = "2007-01-01", refresh: bool = False) -> Path:
    p = CACHE_DIR / f"{sid}_backtest.json"
    if refresh or not p.exists():
        body = {"capital": 10000, "apply_reg_fee": True, "apply_taf_fee": True, "slippage_percent": 0.0005,
                "start_date": start, "end_date": end, "broker": "alpaca", "benchmark_tickers": ["SPY"]}
        p.write_text(json.dumps(_http(f"{API}/v2/public/symphonies/{sid}/backtest", body)), encoding="utf-8")
    return p


def scan_nodes(tree: dict) -> tuple[set, set]:
    """(node types, functions) used in the tree, to check support."""
    steps, fns = set(), set()

    def walk(n):
        steps.add(n.get("step"))
        for k in ("lhs-fn", "rhs-fn", "sort-by-fn"):
            if n.get(k) and not (k == "rhs-fn" and n.get("rhs-fixed-value?")):
                fns.add(n[k])
        if n.get("step") == "filter" and any(c.get("step") != "asset" for c in (n.get("children") or [])):
            steps.add("filter-on-groups")
        if n.get("step") == "wt-inverse-vol" and any(c.get("step") != "asset" for c in (n.get("children") or [])):
            steps.add("inverse-vol-on-groups")
        for c in (n.get("children") or []):
            walk(c)

    walk(tree)
    return steps, fns


def describe(tree: dict) -> str:
    """Tree as readable text (for manual execution)."""
    lines = []

    def cond(c):
        lhs = f"{c.get('lhs-fn')}({c.get('lhs-val')}{',' + str(c.get('lhs-window-days')) if c.get('lhs-window-days') else ''})"
        if c.get("rhs-fixed-value?"):
            rhs = c.get("rhs-val")
        else:
            rhs = f"{c.get('rhs-fn')}({c.get('rhs-val')}{',' + str(c.get('rhs-window-days')) if c.get('rhs-window-days') else ''})"
        return f"{lhs} {c.get('comparator')} {rhs}"

    def walk(n, d=0):
        p, s = "  " * d, n.get("step")
        if s == "asset":
            lines.append(p + "-> " + n["ticker"])
            return
        if s == "if-child":
            lines.append(p + ("ELSE" if n.get("is-else-condition?") else "IF " + cond(n)))
        elif s == "filter":
            win = (n.get("sort-by-fn-params") or {}).get("window") or n.get("sort-by-window-days")
            lines.append(p + f"FILTER {n.get('select-fn')} {n.get('select-n')} by {n.get('sort-by-fn')}({win})")
        elif s in ("wt-cash-specified", "wt-inverse-vol"):
            lines.append(p + f"[{s}]")
        elif s in ("root", "group"):
            lines.append(p + f"[{n.get('name')}] rebalance={n.get('rebalance')}")
        elif s == "wt-cash-equal" and len((n.get("children") or [])) > 1:
            lines.append(p + "[equal weight among:]")
        nd = d + (0 if s in ("if", "wt-cash-equal") and len((n.get("children") or [])) <= 1 or s == "if" else 1)
        for c in (n.get("children") or []):
            walk(c, nd)

    walk(tree)
    return "\n".join(lines)
