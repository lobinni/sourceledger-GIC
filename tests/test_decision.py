"""Decision order and source-group coverage: pure, VM-free arithmetic."""

import pytest

import harness
from conftest import policy

mod = harness.load_contract()

THREE_SOURCES = [
    {
        "source_id": "alpha_handbook",
        "host": "alpha.example.org",
        "group": "alpha-press",
        "authoritative": True,
        "reference_url": "https://alpha.example.org/handbook.txt",
    },
    {
        "source_id": "beta_register",
        "host": "beta.example.org",
        "group": "beta-press",
        "authoritative": True,
        "reference_url": "https://beta.example.org/register.txt",
    },
    {
        "source_id": "gamma_bulletin",
        "host": "gamma.example.org",
        "group": "gamma-press",
        "authoritative": True,
        "reference_url": "https://gamma.example.org/bulletin.txt",
    },
]


FOUR_SOURCES = [
    dict(THREE_SOURCES[0]),
    dict(THREE_SOURCES[1]),
    dict(THREE_SOURCES[2]),
    {
        "source_id": "delta_gazette",
        "host": "delta.example.org",
        "group": "delta-press",
        "authoritative": True,
        "reference_url": "https://delta.example.org/gazette.txt",
    },
]


def pol(**overrides):
    base = {"sources": THREE_SOURCES, "min_support": 2, "min_refute": 2}
    base.update(overrides)
    return mod.policy_from_json(policy(**base))


def labels(**by_source):
    return {
        "alpha_handbook": by_source.get("alpha_handbook", "supports"),
        "beta_register": by_source.get("beta_register", "supports"),
        "gamma_bulletin": by_source.get("gamma_bulletin", "supports"),
    }


# --------------------------------------------------------------------------
# all_required mode
# --------------------------------------------------------------------------


def test_all_supports_is_verified():
    assert mod.decide(labels(), pol())[0] == "Verified"


def test_all_contradicts_is_rejected():
    status, _ = mod.decide(labels(alpha_handbook="contradicts", beta_register="contradicts",
                                  gamma_bulletin="contradicts"), pol())
    assert status == "Rejected"


def test_mixed_support_and_contradiction_is_disputed():
    status, _ = mod.decide(labels(gamma_bulletin="contradicts"), pol())
    assert status == "Disputed"


def test_insufficient_evidence_is_pending():
    status, _ = mod.decide(labels(beta_register="insufficient"), pol())
    assert status == "Pending"


def test_unavailable_evidence_is_pending():
    status, _ = mod.decide(labels(beta_register="unavailable"), pol())
    assert status == "Pending"


def test_inconsistency_outranks_everything():
    status, reason = mod.decide(labels(alpha_handbook="inconsistent"), pol())
    assert status == "Disputed"
    assert reason == "source inconsistency"


def test_inconsistency_outranks_unanimous_support():
    status, _ = mod.decide(labels(beta_register="inconsistent"), pol())
    assert status == "Disputed"


def test_missing_finding_is_rejected():
    partial = labels()
    del partial["gamma_bulletin"]
    with pytest.raises(harness.UserError):
        mod.decide(partial, pol())


def test_unknown_label_is_rejected():
    with pytest.raises(harness.UserError):
        mod.decide(labels(gamma_bulletin="probably"), pol())


def test_extra_finding_is_rejected():
    with pytest.raises(harness.UserError):
        mod.decide({**labels(), "ghost": "supports"}, pol())


# --------------------------------------------------------------------------
# quorum mode
# --------------------------------------------------------------------------


def test_quorum_unanimous_is_verified():
    assert mod.decide(labels(), pol(mode="quorum"))[0] == "Verified"


def test_quorum_tolerates_minority_dissent():
    """Two supporting groups clear min_support; one refuting group stays below
    min_refute, so the record verifies and the dissent is still on record."""
    status, reason = mod.decide(labels(gamma_bulletin="contradicts"), pol(mode="quorum"))
    assert status == "Verified"
    assert "support threshold" in reason


def test_quorum_rejects_when_refute_threshold_met():
    status, _ = mod.decide(
        labels(alpha_handbook="contradicts", beta_register="contradicts"), pol(mode="quorum")
    )
    assert status == "Rejected"


def test_quorum_is_disputed_when_both_thresholds_met():
    """Two groups clear support while two others clear refute: no verdict."""
    parsed = mod.policy_from_json(
        policy(sources=FOUR_SOURCES, min_support=2, min_refute=2, mode="quorum")
    )
    found = {
        "alpha_handbook": "supports",
        "beta_register": "supports",
        "gamma_bulletin": "contradicts",
        "delta_gazette": "contradicts",
    }
    status, reason = mod.decide(found, parsed)
    assert status == "Disputed"
    assert "both meet threshold" in reason


def test_quorum_pending_when_thresholds_not_met():
    found = labels(alpha_handbook="supports", beta_register="insufficient",
                   gamma_bulletin="unavailable")
    status, reason = mod.decide(found, pol(mode="quorum"))
    assert status == "Pending"
    assert "insufficient or unavailable" in reason


# --------------------------------------------------------------------------
# coverage arithmetic
# --------------------------------------------------------------------------


def test_coverage_counts_distinct_authoritative_groups():
    coverage = mod.coverage_of(labels(), pol())
    assert coverage["authoritative_groups"] == 3
    assert coverage["groups_supporting"] == 3
    assert coverage["support_met"] is True
    assert coverage["refute_met"] is False


def test_coverage_reports_incomplete_groups():
    coverage = mod.coverage_of(labels(gamma_bulletin="unavailable"), pol())
    assert coverage["incomplete_groups"] == ["gamma-press"]
    assert coverage["groups_incomplete"] == 1
    assert coverage["supporting_groups"] == ["alpha-press", "beta-press"]


def test_coverage_reports_refuting_groups():
    coverage = mod.coverage_of(labels(beta_register="contradicts"), pol())
    assert coverage["refuting_groups"] == ["beta-press"]
    assert coverage["groups_refuting"] == 1
    assert coverage["supporting_groups"] == ["alpha-press", "gamma-press"]


def test_coverage_is_deterministic():
    first = mod.coverage_of(labels(), pol())
    second = mod.coverage_of(labels(), pol())
    assert mod.canonical(first) == mod.canonical(second)


def test_coverage_carries_thresholds_and_flag():
    coverage = mod.coverage_of(labels(), pol(require_group_coverage=False))
    assert coverage["min_support"] == 2
    assert coverage["min_refute"] == 2
    assert coverage["group_coverage_required"] is False


def test_non_authoritative_source_does_not_create_a_group():
    data = policy()
    parsed = mod.policy_from_json(data)
    parsed["sources"][0]["authoritative"] = False
    coverage = mod.coverage_of(
        {"alpha_handbook": "supports", "beta_register": "supports"}, parsed
    )
    assert coverage["authoritative_groups"] == 1
    assert coverage["supporting_groups"] == ["beta-press"]
