"""The deployment register must stay truthful.

These tests read ``deployments/studionet.json`` and check it against the files that
were actually submitted.  They are the reason a reader can trust the address printed
in the README: if the contract changes, or an address is malformed, or an explorer
link points somewhere else, the suite fails.
"""

import hashlib
import json
import os
import re
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REGISTER_PATH = os.path.join(ROOT, "deployments", "studionet.json")
CONTRACT_PATH = os.path.join(ROOT, "contracts", "source_ledger.py")
POLICY_PATH = os.path.join(ROOT, "policy.json")

ADDRESS_RE = re.compile(r"^0x[0-9a-fA-F]{40}$")


def register() -> dict:
    with open(REGISTER_PATH, encoding="utf-8") as handle:
        return json.load(handle)


def digest(path: str) -> str:
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def entries() -> list:
    return register()["deployments"]


def test_register_declares_studionet():
    net = register()["network"]
    assert net["name"] == "Studionet"
    assert net["chain_id"] == 61999
    assert net["chain_id_hex"] == "0xf22f"
    assert net["explorer"].startswith("https://explorer-studio.genlayer.com")
    assert net["studio"].startswith("https://studio.genlayer.com")


def test_submission_scope_is_the_contract_and_the_policy():
    assert register()["submission_scope"] == [
        "contracts/source_ledger.py",
        "policy.json",
    ]
    assert register()["source_file"] == "contracts/source_ledger.py"
    assert register()["policy_file"] == "policy.json"


def test_recorded_digests_match_the_local_files():
    reg = register()
    assert reg["source_sha256"] == digest(CONTRACT_PATH)
    assert reg["policy_sha256"] == digest(POLICY_PATH)
    for entry in entries():
        recorded = entry.get("source_sha256")
        if recorded is not None:
            assert recorded == digest(CONTRACT_PATH), (
                "%s records a different contract digest — redeploy or restore the file"
                % entry["id"]
            )


def test_at_least_one_deployment_is_recorded():
    assert entries(), "deployments/studionet.json must record at least one address"


def test_every_address_is_well_formed():
    for entry in entries():
        address = entry.get("address")
        if address is None:
            # An incomplete hand-off is allowed only if it says so explicitly.
            assert entry["status"] == "address-not-supplied", entry["id"]
            continue
        assert ADDRESS_RE.match(address), "%s: malformed address %r" % (entry["id"], address)
        assert entry["status"] == "deployed", entry["id"]


def test_explorer_and_studio_links_carry_the_recorded_address():
    for entry in entries():
        address = entry.get("address")
        if not address:
            continue
        assert entry["explorer_url"].endswith(address), entry["id"]
        assert address in entry["studio_url"], entry["id"]
        assert entry["contract_file"] == "contracts/source_ledger.py", entry["id"]


def test_check_deployment_script_reports_a_matching_register():
    script = os.path.join(ROOT, "scripts", "check_deployment.py")
    result = subprocess.run(
        [sys.executable, script], cwd=ROOT, capture_output=True, text=True
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "register matches the local source tree" in result.stdout
    assert "0x2e090fa3397560cB24eC8d91F2FB278bF15eEcdd" in result.stdout
