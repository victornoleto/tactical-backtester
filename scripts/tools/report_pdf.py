"""reports/01-full-study.md → reports/01-full-study.pdf in a phone-screen format (90 × 165 mm page, one column, large font).

    uv run python -m scripts.tools.report_pdf                       # reports/01-full-study.md → reports/01-full-study.pdf
    uv run python -m scripts.tools.report_pdf reports/00-summary.md reports/00-summary.pdf --compact   # no page break at each section

Uses markdown-it-py for the HTML and Chrome (or Edge) in headless mode to print. Wide tables are
shrunk to fit the page width (the PDF is vector: zoom in or rotate the phone to read them).
The PDF comes out with a clickable table of contents at the start and bookmarks (outline) per section.
"""
from __future__ import annotations

import html
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from markdown_it import MarkdownIt

BROWSERS = [r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
            "/usr/bin/google-chrome", "/usr/bin/google-chrome-stable", "/usr/bin/chromium", "/usr/bin/chromium-browser",
            "/snap/bin/chromium", "/opt/google/chrome/chrome", "/usr/bin/microsoft-edge"]

CSS = """
@page { size: 90mm 165mm; margin: 7mm 5mm 9mm 5mm;
        @bottom-center { content: counter(page) " / " counter(pages); font: 6.5pt "Segoe UI", sans-serif; color: #8a8985; } }
* { box-sizing: border-box; }
html { font-size: 10.5pt; }
body { width: 80mm; margin: 0; font-family: "Segoe UI", "Helvetica Neue", Arial, sans-serif; line-height: 1.5; color: #1b1b1b;
       hyphens: auto; overflow-wrap: break-word; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
h1 { font-size: 17pt; line-height: 1.2; margin: 0 0 4mm; hyphens: none; }
h2 { font-size: 14pt; line-height: 1.25; margin: 0 0 3mm; padding-top: 2mm; border-top: 1.2mm solid #2a78d6; break-before: page;
     hyphens: none; }
h3 { font-size: 12pt; line-height: 1.3; margin: 6mm 0 2mm; color: #12458a; hyphens: none; }
h4 { font-size: 10.5pt; line-height: 1.3; margin: 5mm 0 1.5mm; hyphens: none; }
h1, h2, h3, h4 { break-after: avoid; }
p { margin: 0 0 2.6mm; orphans: 2; widows: 2; }
ul, ol { margin: 0 0 2.6mm; padding-left: 4.6mm; }
li { margin-bottom: 1.3mm; }
li > ul, li > ol { margin-top: 1.3mm; margin-bottom: 0; }
li > p { margin-bottom: 1.3mm; }
strong { color: #000; }
a { color: #12458a; text-decoration: none; }
hr { border: 0; border-top: 0.3mm solid #d9d8d2; margin: 4mm 0; }
blockquote { margin: 0 0 2.6mm; padding: 1.5mm 2.5mm; border-left: 1mm solid #eda100; background: #fbf6e8; }
blockquote p:last-child { margin-bottom: 0; }
code { font-family: Consolas, "Cascadia Mono", monospace; font-size: 0.86em; background: #f1f0ec; padding: 0 0.8mm; border-radius: 0.6mm;
       overflow-wrap: anywhere; hyphens: none; }
pre { background: #f1f0ec; padding: 2mm; border-radius: 1mm; margin: 0 0 2.6mm; white-space: pre-wrap; overflow-wrap: anywhere;
      font-size: 6.6pt; line-height: 1.4; hyphens: none; }
pre code { background: none; padding: 0; font-size: inherit; }
img { display: block; width: 100%; max-width: 80mm; height: auto; margin: 1mm 0 3mm; break-inside: avoid; }
.tw { margin: 0 0 3mm; max-width: 80mm; overflow: hidden; }
table { border-collapse: collapse; font-size: 7.4pt; line-height: 1.28; width: 100%; hyphens: none; }
th, td { padding: 0.9mm 1mm; vertical-align: top; border-bottom: 0.2mm solid #e3e2dc; text-align: left; }
th { background: #eef3fa; border-bottom: 0.4mm solid #9bb8dd; font-weight: 600; vertical-align: bottom; }
tbody tr:nth-child(even) td { background: #f8f8f6; }
tr { break-inside: avoid; }
td code, th code { font-size: 0.92em; }
.zoomed { font-size: 6pt; color: #8a8985; margin: -2mm 0 3mm; text-align: right; }
.cover { font-size: 8.5pt; color: #52514e; margin-bottom: 4mm; }
nav { font-size: 9pt; line-height: 1.35; hyphens: none; }
nav .t { font-size: 12pt; font-weight: 700; margin: 5mm 0 2mm; color: #000; }
nav a { display: block; padding: 1.1mm 0; border-bottom: 0.2mm solid #eceBe6; color: #1b1b1b; }
nav a.l3 { padding-left: 4mm; font-size: 8.3pt; color: #52514e; }
"""

JS = """
window.addEventListener('load', function () {
  var W = document.body.clientWidth;
  document.querySelectorAll('table').forEach(function (t) {
    var rows = t.rows, n = 0, i, j;
    for (i = 0; i < rows.length; i++) n = Math.max(n, rows[i].cells.length);
    var len = new Array(n).fill(0), word = new Array(n).fill(0);
    for (i = 0; i < rows.length; i++) for (j = 0; j < rows[i].cells.length; j++) {
      var s = rows[i].cells[j].textContent.trim();
      len[j] = Math.max(len[j], s.length);
      s.split(/\\s+/).forEach(function (w) { word[j] = Math.max(word[j], w.length); });
    }
    var em = parseFloat(getComputedStyle(t).fontSize), ideal = 0;
    for (j = 0; j < n; j++) ideal += (Math.max(Math.min(len[j], 14), Math.min(word[j], 16), 3) * 0.54 + 0.75) * em;
    var z = 1;
    if (ideal > W) {
      z = W / ideal;
      t.style.width = ideal + 'px';
      t.style.zoom = z;
    }
    var real = t.getBoundingClientRect().width;                  // the browser may need more than estimated
    if (real > W + 0.5) {
      z = z * W / real * 0.995;
      t.style.zoom = z;
    }
    if (z < 1) {
      if (z < 0.72) {
        var d = document.createElement('div');
        d.className = 'zoomed';
        d.textContent = 'wide table: rotate the phone or zoom in';
        t.parentNode.after(d);
      }
    }
  });
});
"""


def slug(text: str, seen: dict) -> str:
    s = re.sub(r"[^\w]+", "-", text.lower(), flags=re.UNICODE).strip("-") or "sec"
    seen[s] = seen.get(s, 0) + 1
    return s if seen[s] == 1 else f"{s}-{seen[s]}"


def build_html(md_path: Path) -> str:
    text = md_path.read_text(encoding="utf-8")
    md = MarkdownIt("commonmark", {"html": True}).enable("table")
    tokens = md.parse(text)
    seen, toc, title = {}, [], md_path.stem
    for i, t in enumerate(tokens):
        if t.type == "heading_open":
            plain = "".join(c.content for c in tokens[i + 1].children if c.type in ("text", "code_inline"))
            sid = slug(plain, seen)
            t.attrSet("id", sid)
            if t.tag == "h1" and title == md_path.stem:
                title = plain
            elif t.tag in ("h2", "h3"):
                toc.append((t.tag, sid, plain))
    body = md.renderer.render(tokens, md.options, {})
    body = body.replace("<table>", '<div class="tw"><table>').replace("</table>", "</table></div>")
    nav = "".join(f'<a class="l{tag[1]}" href="#{sid}">{html.escape(txt)}</a>' for tag, sid, txt in toc)
    # table of contents right after the first block (title and opening paragraphs, up to the first <hr> or <h2>)
    m = re.search(r"<hr\s*/?>|<h2", body)
    cut = m.start() if m else 0
    body = body[:cut] + f'<nav><div class="t">Contents</div>{nav}</nav>' + body[cut:]
    base = md_path.resolve().parent.as_uri() + "/"
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{html.escape(title)}</title>'
            f'<base href="{base}"><style>{CSS}</style></head><body>{body}<script>{JS}</script></body></html>')


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    compact = "--compact" in argv                                 # sections without page breaks (short documents)
    argv = [x for x in argv if x != "--compact"]
    src = Path(argv[0] if argv else "reports/01-full-study.md")
    out = Path(argv[1] if len(argv) > 1 else src.with_suffix(".pdf")).resolve()
    browser = next((b for b in BROWSERS if Path(b).exists()), None)
    if browser is None:
        raise SystemExit("Chrome or Edge not found")
    with tempfile.TemporaryDirectory() as tmp:
        page = Path(tmp) / "report.html"
        doc = build_html(src)
        if compact:
            doc = doc.replace("</style>", "h2 { break-before: auto; margin-top: 7mm; }</style>", 1)
        page.write_text(doc, encoding="utf-8")
        cmd = [browser, "--headless=new", "--disable-gpu", "--no-pdf-header-footer", "--generate-pdf-document-outline",
               "--allow-file-access-from-files", "--virtual-time-budget=20000", f"--user-data-dir={Path(tmp) / 'profile'}",
               f"--print-to-pdf={out}", page.as_uri()]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        if not out.exists():
            raise SystemExit(f"failed: {r.stderr[-800:]}")
    print("ok", out, f"{out.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
