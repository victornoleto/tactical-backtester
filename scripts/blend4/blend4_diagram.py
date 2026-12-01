"""Generates the diagrams of the daily Blend 4 algorithm (output/blend4/diagram/*.html).

  uv run python -m scripts.blend4.blend4_diagram

Overview: the day's cycle (indicators -> 4 rules -> sum -> 5 p.p. band -> orders).
Rules: the 4 trees rewritten as lists in which the first true condition decides
(checked against the Composer interpreter: 0 divergent days in 2008-2026).
"""
from html import escape
from pathlib import Path

OUT = Path("output/blend4/diagram")
PAPER, INK, MUTED, SOFT, ACCENT, RULE = "#f5f5f5", "#2d3142", "#4f5d75", "#5a6580", "#bf4520", "#bfc0c0"
TINT = "rgba(191,69,32,0.08)"
SANS, MONO, SERIF = ("Geist, Ubuntu, 'DejaVu Sans', sans-serif", "'Geist Mono', 'Ubuntu Mono', 'DejaVu Sans Mono', monospace",
                     "'Instrument Serif', 'Noto Serif', serif")
ITALIC = 'font-style="italic" '
FONTS = ("https://fonts.googleapis.com/css2?family=Instrument+Serif:ital@0;1&family=Geist:wght@400;500;600"
         "&family=Geist+Mono:wght@400;500;600&display=swap")


def e(s):
    return escape(str(s))


def elbow(pts, r=8, color=MUTED, marker="arrow", dash=None):
    """Orthogonal path with rounded corners (r) through the points."""
    d = f"M{pts[0][0]},{pts[0][1]}"
    for i in range(1, len(pts) - 1):
        (x0, y0), (x1, y1), (x2, y2) = pts[i - 1], pts[i], pts[i + 1]
        sx = (x1 > x0) - (x1 < x0); sy = (y1 > y0) - (y1 < y0)
        tx = (x2 > x1) - (x2 < x1); ty = (y2 > y1) - (y2 < y1)
        d += f" L{x1 - sx * r},{y1 - sy * r} Q{x1},{y1} {x1 + tx * r},{y1 + ty * r}"
    d += f" L{pts[-1][0]},{pts[-1][1]}"
    da = f' stroke-dasharray="{dash}"' if dash else ""
    return f'<path d="{d}" fill="none" stroke="{color}" stroke-width="1.4"{da} marker-end="url(#{marker})"/>'


def label(x, y, text, color=MUTED, w=None):
    w = w or len(text) * 7.2 + 12
    return (f'<rect x="{x - w / 2}" y="{y - 9}" width="{w}" height="18" fill="{PAPER}"/>'
            f'<text x="{x}" y="{y + 4}" text-anchor="middle" font-family="{MONO}" font-size="11" '
            f'font-weight="500" letter-spacing="0.08em" fill="{color}">{e(text)}</text>')


def box(x, y, w, h, tag, name, subs=(), kind="step"):
    stroke, fill, dash, sw = INK, PAPER, "", 1.2
    if kind == "focal":
        stroke, fill, sw = ACCENT, TINT, 1.6
    if kind == "optional":
        stroke, dash = MUTED, ' stroke-dasharray="5,4"'
    out = [f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="{PAPER}"/>',
           f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"{dash}/>']
    cx, ty = x + w / 2, y + 20
    if tag:
        out.append(f'<text x="{cx}" y="{ty}" text-anchor="middle" font-family="{MONO}" font-size="10" '
                   f'font-weight="500" letter-spacing="0.12em" fill="{ACCENT if kind == "focal" else SOFT}">{e(tag)}</text>')
        ty += 20
    out.append(f'<text x="{cx}" y="{ty}" text-anchor="middle" font-family="{SANS}" font-size="14" '
               f'font-weight="600" fill="{INK}">{e(name)}</text>')
    for i, s in enumerate(subs):
        out.append(f'<text x="{cx}" y="{ty + 18 + 15 * i}" text-anchor="middle" font-family="{MONO}" '
                   f'font-size="11" fill="{SOFT}">{e(s)}</text>')
    return "\n".join(out)


def callout(x, y, lines):
    return "\n".join(f'<text x="{x}" y="{y + 20 * i}" font-family="{SERIF}" font-style="italic" '
                     f'font-size="17" fill="{MUTED}">{e(t)}</text>' for i, t in enumerate(lines))


def page(slug, eyebrow, h1, title, desc, w, h, body):
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{e(title)}</title>
<link href="{FONTS}" rel="stylesheet">
<style>
*,*::before,*::after{{box-sizing:border-box;margin:0;padding:0}}
body{{font-family:'Geist',system-ui,sans-serif;background:{PAPER};color:{INK};padding:2rem 1rem;display:flex;justify-content:center}}
.frame{{max-width:{w + 40}px;width:100%}}
.diagram-container{{width:100%;overflow-x:auto}}
.eyebrow{{font-family:'Geist Mono',monospace;font-size:.66rem;font-weight:500;letter-spacing:.18em;text-transform:uppercase;color:{MUTED};margin-bottom:.5rem}}
h1{{font-family:'Instrument Serif',serif;font-size:2rem;font-weight:400;letter-spacing:-.02em;line-height:1.15;margin-bottom:1.25rem}}
svg{{width:100%;min-width:{w}px;display:block}}
@media print{{.diagram-container{{overflow-x:visible}}svg{{min-width:0}}}}
</style>
</head>
<body><div class="frame">
<p class="eyebrow">{e(eyebrow)}</p>
<h1>{e(h1)}</h1>
<div class="diagram-container">
<svg viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg" role="img" aria-labelledby="{slug}-title {slug}-desc">
<title id="{slug}-title">{e(title)}</title>
<desc id="{slug}-desc">{e(desc)}</desc>
<defs>
<marker id="arrow" markerWidth="8" markerHeight="6" refX="7" refY="3" orient="auto"><polygon points="0 0, 8 3, 0 6" fill="{MUTED}"/></marker>
<marker id="arrow-accent" markerWidth="8" markerHeight="6" refX="7" refY="3" orient="auto"><polygon points="0 0, 8 3, 0 6" fill="{ACCENT}"/></marker>
</defs>
<rect width="100%" height="100%" fill="{PAPER}"/>
{body}
</svg>
</div></div></body></html>
"""


def legend(y, items, w):
    out = [f'<line x1="24" y1="{y - 20}" x2="{w - 24}" y2="{y - 20}" stroke="{RULE}" stroke-width="1"/>']
    x = 24
    for shape, text in items:
        out.append(shape(x, y))
        out.append(f'<text x="{x + 34}" y="{y + 4}" font-family="{MONO}" font-size="11" fill="{SOFT}">{e(text)}</text>')
        x += 34 + len(text) * 6.8 + 28
    return "\n".join(out)


LEG_STEP = lambda x, y: f'<rect x="{x}" y="{y - 8}" width="24" height="16" rx="3" fill="{PAPER}" stroke="{INK}" stroke-width="1.2"/>'
LEG_DEC = lambda x, y: f'<polygon points="{x + 12},{y - 9} {x + 24},{y} {x + 12},{y + 9} {x},{y}" fill="{PAPER}" stroke="{INK}" stroke-width="1.2"/>'
LEG_FOCAL = lambda x, y: f'<rect x="{x}" y="{y - 8}" width="24" height="16" rx="3" fill="{TINT}" stroke="{ACCENT}" stroke-width="2.4"/>'
LEG_OPT = lambda x, y: f'<rect x="{x}" y="{y - 8}" width="24" height="16" rx="3" fill="{PAPER}" stroke="{MUTED}" stroke-width="1.2" stroke-dasharray="4,3"/>'


def overview(lev=False):
    W, H = 960, 760
    b = []
    # arrows first
    for pts in ([(340, 96), (340, 116), (138, 116), (138, 152)], [(440, 96), (440, 132), (366, 132), (366, 152)],
                [(520, 96), (520, 132), (594, 132), (594, 152)], [(620, 96), (620, 116), (822, 116), (822, 152)],
                [(138, 248), (138, 268), (340, 268), (340, 304)], [(366, 248), (366, 284), (440, 284), (440, 304)],
                [(594, 248), (594, 284), (520, 284), (520, 304)], [(822, 248), (822, 268), (620, 268), (620, 304)],
                [(480, 376), (480, 400)], [(480, 528), (480, 584)]):
        b.append(elbow(pts))
    b.append(elbow([(630, 464), (704, 464)], color=ACCENT, marker="arrow-accent"))
    if not lev:
        b.append(elbow([(814, 568), (814, 508)], dash="5,4"))
    b.append(label(667, 448, "YES", ACCENT, 40))
    b.append(label(512, 556, "NO", MUTED, 40))
    # nodes
    b.append(box(280, 24, 400, 72, "16:00 ET · CLOSE", "Computes the indicators",
                 ["SMA, RSI and Vol of SPY, QQQ, BND, IEF and TLT"]))
    rules = [("RULE 1 · 25%", "Simple S&P 500", "QQQ or SHY", "~4 switches/year"),
             ("RULE 2 · 25%", "Pop Bot", "QLD or BIL", "~29 switches/year"),
             ("RULE 3 · 25%", "Beat The Market V2", "QQQ or SHY", "~15 switches/year"),
             ("RULE 4 · 25%", "QLD For The Long Term", "QQQ QLD SPY PSQ SHY", "~17 switches/year")]
    for (tag, name, a, t), x in zip(rules, (36, 264, 492, 720)):
        b.append(box(x, 152, 204, 96, tag, name, [lev_text(a, lev), t]))
    b.append(box(280, 304, 400, 72, "EACH RULE PICKS 1 ASSET", "Sums the targets by asset",
                 [lev_text("e.g.: 3× QQQ + 1× BIL = 75% QQQ + 25% BIL", lev)]))
    b.append(f'<polygon points="480,400 630,464 480,528 330,464" fill="{PAPER}" stroke="{INK}" stroke-width="1.2"/>')
    for i, t in enumerate(("Did any asset change", "by more than 5 p.p.?")):
        b.append(f'<text x="480" y="{454 + 18 * i}" text-anchor="middle" font-family="{SANS}" font-size="14" '
                 f'font-weight="600" fill="{INK}">{t}</text>')
    b.append(f'<text x="480" y="{493}" text-anchor="middle" font-family="{MONO}" font-size="10.5" '
             f'fill="{SOFT}">vs. target already executed</text>')
    b.append(box(704, 420, 220, 88, "NEXT OPEN", "Sends the orders",
                 ["sells and buys up to the target", "~53 days per year"], kind="focal"))
    b.append(box(360, 584, 240, 64, "NO ORDER", "Keeps the portfolio", ["weights drift with the price"]))
    if not lev:
      b.append(box(704, 568, 220, 100, "LEVERAGED ONLY", "Swaps the asset bought",
                 ["QQQ→QLD · QLD→TQQQ", "SPY→SSO · the rest unchanged"], kind="optional"))
    b.append(callout(36, 444, [lev_text("If one rule leaves QQQ and", lev), "another enters, the orders", "cancel out: no order."]))
    leg = [(LEG_STEP, "step"), (LEG_DEC, "decision"), (LEG_FOCAL, "market action (thick border)")]
    if lev:
        b.append(callout(36, 604, ["Signals come from SPY, QQQ, BND, IEF and TLT;", "orders are in QLD, TQQQ and SSO."]))
    else:
        b.append(callout(36, 604, ["Signals always come from the", "original assets, also in the leveraged one."]))
        leg.append((LEG_OPT, "leveraged version only (dashed)"))
    b.append(legend(724, leg, W))
    nome = "Leveraged Blend 4" if lev else "Blend 4"
    return page("leveraged-blend4-overview" if lev else "blend4-overview", f"Flowchart · {nome}",
                f"{nome}: what to do every day after the close", f"{nome}: daily cycle", "Every close, four rules each pick one asset, the targets are "
                "summed at 25% per rule, and there is an order at the next open only if some asset changes by more than 5 points.",
                W, H, "\n".join(b))


# --------------------------------------------------------------- rules in detail
RULES = [
    ("RULE 1", "Simple S&P 500", "QQQ 94% of the time", [
        (["UP"], "QQQ"), (["RSI10(QQQ) < 30"], "QQQ"), (["SPY > SMA31(SPY)"], "QQQ"), (["else"], "SHY")]),
    ("RULE 2", "Pop Bot", "QLD 28% · BIL 72%", [
        (["RSI20(BND) ≤", "RSI20(SPY)"], "BIL"), (["RSI60(SPY) > 50"], "QLD"),
        (["RSI200(IEF) <", "RSI200(TLT)"], "QLD"), (["else"], "BIL")]),
    ("RULE 3", "Beat The Market V2", "QQQ 77% of the time", [
        (["UP and one of these:", "RSI10(QQQ) > 80", "RSI60(QQQ) > 60", "Vol7(QQQ) > 3%"], "SHY"), (["UP"], "QQQ"),
        (["RSI10(QQQ) < 30", "and RSI2(QQQ) < 30"], "QQQ"), (["RSI10(QQQ) < 30"], "SHY"),
        (["SPY > SMA31(SPY)"], "QQQ"), (["else"], "SHY")]),
    ("RULE 4", "QLD For The Long Term", "QQQ 88% of the time", [
        (["SPY > SMA200(SPY)", "and RSI10(QQQ) > 81"], "PSQ"), (["SPY > SMA200(SPY)"], "QQQ"),
        (["RSI10(QQQ) < 30"], "QLD"), (["RSI10(SPY) < 30"], "SPY"),
        (["QQQ < SMA20(QQQ)", "(higher RSI10)"], "PSQ|SHY"), (["else"], "QQQ")]),
]
LEV = {"QQQ": "QLD", "QLD": "TQQQ", "SPY": "SSO"}  # same signals, one step up in leverage


def lev_text(t, lev):
    """Swaps the assets bought (never the conditions) in the leveraged version."""
    if not lev:
        return t
    import re
    return re.sub(r"\b(QQQ|QLD|SPY)\b", lambda m: LEV[m.group(1)], t)


STOCK, SAFE, SHORT = {"QQQ", "QLD", "SPY", "TQQQ", "SSO"}, {"SHY", "BIL"}, {"PSQ"}


def chip(x, y, h, asset):
    w = 56
    parts = asset.split("|")
    if parts[0] in SAFE:
        style = f'stroke="{MUTED}" stroke-width="1.2" stroke-dasharray="4,3"'
    elif parts[0] in SHORT:
        style = f'stroke="{INK}" stroke-width="1.2"'
    else:
        style = f'stroke="{INK}" stroke-width="2"'
    out = [f'<rect x="{x}" y="{y + h / 2 - 14 * len(parts)}" width="{w}" height="{28 * len(parts)}" rx="4" fill="{PAPER}" {style}/>']
    for i, p in enumerate(parts):
        mark = " ▼" if p in SHORT else ""
        yy = y + h / 2 - 14 * len(parts) + 18 + 28 * i
        txt = p + mark if len(parts) == 1 else ("or " if i else "") + p + mark
        out.append(f'<text x="{x + w / 2}" y="{yy}" text-anchor="middle" font-family="{SANS}" font-size="13" '
                   f'font-weight="600" fill="{INK}">{e(txt)}</text>')
    return "\n".join(out)


def rules_detail(lev=False):
    W, H = 960, 720
    b = []
    # definitions strip (UP highlighted: appears in rules 1 and 3)
    b.append(f'<rect x="24" y="16" width="300" height="60" rx="6" fill="{TINT}" stroke="{ACCENT}" stroke-width="1.6"/>')
    b.append(f'<text x="40" y="40" font-family="{MONO}" font-size="10" letter-spacing="0.12em" fill="{ACCENT}">DEFINITION USED IN RULES 1 AND 3</text>')
    b.append(f'<text x="40" y="62" font-family="{SANS}" font-size="15" font-weight="600" fill="{INK}">UP = SMA21(SPY) &gt; SMA210(SPY)</text>')
    defs = ["SMAn: simple average of the last n closes", "RSIn: n-day relative strength index (Wilder)",
            "Vol7: standard deviation of 7-day returns, in %"]
    for i, t in enumerate(defs):
        b.append(f'<text x="348" y="{36 + 17 * i}" font-family="{MONO}" font-size="11" fill="{SOFT}">{e(t)}</text>')
    b.append(callout(24, 112, ["In each column, read top to bottom: the first true condition decides the rule's asset."]))
    colw, gap, x0, top = 216, 16, 24, 136
    bottom = 0
    for c, (tag, name, share, rows) in enumerate(RULES):
        x = x0 + c * (colw + gap)
        b.append(box(x, top, colw, 64, f"{tag} · 25%", name, [lev_text(share, lev)]))
        y = top + 64 + 12
        for i, (cond, asset) in enumerate(rows):
            h = max(40, 20 + 15 * len(cond), 28 * len(asset.split("|")) + 12)
            last = cond == ["else"]
            b.append(f'<rect x="{x}" y="{y}" width="{colw}" height="{h}" rx="4" fill="{PAPER}" stroke="{RULE}" stroke-width="1"/>')
            b.append(f'<text x="{x + 12}" y="{y + 18}" font-family="{MONO}" font-size="11" font-weight="600" fill="{SOFT}">{i + 1}</text>')
            ty = y + h / 2 - 15 * (len(cond) - 1) / 2 + 4
            for j, t in enumerate(cond):
                b.append(f'<text x="{x + 30}" y="{ty + 15 * j}" font-family="{SANS if last else MONO}" '
                         f'font-size="{13 if last else 11}" {ITALIC if last else ""}fill="{INK}">{e(t)}</text>')
            b.append(chip(x + colw - 66, y, h, lev_text(asset, lev)))
            y += h + 8
        bottom = max(bottom, y)
    y = bottom + 12
    b.append(box(24, y, 912, 64, "AFTER THE 4 COLUMNS", "Target = 25% in each rule's asset, summed by asset",
                 ["trades at the next open only if some asset changed by more than 5 p.p. · " +
                  ("conditions always on the original assets" if lev else "leveraged: QQQ→QLD, QLD→TQQQ, SPY→SSO")]))
    ly = y + 64 + 44
    b.append(legend(ly, [(lambda x, y: f'<rect x="{x}" y="{y - 8}" width="24" height="16" rx="3" fill="{PAPER}" stroke="{INK}" stroke-width="2"/>', "equities (thick border)"),
                         (lambda x, y: f'<rect x="{x}" y="{y - 8}" width="24" height="16" rx="3" fill="{PAPER}" stroke="{MUTED}" stroke-width="1.2" stroke-dasharray="4,3"/>', "bonds/cash (dashed)"),
                         (lambda x, y: f'<text x="{x + 12}" y="{y + 5}" text-anchor="middle" font-family="{SANS}" font-size="13" fill="{INK}">▼</text>', "PSQ: bet on the decline")], W))
    H = ly + 28
    nome = "Leveraged Blend 4" if lev else "Blend 4"
    return page("leveraged-blend4-rules" if lev else "blend4-rules", f"Rules in detail · {nome}",
                f"{nome}: the four rules, in decision order", f"{nome}: the four rules", f"The four rules of {nome} written as ordered lists of conditions, "
                "where the first true condition defines each rule's asset.", W, H, "\n".join(b))


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "blend4_overview.html").write_text(overview(), encoding="utf-8")
    (OUT / "blend4_rules.html").write_text(rules_detail(), encoding="utf-8")
    (OUT / "leveraged_blend4_overview.html").write_text(overview(lev=True), encoding="utf-8")
    (OUT / "leveraged_blend4_rules.html").write_text(rules_detail(lev=True), encoding="utf-8")
    print("ok:", *sorted(p.name for p in OUT.glob("*.html")))
