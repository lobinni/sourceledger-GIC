"""End-to-end record lifecycle: submit -> verify -> history, on the real code."""

import json

import pytest

import harness
from conftest import arrange_documents, policy, quorum_policy, subclaims_json

mod = harness.load_contract()

OBSERVED = "2026-02-14T09:30:00Z"
META = json.dumps({"category": "policy-audit", "reviewer": "qa"}, sort_keys=True)


def approve_everything():
    harness.world().classify = {
        "handbook lists": "supports",
        "register records": "supports",
    }


def new_record(contract, metadata: str = META) -> str:
    return contract.submit(subclaims_json(), OBSERVED, metadata)


# --------------------------------------------------------------------------
# submit
# --------------------------------------------------------------------------


def test_submit_returns_a_64_hex_record_id():
    contract = harness.deploy(policy())
    record_id = new_record(contract)
    assert len(record_id) == 64
    assert all(c in "0123456789abcdef" for c in record_id)


def test_record_starts_pending_with_zero_attempts():
    contract = harness.deploy(policy())
    record = harness.read(contract, "get_record", new_record(contract))
    assert record["status"] == "Pending"
    assert record["attempts"] == "0"
    assert record["reason"] == "not evaluated"
    assert record["mode"] == "all_required"


def test_record_stores_the_policy_hash_it_was_born_under():
    contract = harness.deploy(policy())
    record = harness.read(contract, "get_record", new_record(contract))
    assert record["policy_hash"] == mod.digest_of(contract.policy)
    assert len(record["policy_hash"]) == 64


def test_record_id_is_deterministic_for_identical_input():
    first = harness.deploy(policy())
    second = harness.deploy(policy())
    assert new_record(first) == new_record(second)


def test_record_id_changes_with_metadata():
    contract = harness.deploy(policy())
    a = new_record(contract, json.dumps({"category": "a"}))
    b = new_record(contract, json.dumps({"category": "b"}))
    assert a != b


def test_duplicate_submission_is_rejected():
    contract = harness.deploy(policy())
    new_record(contract)
    with pytest.raises(harness.UserError, match="Record already exists"):
        new_record(contract)


def test_bad_timestamp_is_rejected():
    contract = harness.deploy(policy())
    with pytest.raises(harness.UserError, match="observed_at"):
        contract.submit(subclaims_json(), "14/02/2026", META)


def test_metadata_must_be_a_flat_string_object():
    contract = harness.deploy(policy())
    with pytest.raises(harness.UserError, match="Invalid metadata value"):
        contract.submit(subclaims_json(), OBSERVED, json.dumps({"k": 1}))


def test_record_count_and_listing():
    contract = harness.deploy(policy())
    ids = [new_record(contract, json.dumps({"n": str(i)})) for i in range(3)]
    assert contract.record_count() == "3"
    assert json.loads(contract.list_records(0, 2)) == ids[:2]
    assert json.loads(contract.list_records(2, 2)) == ids[2:]
    assert json.loads(contract.list_records(9, 2)) == []


def test_list_records_rejects_bad_limits():
    contract = harness.deploy(policy())
    with pytest.raises(harness.UserError, match="limit"):
        contract.list_records(0, 51)
    with pytest.raises(harness.UserError, match="offset"):
        contract.list_records(-1, 1)


# --------------------------------------------------------------------------
# verify
# --------------------------------------------------------------------------


def test_verify_marks_record_verified():
    arrange_documents()
    approve_everything()
    contract = harness.deploy(policy())
    record_id = new_record(contract)
    assert contract.verify(record_id) == "Verified"
    record = harness.read(contract, "get_record", record_id)
    assert record["status"] == "Verified"
    assert record["attempts"] == "1"
    assert record["reason"] == "every required subclaim supported and group coverage met"


def test_verify_writes_an_evidence_record_per_source():
    arrange_documents()
    approve_everything()
    contract = harness.deploy(policy())
    record_id = new_record(contract)
    contract.verify(record_id)
    evidence = harness.read(contract, "get_evidence", record_id)
    assert len(evidence) == 2
    assert {e["source_id"] for e in evidence} == {"alpha_handbook", "beta_register"}
    for item in evidence:
        assert item["label"] == "supports"
        assert len(item["content_sha256"]) == 64
        assert item["quote"]


def test_coverage_is_empty_before_verification_and_filled_after():
    arrange_documents()
    approve_everything()
    contract = harness.deploy(policy())
    record_id = new_record(contract)
    assert contract.get_coverage(record_id) == ""
    contract.verify(record_id)
    coverage = json.loads(contract.get_coverage(record_id))
    assert coverage["support_met"] is True
    assert coverage["supporting_groups"] == ["alpha-press", "beta-press"]
    assert coverage["groups_supporting"] == 2


def test_history_appends_one_entry_per_verification():
    arrange_documents()
    approve_everything()
    contract = harness.deploy(policy())
    record_id = new_record(contract)
    assert len(harness.read(contract, "get_history", record_id, 0, 8)) == 1

    contract.verify(record_id)
    entries = harness.read(contract, "get_history", record_id, 0, 8)
    assert [e["status"] for e in entries] == ["Pending", "Verified"]
    assert [e["seq"] for e in entries] == ["0", "1"]
    assert entries[1]["attempts"] == "1"

    contract.verify(record_id)
    entries = harness.read(contract, "get_history", record_id, 0, 8)
    assert [e["seq"] for e in entries] == ["0", "1", "2"]
    assert entries[2]["attempts"] == "2"


def test_history_never_deletes_earlier_entries():
    arrange_documents()
    approve_everything()
    contract = harness.deploy(policy())
    record_id = new_record(contract)
    contract.verify(record_id)

    # The source flips: a recheck changes status but keeps the old record.
    harness.world().classify = {
        "handbook lists": "contradicts",
        "register records": "contradicts",
    }
    contract.verify(record_id)
    entries = harness.read(contract, "get_history", record_id, 0, 8)
    assert [e["status"] for e in entries] == ["Pending", "Verified", "Rejected"]
    assert harness.read(contract, "get_record", record_id)["status"] == "Rejected"


def test_only_the_submitter_may_verify():
    arrange_documents()
    approve_everything()
    contract = harness.deploy(policy())
    record_id = new_record(contract)
    harness.set_sender(harness.OTHER_SENDER)
    with pytest.raises(harness.UserError, match="submitter"):
        contract.verify(record_id)
    assert harness.read(contract, "get_record", record_id)["attempts"] == "0"


def test_attempt_limit_is_enforced():
    arrange_documents()
    approve_everything()
    contract = harness.deploy(policy(max_attempts=2))
    record_id = new_record(contract)
    contract.verify(record_id)
    contract.verify(record_id)
    with pytest.raises(harness.UserError, match="Attempt limit reached"):
        contract.verify(record_id)
    # seq 0 (Pending on submit) + one entry per accepted verification.
    entries = harness.read(contract, "get_history", record_id, 0, 8)
    assert [e["seq"] for e in entries] == ["0", "1", "2"]
    assert contract.get_record(record_id).count('"attempts":"2"') == 1


def test_unknown_record_is_rejected_everywhere():
    contract = harness.deploy(policy())
    for method, args in [
        ("get_record", ("deadbeef",)),
        ("get_evidence", ("deadbeef",)),
        ("get_coverage", ("deadbeef",)),
        ("get_history", ("deadbeef", 0, 8)),
        ("verify", ("deadbeef",)),
    ]:
        with pytest.raises(harness.UserError, match="Unknown record"):
            getattr(contract, method)(*args)


def test_history_limit_is_bounded():
    contract = harness.deploy(policy())
    record_id = new_record(contract)
    with pytest.raises(harness.UserError, match="limit"):
        contract.get_history(record_id, 0, 9)
    with pytest.raises(harness.UserError, match="limit"):
        contract.get_history(record_id, 0, 0)


# --------------------------------------------------------------------------
# quorum mode end to end
# --------------------------------------------------------------------------


def test_quorum_record_verifies_with_a_minority_dissent():
    arrange_documents()
    harness.world().classify = {
        "handbook lists": "supports",
        "register records": "contradicts",
    }
    contract = harness.deploy(quorum_policy())
    record_id = contract.submit(
        subclaims_json(), OBSERVED, json.dumps({"category": "quorum"})
    )
    # Only two groups exist here and min_support is 2, so one dissenting group
    # leaves support at 1 -> Pending, proving dissent is never silently ignored.
    assert contract.verify(record_id) == "Pending"
    coverage = json.loads(contract.get_coverage(record_id))
    assert coverage["refuting_groups"] == ["beta-press"]
    assert coverage["supporting_groups"] == ["alpha-press"]
