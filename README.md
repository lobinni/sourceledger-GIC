# intelligent/ — the SourceLedger Intelligent Contract

Everything about the GenLayer Intelligent Contract that gets submitted. There is no user
interface in this folder: the interface lives in [`../frontend/`](../frontend/) and is
**never** part of a submission.

**Version 1.1.0 · last updated 2026-12-06 · source SHA-256 `a853530f…` · 114 tests ·
2 deployments on Studionet** — version of record: [`VERSION`](VERSION).

> SourceLedger verifies claims made of several subclaims, binds each one to a single
> designated document in the policy, records evidence, reports source-group coverage and
> keeps an append-only history. Submitting this folder means sending one file.

---

## What is in here

| Path | What it is | Submitted? |
| --- | --- | --- |
| [`contracts/source_ledger.py`](contracts/source_ledger.py) | **the entire submission** — one self-contained contract, 9 public methods | **yes** |
| [`policy.json`](policy.json) | constructor input for the `policy_json` argument | as a pasted string |
| [`VERSION`](VERSION) | contract version of record | no |
| [`deployments/`](deployments/README.md) | deployment register: addresses, network, source digests | no |
| [`docs/`](docs/) | DEPLOYMENT · SUBMISSION · COMPARISON · ARCHITECTURE · TESTING · API | no |
| [`tests/`](tests/) | 114 offline tests over a GenVM stand-in | no |
| [`samples/`](samples/) | 5 reproducible scenarios + `run_sample.py` | no |
| [`scripts/`](scripts/) | `check_contract.py` · `check_deployment.py` | no |
| [`requirements.txt`](requirements.txt) | `pytest` only | no |

**Submission scope is exactly `contracts/source_ledger.py`.** Full checklist:
[`docs/SUBMISSION.md`](docs/SUBMISSION.md).

> `policy.json` carries `"version": "1.0.0"` — that is the *policy* version, unrelated to
> the contract version above.

---

## How it works

```
constructor(policy_json)      validate → store an immutable policy (7 keys, 5 per source)
        ▼
submit(subclaims_json, observed_at, metadata_json)
        one subclaim pinned per policy source
        record_id = sha256(statement ‖ observed_at ‖ metadata ‖ policy_hash ‖ mode)
        ▼
   Pending   attempts=0 · coverage="" · evidence="[]" · history=[seq 0]
        ▼
verify(record_id)             creator only, attempts < max_attempts
        ── nondeterministic boundary · Optimistic Democracy ─────────────
        leader:     fetch each document → exec_prompt → finding list
        validator:  fetch again, classify again, compare the whole list as
                    canonical JSON (label + grounded quotation + content_sha256)
        failure  →  UserError, NOTHING written, record left untouched
        ────────────────────────────────────────────────────────────────
        ▼
normalize_evidence → decide() → coverage_of()
        ▼
   Verified │ Rejected │ Disputed │ Pending          (attempts += 1)
        + evidence · + coverage · + one history entry (seq++)
        ▼
get_record · get_evidence · get_coverage · get_history · list_records · record_count
```

Decision order: any `inconsistent` finding → `Disputed` first. Then `all_required`
requires every subclaim supported (or every one contradicted) **plus** the publisher-group
thresholds, while `quorum` only needs `min_support` and keeps minority dissent visible in
the evidence. A quotation that is not in the document always demotes the finding to
`insufficient` — grounding decides the label.

---

## Quick start — run from this folder

Requires Python 3.11+ (3.12 recommended). No RPC, no wallet, no Docker, no network.

```bash
cd intelligent

python3 -m pip install -r requirements.txt   # installs pytest only
python3 -m pytest -q                         # 114 tests, fully offline
python3 samples/run_sample.py --all          # 5 scenarios, prints receipts
python3 scripts/check_contract.py            # compile + tests + samples
python3 scripts/check_deployment.py --strict # register vs local source, no open slots
```

---

## What you should see after following the instructions

### In the terminal

| Command | Expected output |
| --- | --- |
| `python3 -m pytest -q` | `114 passed in 0.3Xs` |
| `python3 samples/run_sample.py --all` | `samples: 5 run, 0 failed` |
| `python3 scripts/check_contract.py` | `check_contract: all stages passed` |
| `python3 scripts/check_deployment.py --strict` | `check_deployment: register matches the local source tree` |

Each sample also prints a **receipt**: record ID, status and reason, a `COVERAGE` block
(`min_support=2 (met)` / `min_refute=2 (not met)`), an `EVIDENCE` block with the label,
quotation and `sha256` per source, a `HISTORY` block, and
`RESULT     PASS  (expectation met)`.

### In GenLayer Studio

Paste [`contracts/source_ledger.py`](contracts/source_ledger.py), put the **decoded**
contents of [`policy.json`](policy.json) into the `policy_json` string argument, deploy,
then follow [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md) §4:

1. **Before any write** — `get_policy()` returns compact, key-sorted JSON;
   `record_count()` is `"0"`; `list_records(0, 50)` is `"[]"`.
2. **After `submit`** — a 64-hex record ID; `get_record` shows `Pending` /
   `attempts: "0"`; `get_coverage` is `""`; `get_evidence` is `"[]"`;
   `get_history(id, 0, 8)` holds exactly one entry at `seq: "0"`.
3. **After `verify`** — one of `Verified` / `Rejected` / `Disputed` / `Pending`;
   `get_evidence` returns one finding per source; `get_coverage` returns the group
   report; `get_history` holds two entries (`"0"` then `"1"`); `record_count()` is `"1"`.
4. **With the shipped `policy.json`** expect **`Pending`** with both sources
   `unavailable` — `alpha.example.org` and `beta.example.org` deliberately do not
   resolve. That is correct behaviour; see [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md) §5
   to repoint the policy at real documents and obtain `Verified`.

---

## Tests — 114

| File | Count | Focus |
| --- | --- | --- |
| `tests/test_policy.py` | 23 | immutable policy: extra/missing/duplicate keys, host and URL grammar, thresholds, `max_attempts` |
| `tests/test_subclaims.py` | 15 | exactly one subclaim per source, swapped URLs, control characters, statement determinism |
| `tests/test_decision.py` | 21 | decision order in both modes, `inconsistent` precedence, group coverage arithmetic |
| `tests/test_lifecycle.py` | 20 | deterministic record ID, submit/verify/history, permissions, attempt limits, pagination |
| `tests/test_adversarial.py` | 16 | HTTP 500, missing documents, ungrounded quotations, prompt injection, tampering, forged payloads |
| `tests/test_storage_conformance.py` | 8 | GenVM owns the `TreeMap` slots; `__init__` must not construct them |
| `tests/test_deployments.py` | 8 | register digests, addresses, explorer links, no open slots |
| `tests/test_grounding.py` | 3 | an ungrounded `inconsistent` reply is `insufficient`, never `Disputed` |

The harness (`tests/harness.py`) installs a fake `genlayer` module before the contract is
imported, so the contract runs **verbatim** with nothing but CPython — no SDK archive, no
network. Everything above the nondeterministic boundary is real contract code.

---

## Samples — 5

| Sample | Expectation |
| --- | --- |
| `samples/01_verified_all_required.json` | `Verified` |
| `samples/02_rejected_all_contradicted.json` | `Rejected` |
| `samples/03_pending_unavailable_source.json` | `Pending`, one source `unavailable` |
| `samples/04_quorum_minority_dissent.json` | `Verified` despite one refuting group |
| `samples/05_disputed_contradiction.json` | `Disputed` |

Each file holds `policy`, `subclaims`, `observed_at`, `metadata`, `documents`, `classify`
and `expect`. Add one by copying `01_*.json` and changing those blocks.

---

## Deployments

| # | Address | Source revision | Status |
| --- | --- | --- | --- |
| 1 | [`0x2e090fa3397560cB24eC8d91F2FB278bF15eEcdd`](https://explorer-studio.genlayer.com/address/0x2e090fa3397560cB24eC8d91F2FB278bF15eEcdd) | `db1e1037…` | **superseded** |
| 2 | [`0xB3f790A476EEf7B62E51b04f385E1d610F879A0c`](https://explorer-studio.genlayer.com/address/0xB3f790A476EEf7B62E51b04f385E1d610F879A0c) | `a853530f…` | **deployed** (`source_confirmed: false`) |

Network: **Studionet**, chain id **61999** (`0xf22f`).
Register and procedure: [`deployments/README.md`](deployments/README.md).

---

## Documentation

| Document | Contents |
| --- | --- |
| [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md) | deploy, record, 13-call smoke test, verify, redeploy |
| [`docs/SUBMISSION.md`](docs/SUBMISSION.md) | **submit exactly one file** |
| [`docs/COMPARISON.md`](docs/COMPARISON.md) | diff against the reference project |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | design invariants and threat model |
| [`docs/API.md`](docs/API.md) | complete method reference |
| [`docs/TESTING.md`](docs/TESTING.md) | 114 tests + on-chain test guide |
| [`deployments/README.md`](deployments/README.md) | deployment register |

---

## Honest boundaries

* `Verified` means *the designated documents support the subclaim and the policy
  thresholds are met* — not that several independent publishers confirmed the same fact.
* Source authority and publisher independence are configuration decisions, not facts this
  contract proves.
* No publisher authentication, no discovery of conflicting sources beyond the policy, no
  JavaScript/PDF/screenshot/login/paywall rendering.
* `observed_at` is a user assertion, not a historical snapshot.
* The offline suite proves the application logic, not that a live validator committee will
  agree. An application-level `Verified` is not protocol finality.

Repository root: [`../README.md`](../README.md) · interface boundary:
[`../frontend/README.md`](../frontend/README.md).
