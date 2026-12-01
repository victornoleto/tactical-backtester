"""Reports: comparison table, charts (matplotlib) and a self-contained HTML."""
from __future__ import annotations

import base64
import html
import io
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.ticker as mtick  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from tbt.metrics import PCT_KEYS, annual_returns, drawdown  # noqa: E402

# Validated categorical palette (fixed order, color follows the entity).
PALETTE = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948"]
INK, INK2, GRID, SURFACE = "#0b0b0b", "#52514e", "#e6e5e0", "#fcfcfb"

plt.rcParams.update({
    "figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "savefig.facecolor": SURFACE,
    "axes.edgecolor": GRID, "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8, "axes.spines.top": False,
    "axes.spines.right": False, "axes.titleweight": "bold", "axes.titlesize": 12,
    "axes.titlecolor": INK, "axes.titlelocation": "left", "font.size": 10, "legend.frameon": False,
    "lines.linewidth": 1.6,
})

SHOW = ["cagr", "vol", "sharpe", "sortino", "max_dd", "calmar", "ulcer", "upi", "longest_dd_days",
        "worst_year", "time_in_market", "avg_exposure", "trades_yr", "win_rate", "avg_trade", "end_value"]


def compare(results) -> pd.DataFrame:
    """Metrics table with one row per result."""
    return pd.DataFrame({r.name: r.stats() for r in results}).T


def fmt_table(df: pd.DataFrame, cols=SHOW) -> pd.DataFrame:
    df = df[[c for c in cols if c in df.columns]].copy()
    out = pd.DataFrame(index=df.index)
    for c in df.columns:
        if c in PCT_KEYS:
            out[c] = df[c].map(lambda v: "" if pd.isna(v) else f"{v * 100:.1f}%")
        elif c in ("end_value",):
            out[c] = df[c].map(lambda v: f"{v:,.0f}")
        elif c in ("longest_dd_days", "n_trades"):
            out[c] = df[c].map(lambda v: f"{int(v)}")
        else:
            out[c] = df[c].map(lambda v: "" if pd.isna(v) else f"{v:.2f}")
    return out


def _colors(n):
    return [PALETTE[i % len(PALETTE)] for i in range(n)]


def plot_equity(results, ax=None):
    ax = ax or plt.subplots(figsize=(11, 5))[1]
    for r, c in zip(results, _colors(len(results))):
        (r.equity / r.equity.iloc[0]).plot(ax=ax, color=c, label=r.name, lw=2 if r is results[0] else 1.3)
    ax.set_yscale("log")
    ax.yaxis.set_major_formatter(mtick.FuncFormatter(lambda v, _: f"{v:g}x"))
    ax.set_title("Growth of $1 (log scale)")
    ax.set_xlabel("")
    ax.legend(loc="upper left")
    return ax


def plot_drawdown(results, ax=None):
    ax = ax or plt.subplots(figsize=(11, 3.5))[1]
    for r, c in zip(results, _colors(len(results))):
        drawdown(r.equity).plot(ax=ax, color=c, label=r.name, lw=1.4 if r is results[0] else 1.0)
    ax.yaxis.set_major_formatter(mtick.PercentFormatter(1.0))
    ax.set_title("Drawdown")
    ax.set_xlabel("")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.1), ncol=min(3, len(results)))
    return ax


def plot_exposure(result, ax=None):
    ax = ax or plt.subplots(figsize=(11, 2.8))[1]
    ax.fill_between(result.exposure.index, result.exposure.to_numpy(), step="post", color=PALETTE[0], alpha=0.85, lw=0)
    ax.set_ylim(0, max(3.05, result.exposure.max() * 1.05))
    ax.set_yticks([0, 1, 2, 3])
    ax.yaxis.set_major_formatter(mtick.FuncFormatter(lambda v, _: f"{v:g}x"))
    ax.set_title(f"Leveraged exposure: {result.name}")
    return ax


def plot_annual(results, ax=None):
    ax = ax or plt.subplots(figsize=(11, 4))[1]
    ann = pd.DataFrame({r.name: annual_returns(r.equity) for r in results})
    n = len(results)
    width = 0.8 / n
    x = np.arange(len(ann))
    for i, (col, c) in enumerate(zip(ann.columns, _colors(n))):
        ax.bar(x + (i - (n - 1) / 2) * width, ann[col].to_numpy(), width * 0.9, color=c, label=col)
    ax.set_xticks(x[::2], ann.index[::2], rotation=90)
    ax.yaxis.set_major_formatter(mtick.PercentFormatter(1.0))
    ax.axhline(0, color=INK2, lw=0.8)
    ax.set_title("Annual returns")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.22), ncol=min(3, n))
    return ax


def plot_heatmap(df: pd.DataFrame, x: str, y: str, value: str, ax=None, fmt="{:.2f}"):
    """Robustness heatmap for two parameters (sequential single-hue scale)."""
    pv = df.pivot_table(index=y, columns=x, values=value, aggfunc="max").sort_index(ascending=False)
    ax = ax or plt.subplots(figsize=(1 + 0.8 * pv.shape[1], 1 + 0.5 * pv.shape[0]))[1]
    im = ax.imshow(pv.to_numpy(), cmap="Blues", aspect="auto")
    ax.set_xticks(range(pv.shape[1]), pv.columns)
    ax.set_yticks(range(pv.shape[0]), pv.index)
    ax.set_xlabel(x)
    ax.set_ylabel(y)
    ax.grid(False)
    vmax = np.nanmax(pv.to_numpy())
    vmin = np.nanmin(pv.to_numpy())
    for (i, j), v in np.ndenumerate(pv.to_numpy()):
        if not np.isnan(v):
            dark = (v - vmin) / ((vmax - vmin) or 1) > 0.6
            ax.text(j, i, fmt.format(v), ha="center", va="center", fontsize=8, color="white" if dark else INK)
    ax.set_title(value + (" (max over the other parameters)" if df.groupby([x, y]).size().max() > 1 else ""))
    plt.colorbar(im, ax=ax, fraction=0.04)
    return ax


def _png(fig) -> str:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=110, bbox_inches="tight")
    plt.close(fig)
    return base64.b64encode(buf.getvalue()).decode()


def save_report(results, path="output/report.html", title="Backtest", extra_html: str = "") -> Path:
    """Generates a self-contained HTML: metrics table + charts. results[0] is the main strategy."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    table = fmt_table(compare(results)).to_html(classes="t", border=0)
    imgs = []
    for fn, size in ((plot_equity, (11, 5)), (plot_drawdown, (11, 3.5)), (plot_annual, (11, 4))):
        fig, ax = plt.subplots(figsize=size)
        fn(results, ax)
        imgs.append(_png(fig))
    fig, ax = plt.subplots(figsize=(11, 2.6))
    plot_exposure(results[0], ax)
    imgs.insert(1, _png(fig))
    tr = results[0].trades.tail(15)
    tr_html = tr.assign(**{"return": tr["return"].map(lambda v: f"{v * 100:.1f}%")}).to_html(
        classes="t", border=0, index=False, float_format=lambda v: f"{v:.2f}")
    p = results[0].params
    params = html.escape(", ".join(f"{k}={v}" for k, v in p.items() if not callable(v)))
    doc = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{html.escape(title)}</title>
<style>
:root{{--bg:#fcfcfb;--ink:#0b0b0b;--ink2:#52514e;--line:#e6e5e0}}
body{{background:var(--bg);color:var(--ink);font:14px/1.45 system-ui,sans-serif;margin:0;padding:24px 16px;max-width:1200px;margin:auto}}
h1{{font-size:22px;margin:0 0 4px}} h2{{font-size:16px;margin:28px 0 8px}} .sub{{color:var(--ink2)}}
.wrap{{overflow-x:auto}} table.t{{border-collapse:collapse;font-variant-numeric:tabular-nums;font-size:13px}}
.t th,.t td{{padding:5px 10px;border-bottom:1px solid var(--line);text-align:right;white-space:nowrap}}
.t th{{color:var(--ink2);font-weight:600}} .t tbody tr:first-child{{font-weight:600}}
img{{max-width:100%;height:auto;display:block;margin:8px 0}}
</style></head><body>
<h1>{html.escape(title)}</h1>
<div class="sub">{results[0].equity.index[0].date()} → {results[0].equity.index[-1].date()} · {params}</div>
<h2>Metrics</h2><div class="wrap">{table}</div>
{"".join(f'<img src="data:image/png;base64,{i}">' for i in imgs)}
{extra_html}
<h2>Latest trades: {html.escape(results[0].name)}</h2><div class="wrap">{tr_html}</div>
</body></html>"""
    path.write_text(doc, encoding="utf-8")
    return path
