# SourceLedger — GenLayer Intelligent Contract for source-bound claim verification

SourceLedger is a **pure GenLayer Intelligent Contract** written in Python for GenVM.
It verifies claims made of multiple subclaims, binds **each subclaim to exactly one
designated document in the policy**, records evidence, reports source-group coverage, and
keeps an append-only verification history.

> **Two folders, one submission.**
> Everything about the Intelligent Contract — the contract itself, its policy, tests,
> samples, docs and deployment records — lives in **[`intelligent/`](intelligent/)**.
> Everything interface-shaped lives in **[`frontend/`](frontend/)**.
> **The entire submission to GenLayer Studio is one file:
> [`intelligent/contracts/source_ledger.py`](intelligent/contracts/source_ledger.py).**
> Nothing in `frontend/` is ever submitted.

---

## Repository layout

```
.
├── intelligent/                        ← EVERYTHING ABOUT THE CONTRACT TO SUBMIT
│   ├── contracts/
│   │   └── source_ledger.py            ← THE ENTIRE SUBMISSION (one self-contained file)
│   ├── policy.json                     ← constructor input for the policy_json argument
│   ├── deployments/
│   │   ├── README.md                   ← deployment register and how to extend it
│   │   └── studionet.json              ← addresses, network, source digests
│   ├── docs/
│   │   ├── DEPLOYMENT.md               ← deploy → record → smoke-test → verify
│   │   ├── SUBMISSION.md               ← how to submit exactly one file
│   │   ├── COMPARISON.md               ← architecture / feature / contract-content diff
│   │   ├── ARCHITECTURE.md             ← design invariants and threat model
│   │   ├── API.md                      ← 9 methods, data shapes, error messages
│   │   └── TESTING.md                  ← tests, harness, on-chain test guide
│   ├── tests/                          110 tests, fully offline
│   ├── samples/                        5 scenarios + run_sample.py
│   ├── scripts/                        check_contract.py · check_deployment.py
│   └── requirements.txt                ← pytest only
│
```

---

## Deployed on Studionet

| # | Contract | Network | Chain | Address | Status |
| --- | --- | --- | --- | --- | --- |
| 1 | SourceLedger | Studionet | 61999 | [`0x2e090fa3397560cB24eC8d91F2FB278bF15eEcdd`](https://explorer-studio.genlayer.com/address/0x2e090fa3397560cB24eC8d91F2FB278bF15eEcdd) | deployed |
| 2 | SourceLedger (second) | Studionet | 61999 | *not supplied* | `address-not-supplied` |

* Explorer: <https://explorer-studio.genlayer.com> · Studio: <https://studio.genlayer.com>
* Register: [`intelligent/deployments/README.md`](intelligent/deployments/README.md)
* Source digest: `db1e103765b00d7a6530442c41e6a54e35421b0e2d7546ae8f73430e88f20f75`

---

## Quick start

Requires Python 3.11+ (3.12 recommended). No RPC, no wallet, no Docker, no network.
**All commands below run from `intelligent/`.**

```bash
cd intelligent

python3 -m pip install -r requirements.txt   # installs pytest only

python3 -m pytest -q                         # 110 tests, fully offline
python3 samples/run_sample.py --all          # 5 scenarios, prints receipts
python3 scripts/check_contract.py            # compile + tests + samples
python3 scripts/check_deployment.py          # deployment register vs source
```

Expected output:

```
110 passed in 0.30s
...
samples: 5 run, 0 failed
check_contract: all stages passed
check_deployment: register matches the local source tree
```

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

Copy the contents of **`intelligent/policy.json`** into the Studio constructor input named
**`policy_json`** — as a *string*, starting with `{` and ending with `}`. Do not paste an
array, do not add transport escaping.

Full procedure, including the 13-call on-chain smoke test:
[`intelligent/docs/DEPLOYMENT.md`](intelligent/docs/DEPLOYMENT.md).
Submission-only checklist: [`intelligent/docs/SUBMISSION.md`](intelligent/docs/SUBMISSION.md).

---

## Two verification modes

* **`all_required`** — *every* subclaim must be `supports` **and** the authoritative
  publisher groups must reach `min_support` before the record becomes `Verified`.
* **`quorum`** — only `min_support` supporting groups are required. Dissent from fewer than
  `min_refute` groups is tolerated and stays fully visible in evidence and coverage.

In both modes an `inconsistent` finding always produces `Disputed` first.

---

## Documentation

| Document | Contents |
| --- | --- |
| [`intelligent/docs/DEPLOYMENT.md`](intelligent/docs/DEPLOYMENT.md) | deploy, record, smoke-test, verify, redeploy |
| [`intelligent/docs/SUBMISSION.md`](intelligent/docs/SUBMISSION.md) | **submit exactly one file** |
| [`intelligent/docs/COMPARISON.md`](intelligent/docs/COMPARISON.md) | diff against the reference project |
| [`intelligent/docs/ARCHITECTURE.md`](intelligent/docs/ARCHITECTURE.md) | design invariants and threat model |
| [`intelligent/docs/API.md`](intelligent/docs/API.md) | complete method reference |
| [`intelligent/docs/TESTING.md`](intelligent/docs/TESTING.md) | 110 tests + on-chain test guide |
| [`intelligent/deployments/README.md`](intelligent/deployments/README.md) | deployment register |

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
