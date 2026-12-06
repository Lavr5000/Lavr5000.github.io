#!/usr/bin/env python
"""Runs G-F1 ... G-F5 of the universal-agents site stream and prints their last lines. Exit 0 only when all are green."""
import subprocess
import sys
from pathlib import Path

H = Path(__file__).resolve().parent
GATES = ["universal_copy_gate.py", "universal_structure_gate.py", "universal_uat_gate.py", "universal_design_gate.py", "universal_links_gate.py"]
rc = 0
for g in GATES:
    r = subprocess.run([sys.executable, "-X", "utf8", str(H / g)], capture_output=True, text=True, encoding="utf-8", env={**__import__("os").environ, "PYTHONIOENCODING": "utf-8"})
    last = (r.stdout.strip().splitlines() or ["(no output)"])[-1]
    print(f"{g}: exit={r.returncode} | {last}")
    rc |= r.returncode
sys.exit(rc)
