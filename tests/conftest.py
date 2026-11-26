"""Shared fixtures for the SourceLedger suite."""

import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import harness  # noqa: E402


TWO_GROUP_POLICY = {
    "version": "1.0.0",
    "mode": "all_required",
    "min_support": 2,
    "min_refute": 2,
    "max_attempts": 4,
    "require_group_coverage": True,
    "sources": [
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
    ],
}


def policy(**overrides) -> str:
    data = dict(TWO_GROUP_POLICY)
    data.update(overrides)
    return json.dumps(data, sort_keys=True)


def quorum_policy(**overrides) -> str:
    return policy(mode="quorum", **overrides)


SUBCLAIMS = [
    {
        "source_id": "alpha_handbook",
        "source_url": "https://alpha.example.org/handbook.txt",
        "claim": "The handbook lists a March revision.",
    },
    {
        "source_id": "beta_register",
        "source_url": "https://beta.example.org/register.txt",
        "claim": "The register records a March revision.",
    },
]


def subclaims_json(entries=None) -> str:
    return json.dumps(entries if entries is not None else SUBCLAIMS, sort_keys=True)


def arrange_documents(bodies: dict = None) -> None:
    """Load the two designated documents into the scripted web."""
    rt = harness.world()
    rt.reset()
    defaults = {
        "https://alpha.example.org/handbook.txt": (
            200,
            "Alpha handbook, revision 4. All entries are dated March.",
        ),
        "https://beta.example.org/register.txt": (
            200,
            "Beta register, entry 118. Dated March, sealed and filed.",
        ),
    }
    rt.web.update(bodies or defaults)


@pytest.fixture(autouse=True)
def clean_world():
    harness.world().reset()
    harness.set_sender(harness.DEFAULT_SENDER)
    yield
    harness.world().reset()
    harness.set_sender(harness.DEFAULT_SENDER)
