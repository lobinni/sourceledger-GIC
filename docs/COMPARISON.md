# Architecture, feature and contract-content comparison

This document compares two projects:

* **Reference project (A)** — `alaminvyn/EvidenceTrust-GenLayer`: contract
  `contracts/evidence_trust.py`, a legacy whole-claim mode (v1) plus a scoped subclaim mode
  (v2), 8 public methods, 190 recorded tests, Studio samples for v2.
* **This project (B)** — *SourceLedger*: contract `contracts/source_ledger.py`,
  9 public methods, 114 offline tests, 5 reproducible scenarios.

B keeps the **problem model** of A — document-grounded claim verification with validator
consensus — while tightening the submission boundary, removing the legacy path entirely,
exposing evidence and coverage as readable products, and shipping tests, samples and
documentation a developer can run immediately.

---

## 1. Source architecture

| Aspect | A — reference | B — SourceLedger |
| --- | --- | --- |
| Submission file | `contracts/evidence_trust.py` | `contracts/source_ledger.py` |
| Contract files | 1, self-contained | 1, self-contained |
| Frontend in repo | none | none (`frontend/` is an API stub, never submitted) |
| Imports beyond stdlib | `genlayer` | `genlayer` |
| Pure functions (testable without the VM) | `canonical`, `require`, `text`, `parse_json`, `url`, `policy_from_json`, `scoped_subclaims`, `scoped_statement`, `scoped_decision` | `canonical`, `require`, `text`, `parse_json`, `as_object`, `https_url`, `digest_of`, `policy_from_json`, `subclaims_from_json`, `statement_of`, `group_states`, `coverage_of`, `decide`, `normalize_evidence`, `history_entry` |
| Nondeterministic boundary | `gl.vm.run_nondet_unsafe` | `gl.vm.run_nondet_unsafe` |
| Storage | `TreeMap[str, str]` | `TreeMap[str, str]` (5 trees: `records`, `evidence`, `history`, `index`, `policy`) |
| Wall-clock time | uses `datetime` | **none** — only a monotonic `seq`, for determinism |
| Policy after construction | immutable | immutable; every record stores its birth `policy_hash` |

**The most important structural difference.** A has two submission paths — `submit` for v1
and `submit_scoped` for v2 — and the policy must declare `verification_mode` to choose one.
B **removes the v1 path entirely**: there is no `submit(claim: str, source_urls: list[str], ...)`
and no caller-supplied headline. Every record is a bundle of source-bound subclaims.

---

## 2. Feature matrix

| Feature | A | B |
| --- | --- | --- |
| Immutable policy after constructor | ✅ | ✅ |
| Multiple sources, each with a publisher `group` | ✅ | ✅ |
| Per-source `authoritative` flag | ✅ | ✅ |
| `source_id` ↔ `reference_url` binding | ✅ (scoped mode only) | ✅ (**mandatory for every source**) |
| Subclaim coverage check (exactly one per source) | ✅ | ✅ |
| **Source-group coverage report returned to the caller** | ❌ (only implicit in the threshold) | ✅ `get_coverage()` |
| **Readable evidence: label + quotation + document sha256** | ⚠️ exists inside consensus, no read method | ✅ `get_evidence()` |
| **Append-only history with an absolute `seq`** | ✅ | ✅ |
| **Deterministic (content-addressed) record ID** | ✅ fingerprint | ✅ `sha256(statement‖observed_at‖metadata‖policy_hash‖mode)` |
| **Total record count** | ❌ (must be inferred from `list_records`) | ✅ `record_count()` |
| `all_required` mode | ✅ (v2 default) | ✅ |
| `quorum` mode tolerating minority dissent | ❌ | ✅ |
| Policy flag to disable the group threshold | ❌ | ✅ `require_group_coverage` |
| Configurable attempt limit | ❌ (fixed at 8) | ✅ `max_attempts`, 1–6 |
| `inconsistent` finding → `Disputed` | ✅ | ✅ |
| Quotation must actually appear in the document | ✅ | ✅ |
| Source bodies truncated at 48 000 bytes | ✅ | ✅ |
| Only the submitter may call `verify` | ✅ | ✅ |
| `get_history` 1–8, `list_records` 1–50 | ✅ | ✅ |
| Tests run offline without an SDK archive | ❌ | ✅ |
| Reproducible samples with a printed receipt | partial | ✅ |

---

## 3. Contract content, block by block

### 3.1 Constants

| Constant | A | B | Note |
| --- | --- | --- | --- |
| `MAX_SOURCES` | 6 | 6 | identical |
| `MAX_ATTEMPTS` | 8 (fixed) | 6 (configurable 1–6) | B lets you cap the budget |
| `MAX_BODY` | 48 000 bytes | 48 000 bytes | identical |
| quotation length | 600 | **400** | B tightens it to raise byte-match rates |
| `LABELS` | 5 labels | 5 labels | identical, same order |
| statement limit | 2 000 | **3 000** | B allows three sources instead of two |
| subclaim / total | 2 000 / 2 000 | **1 200 / 2 400** | B distributes the budget more evenly |

### 3.2 Policy JSON

**A**

```json
{"version": "...", "sources": [{"host", "group", "authoritative", "reference_url", "source_id"?}],
 "min_support": 2, "min_refute": 2, "verification_mode": "all_required_subclaims"?}
```

`verification_mode` is optional (v1 has no such field). `source_id` only appears in scoped
mode. `reference_url` may be empty in v1.

**B**

```json
{"version": "...", "mode": "all_required" | "quorum",
 "sources": [{"source_id", "host", "group", "authoritative", "reference_url"}],
 "min_support": 2, "min_refute": 2, "max_attempts": 4, "require_group_coverage": true}
```

**Exactly 7 keys** are required, `source_id` and `reference_url` are present on every
source, and `mode` cannot be omitted. Any extra key is rejected with
`Invalid policy fields`. A ready-to-paste copy lives at `policy.json`.

### 3.3 Method table

| A | B | Difference |
| --- | --- | --- |
| `constructor(policy_json)` | `__init__(policy_json)` | same |
| `submit(claim, source_urls, observed_at, metadata_json)` | — | **removed in B** |
| `submit_scoped(subclaims_json, observed_at, metadata_json)` | `submit(subclaims_json, observed_at, metadata_json)` | B merges them and drops the `scoped` prefix |
| `verify(record_id)` | `verify(record_id)` | same |
| `get_record(record_id)` | `get_record(record_id)` | same |
| — | `get_evidence(record_id)` | **new** |
| — | `get_coverage(record_id)` | **new** |
| `get_policy()` | `get_policy()` | same |
| `get_history(record_id, offset, limit)` | `get_history(...)` | same |
| `list_records(offset, limit)` | `list_records(...)` | same |
| — | `record_count()` | **new** |

### 3.4 Decision order

**A (v2)** — five steps: internal inconsistency or mixed supported/refuted → `Disputed`;
missing evidence → `Pending`; every subclaim supported **and** enough publisher groups →
`Verified`; every subclaim contradicted **and** enough groups → `Rejected`; otherwise
`Pending`.

**B** — the same order, split by mode:

```
1. any source 'inconsistent'              → Disputed   (both modes)
2a. all_required:
      all subclaims supports  + coverage   → Verified
      all subclaims contradicts + coverage → Rejected
      supports mixed with contradicts      → Disputed
      otherwise                           → Pending
2b. quorum:
      support_met AND refute_met           → Disputed
      support_met                          → Verified  (dissent below threshold still recorded)
      refute_met                           → Rejected
      otherwise                            → Pending
```

The substantive difference: **`quorum` exists**. In A a single refuting group always drags
the record to `Pending`/`Disputed` because every subclaim must be `supports` uniformly. In B
a minority dissent does not veto the result, but it remains fully visible in `evidence` and
`coverage` so the reader can weigh it themselves.

### 3.5 Evidence and history

Both store records as JSON in a `TreeMap`. Differences:

* **A** has no dedicated evidence read method — findings live in the consensus payload and
  (per the repository description) in history entries. **B** splits `evidence` into its own
  tree behind `get_evidence()`, where every element always carries `source_url`, `label`,
  `quote` and `content_sha256`.
* **B** adds `coverage` to the record (an empty string before the first verification), so
  `get_coverage()` works without the caller recomputing anything.
* **B** records no wall-clock time in history — only `seq`, `status`, `reason`, `attempts`,
  `mode`, `policy_hash`, `observed_at`. The reason: a timestamp would make executions differ
  between validators. `observed_at` is sender-supplied and format-validated.

---

## 4. Consensus

Both use the same shape:

```
leader_fn():    fetch each designated document → LLM classification → finding list
validator_fn(): fetches again, classifies again, compares the leader's ENTIRE
                finding list as canonical JSON (label + quote + content_sha256)
run_nondet_unsafe(leader_fn, validator_fn)
```

Small differences in **B**:

1. The validator compares the **whole normalised finding list**, not loose individual
   fields — one character off in a quotation is enough to reject.
2. A grounding failure (quotation not present in the body) is **demoted to `insufficient`
   instead of crashing**: the record stays `Pending` rather than failing the transaction.
3. The return of `run_nondet_unsafe` is checked for both `str` and `gl.vm.Return` before
   parsing, so the contract does not depend on how the SDK wraps calldata.

Neither appends history when consensus fails — B proves this with
`test_document_tampered_between_leader_and_validator_aborts` and
`test_absent_quorum_aborts_without_history`.

---

## 5. Test suite

| | A | B |
| --- | --- | --- |
| Cases | 190 (102 legacy + 88 scoped) | 114 |
| Dependencies to run tests | official SDK + ~129 MiB runner archive, `scripts/prepare_sdk.py` | **pytest only** |
| Network / RPC / wallet / Docker | not after SDK preparation | never, from a cold checkout |
| GenVM | real SDK with mocked web/model responses | `tests/harness.py` stand-in for `genlayer` |
| Lint | Ruff + GenVM linter + ABI checks | `py_compile` (stage 1 of `check_contract.py`) |
| Reproducible samples | `examples/studio/v2/{policy,constructor-args,cases}.json` | `samples/*.json` + `run_sample.py` printing receipts |

B covers: policy validation (23), subclaim binding (15), decision and coverage (21),
record lifecycle (20), failure paths and attacks (16), storage conformance (8),
deployment register (8) and grounding (3).
record lifecycle (20), failure paths and attacks (16), storage conformance (8),
deployment register (7) and grounding (3).
record lifecycle (22), failure paths and attacks (17), storage conformance (8), deployment register (7), grounding (3).

---

## 6. Submission boundary

| | A | B |
| --- | --- | --- |
| File to submit | `contracts/evidence_trust.py` | `contracts/source_ledger.py` |
| Policy pasted into a field | yes | yes (`docs/SUBMISSION.md`, source `policy.json`) |
| Escaped `constructor-args.json` needed | yes (JSON array editor) | only if the editor demands an array |
| Frontend involved in submission | no | no, and `frontend/` is explicitly out of scope |

---

## 7. What B deliberately does **not** claim

* It does not cryptographically authenticate publishers or prove that groups are independent.
* It does not discover conflicting sources beyond those declared in the policy.
* It does not render JavaScript, or read PDFs, screenshots, logins or paywalls.
* It implements no appeal or finality — that is the GenLayer protocol, not the contract.
* It cannot prove that a live validator committee agrees: the 114 tests run against a
  simulated GenVM.
