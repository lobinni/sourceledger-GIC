"""Offline GenVM stand-in for SourceLedger.

The real contract imports ``genlayer``.  This module installs a minimal,
deterministic substitute into ``sys.modules`` *before* the contract is loaded,
so the whole suite runs with nothing but CPython: no SDK archive, no RPC, no
wallet, no Docker, no network.

What is faked
-------------
* ``gl.Contract``            plain object base; storage slots are created from
                             the class annotations by :func:`deploy`.
* ``gl.public.write/view``   identity decorators that only tag the method.
* ``gl.vm.UserError``        the contract's only error channel.
* ``gl.vm.run_nondet_unsafe`` runs the leader once, hands the result to the
                             validator callback, and aborts the transaction
                             (raises) when the validator disagrees.
* ``gl.nondet.web.get``      reads from a scripted fixture table.
* ``gl.nondet.exec_prompt``  parses the exact prompt the contract builds and
                             answers from a scripted ``classify`` table, so a
                             test controls every label and quotation.

What is *not* faked
-------------------
Everything above the nondeterministic boundary -- policy validation, subclaim
binding, URL grammar, coverage arithmetic, decision order, evidence
normalisation, history append, permissions -- is the real contract source.
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONTRACT_PATH = os.path.join(ROOT, "contracts", "source_ledger.py")

DEFAULT_SENDER = "0x" + "11" * 20
OTHER_SENDER = "0x" + "22" * 20


class UserError(Exception):
    """Mirrors ``gl.vm.UserError``: a deliberate, user-visible rejection."""


class Return:
    """Mirrors ``gl.vm.Return``: wrapper around a leader's calldata."""

    def __init__(self, calldata):
        self.calldata = calldata


class _Response:
    def __init__(self, status_code: int, body: bytes):
        self.status_code = status_code
        self.body = body


class Runtime:
    """Scripted world: what the web returns and what the model says."""

    def __init__(self):
        self.web: dict = {}          # url -> (status, body) or callable()
        self.classify: dict = {}     # claim substring -> (label, quote_mode)
        self.tamper: dict = {}       # url -> body served after tamper_after
        self.tamper_after = 10**9    # fetch index from which tampering starts
        self.consensus = "ok"        # "ok" | "no-quorum"
        self.bad_quote = None        # force an ungrounded quotation
        self.fetch_count = 0
        self.prompt_count = 0
        self.fetch_log: list = []
        self.prompt_log: list = []

    def reset(self):
        self.__init__()


class _Web:
    def __init__(self, runtime: Runtime):
        self._runtime = runtime

    def get(self, url: str) -> _Response:
        rt = self._runtime
        rt.fetch_count += 1
        rt.fetch_log.append(url)
        entry = rt.web.get(url)
        if entry is None:
            return _Response(404, b"not found")
        if rt.fetch_count > rt.tamper_after and url in rt.tamper:
            return _Response(200, rt.tamper[url].encode("utf-8"))
        if callable(entry):
            entry = entry()
        status, body = entry
        if isinstance(body, str):
            body = body.encode("utf-8")
        return _Response(status, body)


class _Nondet:
    def __init__(self, runtime: Runtime):
        self.web = _Web(runtime)
        self._runtime = runtime

    def exec_prompt(self, prompt: str, response_format: str = "text"):
        rt = self._runtime
        rt.prompt_count += 1
        rt.prompt_log.append(prompt)
        match = re.search(
            r"SOURCE DOCUMENT:\n(.*?)\n\nSUBCLAIM:\n(.*?)\n\nRespond with ONLY",
            prompt,
            re.S,
        )
        if match is None:
            return json.dumps({"label": "insufficient", "quote": ""})
        body, claim = match.group(1), match.group(2)
        label = "insufficient"
        for key, value in rt.classify.items():
            if key in claim:
                label = value if isinstance(value, str) else value[0]
                break
        quote = rt.bad_quote if rt.bad_quote else (body[: min(48, len(body))] if body else "")
        if response_format == "json":
            return json.dumps({"label": label, "quote": quote})
        return quote


class _Vm:
    Return = Return
    UserError = UserError

    def __init__(self, runtime: Runtime):
        self._runtime = runtime

    def run_nondet_unsafe(self, leader_fn, validator_fn):
        if self._runtime.consensus == "no-quorum":
            return None
        calldata = leader_fn()
        if not validator_fn(Return(calldata)):
            raise UserError("Consensus failure: validator rejected the leader payload")
        return calldata


class _Sender:
    def __init__(self, address: str):
        self.as_hex = address


class _Message:
    def __init__(self):
        self.sender_address = _Sender(DEFAULT_SENDER)

    def set_sender(self, address: str):
        self.sender_address = _Sender(address)


class StorageDict(dict):
    """Stands in for a GenVM-allocated ``TreeMap`` slot.

    The real runtime hands the contract a storage-backed mapping, never a plain
    ``dict``.  Using a distinct subclass lets :class:`Contract.__setattr__`
    reproduce GenVM's type assertion exactly.
    """


class _Gl:
    """The ``gl`` object the contract sees."""

    def __init__(self, runtime: Runtime):
        self.vm = _Vm(runtime)
        self.nondet = _Nondet(runtime)
        self.message = _Message()

        class _Public:
            @staticmethod
            def write(fn):
                fn.__gl_public__ = "write"
                return fn

            @staticmethod
            def view(fn):
                fn.__gl_public__ = "view"
                return fn

        self.public = _Public()

    class Contract:
        """Base class that reproduces GenVM's storage type assertion."""

        def __setattr__(self, name, value):
            hints: dict = {}
            for klass in reversed(type(self).__mro__):
                hints.update(getattr(klass, "__annotations__", {}) or {})
            declared = str(hints.get(name, ""))
            if "TreeMap" in declared and type(value) is dict:
                raise AssertionError(
                    "Is right the same storage type? `%s` <- `%s`"
                    % (declared, type(value).__name__)
                )
            if "DynArray" in declared and type(value) is list:
                raise AssertionError(
                    "Is right the same storage type? `%s` <- `%s`"
                    % (declared, type(value).__name__)
                )
            object.__setattr__(self, name, value)

    def set_sender(self, address: str):
        self.message.set_sender(address)


class _TreeMap:
    """``TreeMap[K, V]`` resolves to a marker that still *names* TreeMap.

    It must NOT resolve to ``dict``: the storage-type guards in
    :class:`_Gl.Contract.__setattr__` and in ``deploy()`` inspect
    ``str(annotation)``, so the rendered type has to keep carrying the name
    ``TreeMap``.  Resolving to ``dict`` is exactly what let a
    ``self.slot = {}`` assignment through and produce a deploy-only failure.
    """

    def __class_getitem__(cls, item):
        return cls


class _DynArray:
    """``DynArray[T]`` — same reasoning as :class:`_TreeMap`."""

    def __class_getitem__(cls, item):
        return cls


_runtime = Runtime()
_gl = _Gl(_runtime)


def install() -> None:
    """Put the fake ``genlayer`` package on the import path exactly once."""
    if "genlayer" in sys.modules:
        return
    module = types.ModuleType("genlayer")
    module.gl = _gl
    module.TreeMap = _TreeMap
    module.DynArray = _DynArray
    module.__all__ = ["gl", "TreeMap", "DynArray"]
    sys.modules["genlayer"] = module


def load_contract():
    install()
    name = "source_ledger_under_test"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, CONTRACT_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    sys.modules[name] = module
    return module


def deploy(policy_json: str, sender: str = DEFAULT_SENDER):
    """Instantiate the contract and materialise its annotated storage slots."""
    module = load_contract()
    contract = module.SourceLedger
    instance = object.__new__(contract)

    hints: dict = {}
    for klass in reversed(contract.__mro__):
        hints.update(getattr(klass, "__annotations__", {}))
    for name, annotation in hints.items():
        rendered = str(annotation)
        if "TreeMap" in rendered:
            setattr(instance, name, StorageDict())
        elif "DynArray" in rendered:
            setattr(instance, name, [])
        elif "bool" in rendered:
            setattr(instance, name, False)
        elif "u64" in rendered or "bigint" in rendered:
            setattr(instance, name, 0)
        else:
            setattr(instance, name, "")

    _gl.set_sender(sender)
    contract.__init__(instance, policy_json)
    return instance


def set_sender(address: str) -> None:
    _gl.set_sender(address)


def world() -> Runtime:
    """The scripted runtime, for arranging web/model fixtures in a test."""
    return _runtime


def call(contract, method: str, *args):
    """Invoke a public method by name."""
    return getattr(contract, method)(*args)


def read(contract, method: str, *args):
    """Invoke a view method and decode the JSON it returns."""
    raw = getattr(contract, method)(*args)
    return json.loads(raw)
