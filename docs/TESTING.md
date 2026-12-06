# Testing guide

## 0. Requirements

* Python 3.11+ (3.12 supported)
* `pytest` — the only dependency

```bash
python3 -m pip install -r requirements.txt
```

No network, no RPC, no wallet, no Docker, no GenVM SDK archive.

---

## 1. Three commands

```bash
python3 -m pytest -q                  # 114 tests
python3 samples/run_sample.py --all   # 5 scenarios + receipts
python3 scripts/check_contract.py     # compile + tests + samples, exit 0/1
```

---

## 2. The harness: real contract, simulated VM

`tests/harness.py` installs a fake `genlayer` module into `sys.modules` **before** the
contract is imported. Because `from genlayer import *` only needs the names `gl` and
`TreeMap`, the contract source is loaded **verbatim** — no copy, no fork.

| Simulated | Real contract code under test |
| --- | --- |
| `gl.Contract` + storage slots | `policy_from_json` |
| `gl.public.write` / `gl.public.view` | `subclaims_from_json`, `statement_of` |
| `gl.vm.UserError`, `gl.vm.Return` | `https_url`, `parse_json`, `text` |
| `gl.vm.run_nondet_unsafe` | `group_states`, `coverage_of`, `decide` |
| `gl.nondet.web.get` (fixture table) | `normalize_evidence` |
| `gl.nondet.exec_prompt` (labels chosen by the test) | the whole of `submit` / `verify` / views |
| `gl.message.sender_address` | |

Fixture table on `Runtime`:

| Field | Meaning |
| --- | --- |
| `web[url] = (status, body)` | document served for that URL |
| `classify[substring] = label` | model label for any claim containing that substring |
| `bad_quote` | force a quotation that is not in the document |
| `tamper` + `tamper_after` | swap the document **after** the leader has read it |
| `consensus = "no-quorum"` | simulate lost consensus |

---

## 3. Test matrix — 114 tests

| File | Count | Coverage |
| --- | --- | --- |
| `test_policy.py` | 23 | extra/missing keys, duplicate JSON keys, duplicate `source_id`/`host`, reference host mismatch, private hosts, IP literals, ports, path traversal, thresholds below 2 and above the group count, `max_attempts`, host case folding, `authoritative` type, empty `group` |
| `test_subclaims.py` | 15 | exact coverage, partial/extra/duplicate/unknown `source_id`, swapped URLs, `http` scheme, extra fields, control characters, blank and overlong claims, statement determinism |
| `test_decision.py` | 21 | decision order in both modes, `inconsistent` beating everything, missing/extra findings, group counting, incomplete groups, non-authoritative groups creating no group, coverage determinism |
| `test_lifecycle.py` | 20 | 64-hex deterministic record ID, initial state, `policy_hash`, duplicate submit, timestamp, metadata, pagination, verify, evidence, coverage before/after, history append and non-deletion, submitter rights, attempt limits, unknown records, history bounds |
| `test_adversarial.py` | 16 | HTTP 500, missing document, ungrounded quotation, garbage model output, prompt injection, 200 000-character body, tampering between leader and validator, lost quorum, malformed and forged consensus payloads, duplicate JSON keys, empty submissions, oversized claim totals, control characters in timestamps, userinfo URLs, policy immutability |
| `test_storage_conformance.py` | 8 | TreeMap slots never constructed in `__init__`, constructor writes scalars only, every `self.x =` target is class-declared, no forbidden or unspecialised storage types, harness reproduces GenVM's `TreeMap <- dict` assertion, canary for the original deploy error |
| `test_deployments.py` | 8 | register parses, Studionet/chain 61999 declared, submission scope is contract + policy, recorded SHA-256 matches the local files, at least one address, addresses are 40-hex, explorer/studio links carry the address, check_deployment.py exits 0 |
| `test_grounding.py` | 3 | an ungrounded `inconsistent` reply demotes to `insufficient` and yields `Pending` (never `Disputed`); a grounded `inconsistent` still yields `Disputed`; an ungrounded `supports` is demoted too |

Run a subset:

```bash
python3 -m pytest -q tests/test_decision.py
python3 -m pytest -q -k "history or coverage"
python3 -m pytest -q tests/test_adversarial.py -x
```

---

## 4. Samples

Each file in `samples/` holds `policy`, `subclaims`, `observed_at`, `metadata`,
`documents` (the scripted source documents), `classify` (the model labels) and `expect`
(the result a reviewer expects).

```bash
python3 samples/run_sample.py samples/04_quorum_minority_dissent.json
```

```
SAMPLE     04_quorum_minority_dissent
PURPOSE    Quorum mode: 2 of 3 groups reach min_support while 1 group refutes ...
RECORD     1c4a91b0671cd2e5c6b1cac1c33632cf3074fbddcabdc95eb079ea0f5df318be
MODE       quorum        ATTEMPTS 1
STATUS     Verified   REASON publisher group support threshold met
POLICY     204cf0c838bb8fe885dcb60ef96d145b1d61b3a64019c4aa4a876e8a04d12e6d
------------------------------------------------------------------------
COVERAGE   groups=3 supporting=2 refuting=1 incomplete=0
           min_support=2 (met)  min_refute=2 (not met)
------------------------------------------------------------------------
EVIDENCE
  alpha_handbook   supports      sha=4240c1bfaf84..
      quote: "Alpha operating handbook, revision 4. All r…"
  beta_register    supports      sha=0d01b1bfad99..
      quote: "Beta public register, entry 118. Dated Marc…"
  gamma_bulletin   contradicts   sha=68dd9dc5eb29..
      quote: "Gamma weekly bulletin. The March revision i…"
------------------------------------------------------------------------
HISTORY
  [0] Pending   attempts=0  not evaluated
  [1] Verified  attempts=1  publisher group support threshold met
------------------------------------------------------------------------
RESULT     PASS  (expectation met)
```

| Sample | Expectation |
| --- | --- |
| `01_verified_all_required` | `Verified` |
| `02_rejected_all_contradicted` | `Rejected` |
| `03_pending_unavailable_source` | `Pending`, one source `unavailable` |
| `04_quorum_minority_dissent` | `Verified` despite one refuting group |
| `05_disputed_contradiction` | `Disputed` |

Adding a sample: copy `01_*.json`, change `documents` / `classify` / `expect`, then run
`python3 samples/run_sample.py --all`.

---

## 5. Adding a test

```python
import json
import pytest
import harness
from conftest import policy, subclaims_json

mod = harness.load_contract()          # contract is loaded exactly once

def test_something():
    arrange_documents()                # from conftest: builds the two sample documents
    contract = harness.deploy(policy())
    record_id = contract.submit(subclaims_json(), "2026-02-14T09:30:00Z", "{}")
    with pytest.raises(harness.UserError, match="Attempt limit"):
        ...
```

`harness.read(contract, "get_record", id)` decodes the JSON a view method returns.

---

## 6. On-chain test guide (GenLayer Studio)

The offline suite does **not** replace a real consensus run. Run it against the deployed
contract:

* Network: **Studionet**, chain id **61999** (`0xf22f`)
* Address under test: [`0xB3f790A476EEf7B62E51b04f385E1d610F879A0c`](https://explorer-studio.genlayer.com/address/0xB3f790A476EEf7B62E51b04f385E1d610F879A0c) (grounding fix) — supersedes [`0x2e090fa3397560cB24eC8d91F2FB278bF15eEcdd`](https://explorer-studio.genlayer.com/address/0x2e090fa3397560cB24eC8d91F2FB278bF15eEcdd)
* Procedure: [`docs/DEPLOYMENT.md`](DEPLOYMENT.md) §4 — a 13-call smoke test with expected
  output for every step
* Register: [`deployments/studionet.json`](../deployments/studionet.json)

### Read-only checks (free, no wallet)

| # | Call | Expected on a fresh deployment |
| --- | --- | --- |
| 1 | `get_policy()` | compact, key-sorted policy JSON |
| 2 | `record_count()` | `"0"` |
| 3 | `list_records(0, 50)` | `"[]"` |
| 4 | `get_coverage(<id>)` | `""` before the first verification |
| 5 | `get_evidence(<id>)` | `"[]"` before the first verification |

### Write checks (wallet required, waits for consensus)

| # | Call | Expected |
| --- | --- | --- |
| 6 | `submit(subclaims_json, observed_at, metadata_json)` | 64-hex record ID |
| 7 | `get_record(id)` | `status: "Pending"`, `attempts: "0"` |
| 8 | `get_history(id, 0, 8)` | exactly 1 entry, `seq: "0"` |
| 9 | `verify(id)` | `Verified` \| `Rejected` \| `Disputed` \| `Pending` |
| 10 | `get_evidence(id)` | one finding per policy source |
| 11 | `get_coverage(id)` | coverage object with `support_met` / `refute_met` |
| 12 | `get_history(id, 0, 8)` | 2 entries, `seq` `"0"` then `"1"` |

Reproduce every step against address #2 (`{ADDR2}`). With the shipped `policy.json` the live result of step 9 is **`Pending`**, because
`alpha.example.org` and `beta.example.org` deliberately do not resolve: both sources come
back `unavailable`. That is the correct behaviour, not a fault — see
[`docs/DEPLOYMENT.md`](DEPLOYMENT.md) §5 for repointing the policy at real documents.

### Error paths worth exercising once

| Call | Expected message |
| --- | --- |
| `verify` from another address | `Only the submitter may request verification` |
| `verify` past `max_attempts` | `Attempt limit reached` |
| `get_history(id, 0, 9)` | `limit must be 1-8` |
| `list_records(0, 51)` | `limit must be 1-50` |
| `get_record("deadbeef")` | `Unknown record` |
| re-`submit`ing the same payload | `Record already exists` |

### After any change

```bash
python3 scripts/check_contract.py      # 114 offline tests must stay green
python3 scripts/check_deployment.py    # the register still matches the local source
```

Any difference between Studio and `samples/` is a difference in infrastructure or model
behaviour, not in application logic — the application logic is pinned by the 110 offline
tests above.
