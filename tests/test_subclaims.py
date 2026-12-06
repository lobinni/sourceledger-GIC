"""Subclaim binding: one designated document per required source."""

import json

import pytest

import harness
from conftest import SUBCLAIMS, policy, subclaims_json

mod = harness.load_contract()


def rejects(raw: str, policy_json: str = None) -> str:
    pol = mod.policy_from_json(policy_json or policy())
    with pytest.raises(harness.UserError) as exc:
        mod.subclaims_from_json(raw, pol)
    return str(exc.value)


def test_exact_coverage_is_accepted():
    pol = mod.policy_from_json(policy())
    entries = mod.subclaims_from_json(subclaims_json(), pol)
    assert [e["source_id"] for e in entries] == ["alpha_handbook", "beta_register"]
    assert all(e["source_url"].startswith("https://") for e in entries)


def test_output_is_sorted_by_source_id():
    pol = mod.policy_from_json(policy())
    reversed_entries = list(reversed(SUBCLAIMS))
    entries = mod.subclaims_from_json(json.dumps(reversed_entries), pol)
    assert [e["source_id"] for e in entries] == sorted(e["source_id"] for e in entries)


def test_partial_coverage_is_rejected():
    assert "Exactly one subclaim per policy source" in rejects(subclaims_json(SUBCLAIMS[:1]))


def test_extra_subclaim_is_rejected():
    assert "Exactly one subclaim" in rejects(subclaims_json(SUBCLAIMS * 2))


def test_duplicate_source_id_is_rejected():
    entries = [dict(SUBCLAIMS[0]), dict(SUBCLAIMS[0])]
    assert "Unknown or duplicate source ID" in rejects(subclaims_json(entries))


def test_unknown_source_id_is_rejected():
    entries = [dict(SUBCLAIMS[0]), {**SUBCLAIMS[1], "source_id": "ghost_source"}]
    assert "Unknown or duplicate source ID" in rejects(subclaims_json(entries))


def test_swapped_source_urls_are_rejected():
    entries = [
        {**SUBCLAIMS[0], "source_url": SUBCLAIMS[1]["source_url"]},
        {**SUBCLAIMS[1], "source_url": SUBCLAIMS[0]["source_url"]},
    ]
    assert "mapping mismatch" in rejects(subclaims_json(entries))


def test_subclaim_url_must_be_https():
    entries = [dict(SUBCLAIMS[0]), {**SUBCLAIMS[1], "source_url": "http://beta.example.org/register.txt"}]
    assert "unambiguous public HTTPS URL" in rejects(subclaims_json(entries))


def test_extra_field_in_subclaim_is_rejected():
    entries = [dict(SUBCLAIMS[0]), {**SUBCLAIMS[1], "weight": "high"}]
    assert "Invalid subclaim fields" in rejects(subclaims_json(entries))


def test_control_characters_are_rejected():
    entries = [dict(SUBCLAIMS[0]), {**SUBCLAIMS[1], "claim": "bad\u0000claim"}]
    assert "Control character" in rejects(subclaims_json(entries))


def test_blank_claim_is_rejected():
    entries = [dict(SUBCLAIMS[0]), {**SUBCLAIMS[1], "claim": "   "}]
    assert "Empty subclaim" in rejects(subclaims_json(entries))


def test_overlong_claim_is_rejected():
    entries = [dict(SUBCLAIMS[0]), {**SUBCLAIMS[1], "claim": "x" * 1201}]
    assert "Invalid subclaim" in rejects(subclaims_json(entries))


def test_statement_is_a_structured_conjunction():
    pol = mod.policy_from_json(policy())
    entries = mod.subclaims_from_json(subclaims_json(), pol)
    statement = mod.statement_of(entries)
    assert statement.startswith("ALL_REQUIRED_SUBCLAIMS ")
    assert "alpha_handbook" in statement and "beta_register" in statement


def test_statement_is_deterministic():
    pol = mod.policy_from_json(policy())
    entries = mod.subclaims_from_json(subclaims_json(), pol)
    assert mod.statement_of(entries) == mod.statement_of(entries)


def test_headline_cannot_be_supplied_by_the_caller():
    """There is no free-text claim field anywhere in the submission surface."""
    pol = mod.policy_from_json(policy())
    entries = mod.subclaims_from_json(subclaims_json(), pol)
    fields = set().union(*[set(e) for e in entries])
    assert fields == {"source_id", "source_url", "claim"}
