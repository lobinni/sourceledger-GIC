"""Policy validation: the immutable trust configuration."""

import json

import pytest

import harness
from conftest import policy, quorum_policy

mod = harness.load_contract()


def rejects(raw: str) -> str:
    with pytest.raises(harness.UserError) as exc:
        mod.policy_from_json(raw)
    return str(exc.value)


def test_valid_policy_is_accepted():
    parsed = mod.policy_from_json(policy())
    assert parsed["mode"] == "all_required"
    assert parsed["min_support"] == 2
    assert [s["source_id"] for s in parsed["sources"]] == ["alpha_handbook", "beta_register"]


def test_policy_is_byte_stable_after_canonicalisation():
    parsed = mod.policy_from_json(policy())
    assert mod.canonical(parsed) == mod.canonical(json.loads(mod.canonical(parsed)))


def test_unknown_field_is_rejected():
    raw = json.dumps({**json.loads(policy()), "debug": True}, sort_keys=True)
    assert "Invalid policy fields" in rejects(raw)


def test_missing_field_is_rejected():
    data = json.loads(policy())
    del data["min_refute"]
    assert "Invalid policy fields" in rejects(json.dumps(data, sort_keys=True))


def test_duplicate_json_key_is_rejected():
    raw = policy().replace('"mode":', '"mode": "quorum", "mode":', 1)
    assert "Duplicate JSON key" in rejects(raw)


def test_unsupported_mode_is_rejected():
    assert "Unsupported verification mode" in rejects(policy(mode="best_effort"))


def test_coverage_flag_must_be_boolean():
    assert "Invalid coverage flag" in rejects(policy(require_group_coverage="yes"))


def test_single_source_policy_is_rejected():
    data = json.loads(policy())
    data["sources"] = data["sources"][:1]
    assert "Policy needs 2-6 sources" in rejects(json.dumps(data, sort_keys=True))


def test_seven_source_policy_is_rejected():
    data = json.loads(policy())
    data["sources"] = [
        {
            "source_id": "s%d" % i,
            "host": "s%d.example.org" % i,
            "group": "g%d" % i,
            "authoritative": True,
            "reference_url": "https://s%d.example.org/doc.txt" % i,
        }
        for i in range(7)
    ]
    assert "Policy needs 2-6 sources" in rejects(json.dumps(data, sort_keys=True))


def test_duplicate_source_id_is_rejected():
    data = json.loads(policy())
    data["sources"][1]["source_id"] = data["sources"][0]["source_id"]
    assert "Duplicate source ID" in rejects(json.dumps(data, sort_keys=True))


def test_duplicate_host_is_rejected():
    data = json.loads(policy())
    data["sources"][1]["host"] = data["sources"][0]["host"]
    data["sources"][1]["reference_url"] = "https://alpha.example.org/other.txt"
    assert "Duplicate policy host" in rejects(json.dumps(data, sort_keys=True))


def test_reference_host_mismatch_is_rejected():
    data = json.loads(policy())
    data["sources"][0]["reference_url"] = "https://beta.example.org/handbook.txt"
    assert "Reference host mismatch" in rejects(json.dumps(data, sort_keys=True))


def test_non_public_host_is_rejected():
    data = json.loads(policy())
    data["sources"][0]["host"] = "intranet.local"
    data["sources"][0]["reference_url"] = "https://intranet.local/handbook.txt"
    assert "Nonpublic host" in rejects(json.dumps(data, sort_keys=True))


def test_ip_literal_host_is_rejected():
    data = json.loads(policy())
    data["sources"][0]["host"] = "192.168.0.1"
    data["sources"][0]["reference_url"] = "https://192.168.0.1/handbook.txt"
    assert rejects(json.dumps(data, sort_keys=True))


def test_port_in_reference_url_is_rejected():
    data = json.loads(policy())
    data["sources"][0]["reference_url"] = "https://alpha.example.org:8443/handbook.txt"
    assert "unambiguous public HTTPS URL" in rejects(json.dumps(data, sort_keys=True))


def test_path_traversal_is_rejected():
    data = json.loads(policy())
    data["sources"][0]["reference_url"] = "https://alpha.example.org/a/../b.txt"
    assert "Path traversal" in rejects(json.dumps(data, sort_keys=True))


def test_host_is_normalised_to_lowercase():
    data = json.loads(policy())
    data["sources"][0]["host"] = "Alpha.Example.ORG"
    data["sources"][0]["reference_url"] = "https://alpha.example.org/handbook.txt"
    parsed = mod.policy_from_json(json.dumps(data, sort_keys=True))
    assert parsed["sources"][0]["host"] == "alpha.example.org"


def test_threshold_below_two_is_rejected():
    assert "between 2 and" in rejects(policy(min_support=1))


def test_threshold_above_group_count_is_rejected():
    assert "between 2 and" in rejects(policy(min_support=3, min_refute=3))


def test_attempt_limit_is_bounded():
    assert "max_attempts" in rejects(policy(max_attempts=0))
    assert "max_attempts" in rejects(policy(max_attempts=7))
    assert mod.policy_from_json(policy(max_attempts=6))["max_attempts"] == 6


def test_quorum_mode_is_accepted():
    assert mod.policy_from_json(quorum_policy())["mode"] == "quorum"


def test_authority_flag_must_be_boolean():
    data = json.loads(policy())
    data["sources"][0]["authoritative"] = "true"
    assert "Invalid authority flag" in rejects(json.dumps(data, sort_keys=True))


def test_group_must_be_non_empty_text():
    data = json.loads(policy())
    data["sources"][0]["group"] = "   "
    assert "publisher group" in rejects(json.dumps(data, sort_keys=True))
