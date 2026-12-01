"""Proof that the audit changed nothing outside audit/.

    python -m audit.infra.manifest save     # saves audit/out/manifest_before.json (run once, before everything)
    python -m audit.infra.manifest check    # compares the current state with the saved one

Code and documents: SHA-256 hash. data/ and output/: (size, mtime) of each file (there are thousands).
The `.env` enters with size and mtime only; the content is never read.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
P = ROOT / "audit" / "out" / "manifest_before.json"
HASHED = ["tbt", "scripts", "tests"]
HASHED_FILES = ["README.md", "pyproject.toml", "uv.lock", ".gitignore"]
STATTED = ["data", "reports"]


def snapshot() -> dict:
    out = {}
    for d in HASHED:
        for f in sorted((ROOT / d).rglob("*")):
            if f.is_file() and "__pycache__" not in f.parts:
                out[f.relative_to(ROOT).as_posix()] = hashlib.sha256(f.read_bytes()).hexdigest()
    for f in HASHED_FILES:
        out[f] = hashlib.sha256((ROOT / f).read_bytes()).hexdigest()
    for d in STATTED:
        for f in sorted((ROOT / d).rglob("*")):
            if f.is_file():
                st = f.stat()
                out[f.relative_to(ROOT).as_posix()] = [st.st_size, st.st_mtime_ns]
    st = (ROOT / ".env").stat()
    out[".env"] = [st.st_size, st.st_mtime_ns]
    return out


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "check"
    snap = snapshot()
    if cmd == "save":
        if P.exists():
            print("manifest already exists; not overwriting:", P)
            return
        P.parent.mkdir(parents=True, exist_ok=True)
        P.write_text(json.dumps(snap), encoding="utf-8")
        print(f"saved: {len(snap)} files")
        return
    old = json.loads(P.read_text(encoding="utf-8"))
    added = sorted(set(snap) - set(old))
    removed = sorted(set(old) - set(snap))
    changed = sorted(k for k in set(old) & set(snap) if old[k] != snap[k])
    print(f"files in manifest: {len(old)} · now: {len(snap)}")
    print(f"new: {len(added)} · removed: {len(removed)} · changed: {len(changed)}")
    for lab, lst in (("NEW", added), ("REMOVED", removed), ("CHANGED", changed)):
        for k in lst[:40]:
            print(f"  {lab}: {k}")
    print("OK: nothing outside audit/ changed" if not (added or removed or changed) else "WARNING: there are differences")


if __name__ == "__main__":
    main()
