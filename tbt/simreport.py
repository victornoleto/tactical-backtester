"""Tables and HTML report for simulator results (pre-tax × after tax)."""
from __future__ import annotations

import html as _html

import pandas as pd

from tbt.metrics import annual_returns
from tbt.report import save_report

COLS = [
    ("cagr", "gross", "CAGR", "pct"), ("cagr_liq", "net", "CAGR after tax (liquidated)", "pct"),
    ("cagr", "net", "CAGR after tax (curve)", "pct"),
    ("sharpe", "gross", "Sharpe", "f2"), ("sharpe", "net", "Sharpe after tax", "f2"),
    ("sortino", "gross", "Sortino", "f2"), ("sortino", "net", "Sortino after tax", "f2"),
    ("max_dd", "gross", "Max DD", "pct"), ("max_dd", "net", "Max DD after tax", "pct"),
    ("calmar", "net", "Calmar after tax", "f2"), ("worst_year", "net", "Worst year after tax", "pct"),
    ("rotations_yr", "gross", "Turns/year", "f1"), ("orders_yr", "gross", "Orders/year", "f1"),
]


def sim_table(sims, raw: bool = False) -> pd.DataFrame:
    rows = {}
    for s in sims:
        g, n = s.stats("gross"), s.stats("net")
        rows[s.name] = {label: (g if which == "gross" else n)[key] for key, which, label, _ in COLS}
    df = pd.DataFrame(rows).T
    if raw:
        return df
    out = df.copy().astype(object)
    for _, _, label, f in COLS:
        out[label] = df[label].map(lambda v: "" if pd.isna(v) else
                                   f"{v * 100:.1f}%" if f == "pct" else f"{v:.2f}" if f == "f2" else f"{v:.1f}")
    return out


def tax_table(sim) -> pd.DataFrame:
    t = sim.net.taxes.copy()
    ann_g = annual_returns(sim.gross.equity)
    ann_n = annual_returns(sim.net.equity)
    t["ret_pretax"] = t["year"].map(ann_g)
    t["ret_after_tax"] = t["year"].map(ann_n)
    out = pd.DataFrame({
        "year": t["year"].astype(int),
        "realized result (USD)": t["realized"].map(lambda v: f"{v:,.0f}"),
        "15% tax (USD)": t["tax"].map(lambda v: f"{v:,.0f}"),
        "pre-tax return": t["ret_pretax"].map(lambda v: f"{v:.1%}" if pd.notna(v) else ""),
        "after-tax return": t["ret_after_tax"].map(lambda v: f"{v:.1%}" if pd.notna(v) else ""),
    })
    if "pending" in t:
        out["obs"] = t["pending"].map(lambda v: "tax due next year" if v is True else "")
    return out


def t_html(df: pd.DataFrame, index=True) -> str:
    return f'<div class="wrap">{df.to_html(classes="t", border=0, index=index)}</div>'


def save_sim_report(sims, path, title, extra_html: str = "", main: int = 0):
    """sims[main] is the main strategy; the others go into the charts and tables."""
    results = []
    for i, s in enumerate(sims):
        results.append(s.as_result("gross"))
        if i == main:
            results.append(s.as_result("net"))
    results.insert(0, results.pop(main))
    head = "<h2>Pre-tax × after tax (15% on the annual net profit)</h2>" + t_html(sim_table(sims))
    head += ("<p class='sub'>CAGR after tax (liquidated) = selling everything on the last day and paying the pending tax and the tax on the "
             "not-yet-realized gain. It is the comparable number between the strategy and buy &amp; hold, which only pays tax "
             "on that final sale. The (curve) column is the curve with tax paid year by year, without that final settlement.</p>")
    m = sims[main]
    head += f"<h2>Tax by year: {_html.escape(m.name)}</h2>" + t_html(tax_table(m), index=False)
    led = m.net.ledger.tail(30).copy()
    for c in ("qty", "price", "value", "fee", "pnl"):
        led[c] = led[c].map(lambda v: "" if pd.isna(v) else f"{v:,.2f}")
    head += f"<h2>Latest orders (after-tax book): {_html.escape(m.name)}</h2>" + t_html(led, index=False)
    return save_report(results, path, title=title, extra_html=head + extra_html)
