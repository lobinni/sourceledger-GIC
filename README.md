# SourceLedger — GenLayer Intelligent Contract for source-bound claim verification

**Version 1.1.0** · last updated 2026-12-06 · revision `a853530f…` · **114 tests** · **2 deployments on Studionet**

> SourceLedger is a pure GenLayer Intelligent Contract that verifies claims made of several subclaims, binds each one to a single designated document in the policy, records evidence, reports source-group coverage and keeps an append-only history. 

---

## Last updated

**Version 1.1.0 — 2026-12-06** · source SHA-256 `a853530fe421d60ceae15df8fbd19cd307105c36c07a3aba1a1e9f4894fd342e`
· version of record: [`VERSION`](VERSION)

> `policy.json` carries its own, unrelated `"version": "1.0.0"` — that is the *policy*
> version, not the contract version.

### v1.1.0 — 2026-12-06 — grounding fix + second deployment

* **Fix (review feedback).** An `inconsistent` model reply whose quotation is **not**
  in the fetched document no longer produces a `Disputed` record. Grounding failure now
  demotes *any* label to `insufficient`, so the record stays `Pending`.
* Added `intelligent/tests/test_grounding.py` — 3 tests: the reported fault, a guard that
  a *grounded* `inconsistent` still disputes, and ungrounded `supports`.
* Recorded the second Studionet deployment
  [`0xB3f790A476EEf7B62E51b04f385E1d610F879A0c`](https://explorer-studio.genlayer.com/address/0xB3f790A476EEf7B62E51b04f385E1d610F879A0c)
  as `deployed` with `source_confirmed: false`; [`0x2e090fa3…`](https://explorer-studio.genlayer.com/address/0x2e090fa3397560cB24eC8d91F2FB278bF15eEcdd)
  moved to `superseded` with `superseded_by_source_sha256`.
* `scripts/check_deployment.py` now reports `superseded` entries as informational and
  `--strict` passes — the register has no open slots.
* Added `tests/test_deployments.py` (8 tests) so a wrong digest, a malformed
  address or an unfilled slot fails the suite.
* Corrected the per-file test counts published in the docs (23 / 15 / 21 / 20 / 16 / 8 /
  8 / 3 = **114**).
* README rewritten with a workflow and a *what you should see* section.

### v1.0.1 — storage conformance

* **Fix (deploy error).** `__init__` no longer assigns `{}` to `TreeMap` slots; GenVM
  aborts with `AssertionError: Is right the same storage type? TreeMap <- dict`.
  Only scalar slots (`policy`, `next_id`) are written by the constructor.
* Added `intelligent/tests/test_storage_conformance.py` (8 tests); the harness now
  reproduces GenVM's type assertion instead of masking it.
* `fetch()` tolerates a response without `status_code`, so an absent field can no longer
  mark every source `unavailable`.

### v1.0.0 — initial

* `contracts/source_ledger.py`: 9 public methods, `all_required` and `quorum` modes,
  source-group coverage, evidence records, append-only history.
* `policy.json`, 5 reproducible samples, offline GenVM harness, full docs set.
---

## Repository layout

```
.
├── intelligent/                        ← EVERYTHING ABOUT THE CONTRACT TO SUBMIT
│   ├── README.md                       ← guide for this folder (start here)
│   ├── contracts/source_ledger.py      ← THE ENTIRE SUBMISSION (one self-contained file)
│   ├── policy.json                     ← constructor input for the policy_json argument
│   ├── deployments/                    ← studionet.json register + README
│   ├── docs/                           ← DEPLOYMENT · SUBMISSION · COMPARISON
│   │                                     ARCHITECTURE · API · TESTING
│   ├── tests/                          ← 114 tests, fully offline
│   ├── samples/                        ← 5 scenarios + run_sample.py
│   ├── scripts/                        ← check_contract.py · check_deployment.py
│   └── requirements.txt                ← pytest only
```

---

## How it works

```
constructor(policy_json)
        │  validate → store an immutable policy (7 keys, 5 keys per source)
        ▼
submit(subclaims_json, observed_at, metadata_json)
        │  exactly one subclaim pinned to each policy source
        │  record_id = sha256(statement ‖ observed_at ‖ metadata ‖ policy_hash ‖ mode)
        ▼
   Pending   attempts=0 · coverage="" · evidence="[]" · history=[seq 0]
        │
        ▼  verify(record_id)          creator only, attempts < max_attempts
        │
        │  ── nondeterministic boundary · Optimistic Democracy ─────────────
        │  leader:     fetch each document → exec_prompt → finding list
        │  validator:  fetch again, classify again, compare the whole list
        │              as canonical JSON (label + quotation + content_sha256)
        │  failure  →  UserError, NOTHING written, record left untouched
        │  ────────────────────────────────────────────────────────────────
        ▼
   normalize_evidence → decide() → coverage_of()
        ▼
   Verified │ Rejected │ Disputed │ Pending          (attempts += 1)
        + evidence[record_id] = findings
        + record.coverage     = coverage JSON
        + history[record_id] += {seq, status, reason, attempts, mode, policy_hash}
        ▼
get_record · get_evidence · get_coverage · get_history · list_records · record_count
```

Decision order: any `inconsistent` finding → `Disputed` first; then `all_required`
demands every subclaim supported (or every one contradicted) **plus** the group
thresholds, while `quorum` only needs `min_support` and keeps minority dissent visible.

---

## Deployed on Studionet

| # | Contract | Network | Chain | Address | Source revision | Status |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | SourceLedger (pre-fix) | Studionet | 61999 | [`0x2e090fa3397560cB24eC8d91F2FB278bF15eEcdd`](https://explorer-studio.genlayer.com/address/0x2e090fa3397560cB24eC8d91F2FB278bF15eEcdd) | `db1e1037…` | **superseded** |
| 2 | SourceLedger | Studionet | 61999 | [`0xB3f790A476EEf7B62E51b04f385E1d610F879A0c`](https://explorer-studio.genlayer.com/address/0xB3f790A476EEf7B62E51b04f385E1d610F879A0c) | `a853530f…` | **deployed** (`source_confirmed: false`) |

* Explorer: <https://explorer-studio.genlayer.com> · Studio: <https://studio.genlayer.com>
* Register: [`deployments/README.md`](deployments/README.md)
* Local source digest: `a853530fe421d60ceae15df8fbd19cd307105c36c07a3aba1a1e9f4894fd342e`

---

## Quick start

Requires Python 3.11+ (3.12 recommended). No RPC, no wallet, no Docker, no network.
**Every command below runs from `intelligent/`.**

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

| Command | Expected output | Meaning |
| --- | --- | --- |
| `python3 -m pytest -q` | `114 passed in 0.3Xs` | every test green, zero failures, zero skips |
| `python3 samples/run_sample.py --all` | `samples: 5 run, 0 failed` | all five scenarios matched their `expect` block |
| `python3 scripts/check_contract.py` | `check_contract: all stages passed` | source compiles, tests pass, samples pass |
| `python3 scripts/check_deployment.py --strict` | `check_deployment: register matches the local source tree` | local digests match the register, no missing address |

Each sample run also prints a **receipt**: record ID, status and reason, a `COVERAGE`
block (`min_support=2 (met) / min_refute=2 (not met)`), an `EVIDENCE` block with the
label, quotation and `sha256` per source, and a `HISTORY` block ending in
`RESULT     PASS  (expectation met)`.

### In GenLayer Studio

Paste `contracts/source_ledger.py`, put the decoded contents of
`intelligent/policy.json` into the `policy_json` string argument, deploy, then step
through [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md) §4:

1. **Before any write** — `get_policy()` returns compact, key-sorted policy JSON;
   `record_count()` returns `"0"`; `list_records(0, 50)` returns `"[]"`.
2. **After `submit`** — a 64-hex record ID; `get_record` shows `status: "Pending"`,
   `attempts: "0"`; `get_coverage` returns `""`; `get_evidence` returns `"[]"`;
   `get_history(id, 0, 8)` has exactly one entry at `seq: "0"`.
3. **After `verify`** — a status of `Verified` / `Rejected` / `Disputed` / `Pending`;
   `get_evidence` returns one finding per source; `get_coverage` returns the group
   report; `get_history` now has two entries (`seq` `"0"` then `"1"`);
   `record_count()` is `"1"`.
4. **With the shipped `policy.json`** expect **`Pending`** with both sources reported
   `unavailable` — `alpha.example.org` and `beta.example.org` deliberately do not
   resolve. That is correct behaviour, not a fault; see
   [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md) §5 to repoint
   the policy at real documents and obtain `Verified`.

If anything above differs, the offline suite is the arbiter: the application logic is
already pinned by the 114 tests, so a mismatch means infrastructure or model behaviour.

---

## API summary

| Method | Kind | Purpose |
| --- | --- | --- |
| `__init__(policy_json)` | write | validates and stores an immutable policy |
| `submit(subclaims_json, observed_at, metadata_json)` | write | creates a `Pending` record, returns the record ID |
| `verify(record_id)` | write | runs consensus, returns `Verified/Disputed/Rejected/Pending` |
| `get_record(record_id)` | view | the record as JSON |
| `get_evidence(record_id)` | view | per-subclaim evidence (label, quote, sha256) |
| `get_coverage(record_id)` | view | source-group coverage report |
| `get_policy()` | view | canonical policy JSON |
| `get_history(record_id, offset, limit)` | view | append-only history, `limit` 1–8 |
| `list_records(offset, limit)` | view | record IDs, `limit` 1–50 |
| `record_count()` | view | total number of records |

Statuses: `Pending` → `Verified` / `Rejected` / `Disputed` / `Pending`.

---

## Deploying

Copy the contents of **`policy.json`** into the Studio constructor input
named **`policy_json`** — as a *string*, starting with `{` and ending with `}`. Do not
paste an array, do not add transport escaping.

Full procedure: [`/docs/DEPLOYMENT.md`](/docs/DEPLOYMENT.md).
Submission-only checklist: [`/docs/SUBMISSION.md`](/docs/SUBMISSION.md).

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
| [`README.md`](intelligent/README.md) | **guide to the contract folder** |
| [`deployments/README.md`](deployments/README.md) | deployment register |

---

## Honest boundaries

* A `Verified` result means *the designated documents support the subclaim and the policy
  thresholds are met* — **not** that several independent publishers confirmed the same fact.
* Source authority and publisher independence are **configuration decisions**, not facts
  the contract proves.
* The contract does not authenticate publishers, discover every conflicting source, or
  render JavaScript, PDFs, screenshots, logins or paywalls.
* `observed_at` is a user assertion, not a historical snapshot.
* The offline suite proves the application logic, not that a live validator committee will
  agree. An application-level `Verified` is not protocol finality.

No LICENSE file is supplied — choose a license before allowing unrestricted reuse.
