#!/usr/bin/env python3
"""Offline verification gate for SourceLedger.

    python3 scripts/check_contract.py

Runs, in order and with no network access:
  1. a syntax/compile check of the single submission file,
  2. the full pytest suite (if pytest is installed),
  3. every scenario under samples/.

Exit code 0 means the contract source, its tests and its samples all agree.
"""

from __future__ import annotations

import os
import py_compile
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONTRACT = os.path.join(ROOT, "contracts", "source_ledger.py")


def step(title: str) -> None:
    print("\n\x1b[1m%s\x1b[0m" % title)
    print("-" * 72)


def main() -> int:
    failures = 0

    step("1/3  compile  contracts/source_ledger.py")
    try:
        py_compile.compile(CONTRACT, doraise=True)
        print("ok")
    except py_compile.PyCompileError as exc:
        print("FAIL: %s" % exc)
        failures += 1

    step("2/3  pytest")
    try:
        import pytest  # noqa: F401
    except ImportError:
        print("skipped: pytest is not installed (pip install -r requirements.txt)")
    else:
        code = subprocess.call([sys.executable, "-m", "pytest", "-q"], cwd=ROOT)
        if code:
            failures += 1

    step("3/3  samples")
    code = subprocess.call(
        [sys.executable, os.path.join(ROOT, "samples", "run_sample.py"), "--all", "--quiet"],
        cwd=ROOT,
    )
    if code:
        failures += 1

    print()
    if failures:
        print("check_contract: %d stage(s) failed" % failures)
        return 1
    print("check_contract: all stages passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
