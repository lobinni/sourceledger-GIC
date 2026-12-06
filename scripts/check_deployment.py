#!/usr/bin/env python3
"""Verify the deployment register against the local source tree.

    python3 scripts/check_deployment.py            # report + digest check
    python3 scripts/check_deployment.py --strict   # also fail on missing addresses

What it does, offline and without a wallet:

  1. loads every ``deployments/*.json`` register,
  2. recomputes the SHA-256 of ``contracts/source_ledger.py`` and ``policy.json``,
  3. compares them with the digests recorded for each deployment,
  4. prints the register as a table,
  5. exits non-zero when a recorded digest no longer matches the local file
     (``--strict`` also fails on entries whose address has not been supplied).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEPLOYMENTS = os.path.join(ROOT, "deployments")
CONTRACT = os.path.join(ROOT, "contracts", "source_ledger.py")
POLICY = os.path.join(ROOT, "policy.json")


def sha256(path: str) -> str:
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def registers() -> list:
    if not os.path.isdir(DEPLOYMENTS):
        return []
    out = []
    for name in sorted(os.listdir(DEPLOYMENTS)):
        if name.endswith(".json"):
            with open(os.path.join(DEPLOYMENTS, name), encoding="utf-8") as handle:
                out.append((name, json.load(handle)))
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--strict", action="store_true",
                        help="also fail when a deployment has no address")
    args = parser.parse_args()

    local_contract = sha256(CONTRACT)
    local_policy = sha256(POLICY)

    print("=" * 78)
    print("LOCAL SOURCE")
    print("-" * 78)
    print("  contracts/source_ledger.py  %s" % local_contract)
    print("  policy.json                 %s" % local_policy)

    problems: list = []
    pending: list = []
    superseded: list = []
    rows: list = []

    files = registers()
    if not files:
        print("\nno deployments/*.json register found")
        return 1

    for name, reg in files:
        print()
        print("=" * 78)
        print("REGISTER  %s" % name)
        print("-" * 78)
        net = reg.get("network", {})
        print("  network %s  chain %s (%s)" % (
            net.get("name"), net.get("chain_id"), net.get("chain_id_hex")))

        recorded = reg.get("source_sha256")
        if recorded and recorded != local_contract:
            problems.append("%s: source_sha256 does not match the local contract" % name)
            print("  source digest  MISMATCH (recorded != local)")
        elif recorded:
            print("  source digest  ok")
        recorded_policy = reg.get("policy_sha256")
        if recorded_policy and recorded_policy != local_policy:
            problems.append("%s: policy_sha256 does not match policy.json" % name)
            print("  policy digest  MISMATCH")
        elif recorded_policy:
            print("  policy digest  ok")

        for entry in reg.get("deployments", []):
            address = entry.get("address")
            if not address:
                pending.append("%s / %s" % (name, entry.get("id")))
            entry_digest = entry.get("source_sha256")
            if entry_digest and entry_digest != local_contract:
                if entry.get("status") == "superseded":
                    superseded.append(
                        "%s / %s  %s…  superseded by the local source"
                        % (name, entry.get("id"), entry_digest[:16])
                    )
                else:
                    problems.append(
                        "%s / %s: deployed source digest differs from the local contract "
                        "(a redeploy is recorded, or the contract changed after deploy)"
                        % (name, entry.get("id"))
                    )
            rows.append((entry.get("id"), address or "—", entry.get("status"), entry))

    print()
    print("=" * 78)
    print("DEPLOYMENTS")
    print("-" * 78)
    for ident, address, status, entry in rows:
        print("  %-32s %s" % (ident, status))
        print("      %s" % address)
        if entry.get("explorer_url"):
            print("      %s" % entry["explorer_url"])

    if superseded:
        print()
        print("superseded (address still runs an older revision, redeploy pending):")
        for item in superseded:
            print("  - %s" % item)

    if pending:
        print()
        print("missing address:")
        for item in pending:
            print("  - %s" % item)

    if problems:
        print()
        print("FAILED")
        for item in problems:
            print("  - %s" % item)
        return 1

    if args.strict and pending:
        print()
        print("FAILED (--strict): %d deployment(s) without an address" % len(pending))
        return 1

    print()
    print("check_deployment: register matches the local source tree")
    return 0


if __name__ == "__main__":
    sys.exit(main())
