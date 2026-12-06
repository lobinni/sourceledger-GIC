"""Storage conformance: GenVM owns the TreeMap slots, not the constructor.

Regression suite for a deploy-time failure:

    AssertionError: Is right the same storage type? `TreeMap` <- `dict`
        File "/contract.py", line 420, in __init__
            self.records = {}

GenVM allocates every annotated ``TreeMap`` / ``DynArray`` slot itself and
zero-initialises it.  Assigning a plain ``dict`` inside ``__init__`` replaces
that storage-backed object and the whole transaction aborts before anything is
written.  These tests make that class of mistake impossible to ship again.
"""

import ast

import pytest

import harness
from conftest import policy

SOURCE = open(harness.CONTRACT_PATH, encoding="utf-8").read()
TREE = ast.parse(SOURCE)
CONTRACT_CLASS = next(
    node
    for node in TREE.body
    if isinstance(node, ast.ClassDef) and node.name == "SourceLedger"
)


def declared_annotations() -> dict:
    out: dict = {}
    for node in CONTRACT_CLASS.body:
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            out[node.target.id] = ast.get_source_segment(SOURCE, node.annotation) or ""
    return out


def self_assignments(scope: ast.AST) -> set:
    found: set = set()
    for node in ast.walk(scope):
        if not isinstance(node, ast.Assign):
            continue
        for target in node.targets:
            if (
                isinstance(target, ast.Attribute)
                and isinstance(target.value, ast.Name)
                and target.value.id == "self"
            ):
                found.add(target.attr)
    return found


def constructor() -> ast.FunctionDef:
    return next(
        node
        for node in CONTRACT_CLASS.body
        if isinstance(node, ast.FunctionDef) and node.name == "__init__"
    )


CONTAINER_ANNOTATIONS = ("TreeMap", "DynArray")
FORBIDDEN_SCALARS = {"dict", "list", "int", "float"}


def treemap_slots() -> dict:
    return {
        name: ann
        for name, ann in declared_annotations().items()
        if "TreeMap" in ann
    }


# --------------------------------------------------------------------------
# Static checks — catch the bug before anything is deployed
# --------------------------------------------------------------------------


def test_constructor_never_writes_a_treemap_slot():
    written = self_assignments(constructor())
    offenders = written & set(treemap_slots())
    assert not offenders, (
        "__init__ must not construct storage containers; GenVM already allocated "
        "them: %s" % sorted(offenders)
    )


def test_constructor_only_writes_scalar_slots():
    ann = declared_annotations()
    written = self_assignments(constructor())
    assert written <= set(ann), "undeclared instance fields: %s" % sorted(written - set(ann))
    containers = {n for n, a in ann.items() for c in CONTAINER_ANNOTATIONS if c in a}
    assert written & containers == set()


def test_every_instance_assignment_is_class_declared():
    """Fields created outside the class body are not persistent in GenVM."""
    ann = declared_annotations()
    written = self_assignments(CONTRACT_CLASS)
    assert written <= set(ann), (
        "not declared in the class body (would be discarded): %s"
        % sorted(written - set(ann))
    )


def test_no_forbidden_or_unspecialised_storage_types():
    ann = declared_annotations()
    for name, rendered in ann.items():
        base = rendered.split("[", 1)[0].strip()
        assert base not in FORBIDDEN_SCALARS, "%s uses forbidden type %s" % (name, rendered)
        if base in CONTAINER_ANNOTATIONS:
            assert "[" in rendered and rendered.endswith("]"), (
                "%s must be fully specialised, got %s" % (name, rendered)
            )
    assert treemap_slots(), "contract should declare TreeMap storage"


def test_constructor_initialises_the_scalar_counter():
    """next_id must start at '0'; the zero value for str is '' which would crash."""
    written = self_assignments(constructor())
    assert "next_id" in written
    assert "policy" in written


# --------------------------------------------------------------------------
# Runtime checks — the harness reproduces GenVM's assertion
# --------------------------------------------------------------------------


def test_deploy_materialises_treemap_slots_as_storage_objects():
    contract = harness.deploy(policy())
    for name in treemap_slots():
        value = getattr(contract, name)
        assert isinstance(value, harness.StorageDict)
        assert len(value) == 0


def test_harness_rejects_a_plain_dict_for_a_treemap_slot():
    """Canary: proves the suite would have caught the original deploy error."""
    contract = harness.deploy(policy())
    with pytest.raises(AssertionError, match="Is right the same storage type"):
        contract.records = {}
    assert isinstance(contract.records, harness.StorageDict)


def test_scalar_slots_still_accept_plain_values():
    contract = harness.deploy(policy())
    contract.policy = "{}"
    contract.next_id = "7"
    assert contract.next_id == "7"
