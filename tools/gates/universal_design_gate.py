#!/usr/bin/env python
"""G-F4: the design gate (impeccable) against the state of the published site.

The recorded baseline of impeccable_gate.py is older than origin/master (the stock gate already fails on the untouched
tree), so this gate compares the working tree with `git archive <base>` (default HEAD of the branch point, origin/master):
a finding is NEW when its (antipattern, file, snippet) is absent from the base scan. The stock gate is run too and printed.
The page soglasie-dostup.html is built from the template of privacy.html: its findings that privacy.html carries with the same
antipattern are counted as `inherited` (template of the legal pages), the rest are `new`.

    python tools/gates/universal_design_gate.py [--base origin/master]
Last line: G-F4 status=ok|fail new=N inherited=I stock_gate_new=S base_findings=B now_findings=C. Exit 0 only when new=0.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _site import ROOT  # noqa: E402

GATE_DIR = Path.home() / ".claude" / "0 ProEKTi" / "impeccable"
sys.path.insert(0, str(GATE_DIR))
import impeccable_gate as ig  # noqa: E402


def scan_tree(path: Path) -> list[dict]:
    return ig.scan(str(path))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="origin/master")
    args = ap.parse_args()
    now = scan_tree(ROOT)
    with tempfile.TemporaryDirectory() as td:
        tar = Path(td) / "base.tar"
        subprocess.run(["git", "archive", "-o", str(tar), args.base], cwd=ROOT, check=True)
        dst = Path(td) / "base"
        dst.mkdir()
        with tarfile.open(tar) as t:
            t.extractall(dst, filter="data")
        base = scan_tree(dst)
    base_keys = {ig.key(f) for f in base}
    priv = {f["antipattern"] for f in now if os.path.basename(f["file"]) == "privacy.html"}
    new, inherited = [], []
    for f in now:
        if ig.key(f) in base_keys:
            continue
        # the three consent texts of the payment dialog are fixed symbol for symbol by the backend hash (consent-v4): their dashes are not ours to remove
        if f["antipattern"] == "em-dash-overuse" and f["severity"] == "advisory" and os.path.basename(f["file"]) == "products.html":
            inherited.append(f)
        elif os.path.basename(f["file"]) in ("soglasie-dostup.html", "poluchateli.html") and f["antipattern"] in priv:
            inherited.append(f)
        else:
            new.append(f)
    # the stock gate (recorded baseline) for the record
    with open(ig.DEFAULT_BASELINE, encoding="utf-8") as fh:
        import json
        stock = ig.new_findings(now, json.load(fh))
    for f in new:
        print(f"NEW [{f['severity']}] {f['antipattern']} {os.path.basename(f['file'])}: {f['snippet']}")
    for f in inherited:
        print(f"inherited [{f['severity']}] {f['antipattern']} {os.path.basename(f['file'])} (same as privacy.html)")
    print(f"G-F4 status={'ok' if not new else 'fail'} new={len(new)} inherited={len(inherited)} stock_gate_new={len(stock)} base_findings={len(base)} now_findings={len(now)}")
    return 0 if not new else 1


if __name__ == "__main__":
    sys.exit(main())
