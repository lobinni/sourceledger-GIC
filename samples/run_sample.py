#!/usr/bin/env python3
"""Run one verification scenario and print a chain-of-custody receipt.

    python3 samples/run_sample.py samples/01_verified_all_required.json
    python3 samples/run_sample.py --all

The scenario file is plain JSON: a policy, one subclaim per policy source, a
scripted set of source documents and the model labels a reviewer expects.
Nothing here touches the network, a wallet or an RPC endpoint -- the same
deterministic harness the test suite uses.
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests"))

import harness  # noqa: E402


def truncate(value: str, width: int = 44) -> str:
    value = value.replace("\n", " ")
    return value if len(value) <= width else value[: width - 1] + "\u2026"


def run(path: str, verbose: bool = True) -> tuple:
    with open(path, encoding="utf-8") as handle:
        scenario = json.load(handle)

    runtime = harness.world()
    runtime.reset()
    for url, document in scenario["documents"].items():
        runtime.web[url] = (document["status"], document["body"])
    runtime.classify = scenario.get("classify", {})

    policy_json = json.dumps(scenario["policy"], sort_keys=True)
    contract = harness.deploy(policy_json)

    record_id = contract.submit(
        json.dumps(scenario["subclaims"], sort_keys=True),
        scenario["observed_at"],
        json.dumps(scenario["metadata"], sort_keys=True),
    )
    status = contract.verify(record_id)

    record = harness.read(contract, "get_record", record_id)
    coverage = json.loads(contract.get_coverage(record_id))
    evidence = harness.read(contract, "get_evidence", record_id)
    history = harness.read(contract, "get_history", record_id, 0, 8)

    expectation = scenario.get("expect", {})
    problems = []
    if "status" in expectation and status != expectation["status"]:
        problems.append("status %s != expected %s" % (status, expectation["status"]))
    needle = expectation.get("reason_contains")
    if needle and needle not in record["reason"]:
        problems.append("reason does not contain %r" % needle)
    for key in ("support_met", "refute_met"):
        if key in expectation and coverage[key] is not expectation[key]:
            problems.append("%s is %s" % (key, coverage[key]))
    if "refuting_groups" in expectation and coverage["refuting_groups"] != expectation["refuting_groups"]:
        problems.append("refuting_groups %s" % coverage["refuting_groups"])
    for source_id, label in expectation.get("evidence_labels", {}).items():
        actual = {e["source_id"]: e["label"] for e in evidence}.get(source_id)
        if actual != label:
            problems.append("%s label %s != %s" % (source_id, actual, label))

    if verbose:
        print("=" * 72)
        print("SAMPLE     %s" % scenario["name"])
        print("PURPOSE    %s" % scenario["description"])
        print("-" * 72)
        print("RECORD     %s" % record_id)
        print("MODE       %s        ATTEMPTS %s" % (record["mode"], record["attempts"]))
        print("STATUS     %-10s REASON %s" % (status, record["reason"]))
        print("POLICY     %s" % record["policy_hash"])
        print("-" * 72)
        print("COVERAGE   groups=%d supporting=%d refuting=%d incomplete=%d"
              % (coverage["authoritative_groups"], coverage["groups_supporting"],
                 coverage["groups_refuting"], coverage["groups_incomplete"]))
        print("           min_support=%d (%s)  min_refute=%d (%s)"
              % (coverage["min_support"], "met" if coverage["support_met"] else "not met",
                 coverage["min_refute"], "met" if coverage["refute_met"] else "not met"))
        print("-" * 72)
        print("EVIDENCE")
        for item in evidence:
            print("  %-16s %-13s sha=%s.."
                  % (item["source_id"], item["label"], item["content_sha256"][:12]))
            if item["quote"]:
                print("      quote: \"%s\"" % truncate(item["quote"]))
        print("-" * 72)
        print("HISTORY")
        for entry in history:
            print("  [%s] %-9s attempts=%s  %s"
                  % (entry["seq"], entry["status"], entry["attempts"], entry["reason"]))
        print("-" * 72)
        if problems:
            print("RESULT     FAIL")
            for problem in problems:
                print("           - %s" % problem)
        else:
            print("RESULT     PASS  (expectation met)")
        print()

    return status, problems


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", nargs="?", help="scenario JSON file")
    parser.add_argument("--all", action="store_true", help="run every sample")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()

    if args.all:
        paths = sorted(glob.glob(os.path.join(ROOT, "samples", "*.json")))
    elif args.path:
        paths = [args.path]
    else:
        parser.error("pass a scenario file or --all")

    failures = 0
    for path in paths:
        _, problems = run(path, verbose=not args.quiet)
        failures += 1 if problems else 0

    if args.all:
        print("samples: %d run, %d failed" % (len(paths), failures))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
