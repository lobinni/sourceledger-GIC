"""Grounding decides the label: an ungrounded quotation is never evidence.

Regression for the reported fault — a model reply of ``inconsistent`` whose
quotation does not occur in the fetched document produced a **Disputed** record
even though the quotation failed grounding.  Grounding is what makes a finding
usable, so a failure there must demote the finding to ``insufficient`` and leave
the record ``Pending``.
"""

import json

import harness
from conftest import arrange_documents, policy, subclaims_json

OBSERVED = "2026-02-14T09:30:00Z"
META = json.dumps({"category": "grounding"})


def submit(contract) -> str:
    return contract.submit(subclaims_json(), OBSERVED, META)


def labels_of(contract, record_id) -> list:
    return [e["label"] for e in harness.read(contract, "get_evidence", record_id)]


def quotes_of(contract, record_id) -> list:
    return [e["quote"] for e in harness.read(contract, "get_evidence", record_id)]


def test_ungrounded_inconsistent_is_insufficient_not_disputed():
    """The reported fault: bad quotation + 'inconsistent' must not be Disputed."""
    arrange_documents()
    harness.world().classify = {
        "handbook lists": "inconsistent",
        "register records": "inconsistent",
    }
    harness.world().bad_quote = "TEXT THAT DOES NOT APPEAR IN THE DOCUMENT"

    contract = harness.deploy(policy())
    record_id = submit(contract)

    assert contract.verify(record_id) == "Pending"
    assert labels_of(contract, record_id) == ["insufficient", "insufficient"]
    assert quotes_of(contract, record_id) == ["", ""]

    record = harness.read(contract, "get_record", record_id)
    assert record["status"] == "Pending"
    assert record["reason"] == "insufficient or unavailable evidence"


def test_grounded_inconsistent_still_disputes():
    """Guard: the fix must not silence a genuinely grounded inconsistency."""
    arrange_documents()
    harness.world().classify = {
        "handbook lists": "inconsistent",
        "register records": "inconsistent",
    }

    contract = harness.deploy(policy())
    record_id = submit(contract)

    assert contract.verify(record_id) == "Disputed"
    assert labels_of(contract, record_id) == ["inconsistent", "inconsistent"]
    record = harness.read(contract, "get_record", record_id)
    assert record["reason"] == "source inconsistency"


def test_ungrounded_support_is_not_promoted_either():
    """Same rule for every label: no grounding, no verdict."""
    arrange_documents()
    harness.world().classify = {
        "handbook lists": "supports",
        "register records": "supports",
    }
    harness.world().bad_quote = "TEXT THAT DOES NOT APPEAR IN THE DOCUMENT"

    contract = harness.deploy(policy())
    record_id = submit(contract)

    assert contract.verify(record_id) == "Pending"
    assert labels_of(contract, record_id) == ["insufficient", "insufficient"]
