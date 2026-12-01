import sys

# The Windows console uses cp1252 by default; force UTF-8 for accents and arrows.
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
