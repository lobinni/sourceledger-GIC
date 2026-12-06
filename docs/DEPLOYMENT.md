# DEPLOYMENT.md — putting SourceLedger on Studionet

This is the full path from a clean checkout to a deployed, smoke-tested, recorded
Intelligent Contract.

**Submission scope is one file.** Everything else in this repository — tests, samples,
documentation, `deployments/`, `frontend/`, `frontend/` — stays local or on GitHub.
See [§7](#7-what-travels-and-what-stays).

---

## Current deployments

| Address | Status | Source |
| --- | --- | --- |
| [`0x2e090fa3397560cB24eC8d91F2FB278bF15eEcdd`](https://explorer-studio.genlayer.com/address/0x2e090fa3397560cB24eC8d91F2FB278bF15eEcdd) | superseded | `db1e1037…` (pre-fix) |
| [`0xB3f790A476EEf7B62E51b04f385E1d610F879A0c`](https://explorer-studio.genlayer.com/address/0xB3f790A476EEf7B62E51b04f385E1d610F879A0c) | deployed | `a853530f…` (grounding fix) |

Both are recorded in [`../deployments/studionet.json`](../deployments/studionet.json).
When you deploy again, append a new entry — never overwrite these.

## 1. Local gate (30 seconds)

```bash
python3 -m pip install -r requirements.txt
python3 scripts/check_contract.py      # compile + 114 tests + 5 samples
python3 scripts/check_deployment.py    # register vs local source digests
```

Both must exit 0. `check_contract.py` compiles `contracts/source_ledger.py` first, so a
syntax error never reaches Studio.

Record the digest you are about to deploy:

```bash
sha256sum contracts/source_ledger.py policy.json
```

---

## 2. Deploy in GenLayer Studio

1. Open <https://studio.genlayer.com> and create a new **Intelligent Contract**.
2. Paste the **whole** of `contracts/source_ledger.py`. Line 1 must stay:
   ```
   # { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
   ```
3. Constructor input — one argument only:

   | Field | Value |
   | --- | --- |
   | `policy_json` | the **decoded** contents of [`policy.json`](../policy.json), as a string starting with `{` and ending with `}` |

   Do not paste an argument array, do not escape by hand. Full constraints are in
   [`SUBMISSION.md`](SUBMISSION.md) §1.

4. Deploy and copy the **address** from the Explorer:
   `https://explorer-studio.genlayer.com/address/<address>`

Network: **Studionet**, chain id **61999** (`0xf22f`).

---

## 3. Record it

Append a new object to `deployments` in [`deployments/studionet.json`](../deployments/studionet.json):

```json
{
  "id": "studionet-sourceledger-03",
  "name": "SourceLedger",
  "address": "0x<the address from the Explorer>",
  "explorer_url": "https://explorer-studio.genlayer.com/address/0x<address>",
  "studio_url": "https://studio.genlayer.com/?import-contract=0x<address>",
  "status": "deployed",
  "contract_file": "contracts/source_ledger.py",
  "source_sha256": "<sha256sum output from §1>",
  "constructor": { "policy_json": "policy.json" },
  "deployment_tx": null,
  "deployed_at": null,
  "last_verified_call": null,
  "notes": ""
}
```

Never overwrite an existing entry — an old address stays valid for its own digest.
Then:

```bash
python3 scripts/check_deployment.py
```

---

## 4. On-chain smoke test

Free reads need no wallet. Writes need a wallet on Studionet and wait for consensus
(tens of seconds).

| # | Call | Arguments | Expected |
| --- | --- | --- | --- |
| 1 | `get_policy()` | — | policy JSON, keys sorted, compact (no pretty spacing) |
| 2 | `record_count()` | — | `"0"` |
| 3 | `list_records(0, 50)` | — | `"[]"` |
| 4 | `submit` | `subclaims_json`, `observed_at`, `metadata_json` | 64-hex record ID |
| 5 | `get_record(id)` | — | `status: "Pending"`, `attempts: "0"` |
| 6 | `get_coverage(id)` | — | `""` (empty — nothing verified yet) |
| 7 | `get_evidence(id)` | — | `"[]"` |
| 8 | `get_history(id, 0, 8)` | — | exactly 1 entry, `seq: "0"` |
| 9 | `verify(id)` | — | `Verified` / `Rejected` / `Disputed` / `Pending` |
| 10 | `get_evidence(id)` | — | one finding per policy source |
| 11 | `get_coverage(id)` | — | coverage object with `support_met` / `refute_met` |
| 12 | `get_history(id, 0, 8)` | — | 2 entries, `seq` `"0"` and `"1"` |
| 13 | `record_count()` | — | `"1"` |

Payloads for step 4 with the shipped `policy.json`:

```
subclaims_json =
[
  {"source_id": "alpha_handbook",
   "source_url": "https://alpha.example.org/handbook.txt",
   "claim": "The handbook lists a March revision."},
  {"source_id": "beta_register",
   "source_url": "https://beta.example.org/register.txt",
   "claim": "The register records a March revision."}
]

observed_at  = 2026-02-14T09:30:00Z
metadata_json = {"category": "smoke-test"}
```

**Expected live result with the shipped policy:** `Pending`, with
`alpha_handbook` and `beta_register` both reported `unavailable`. The example hosts
deliberately do not resolve — see [§5](#5-getting-a-real-verified).

Failure paths worth exercising once:

| Call | Expected |
| --- | --- |
| `verify` from a different address | `Only the submitter may request verification` |
| `verify` after `max_attempts` runs | `Attempt limit reached` |
| `get_history(id, 0, 9)` | `limit must be 1-8` |
| `list_records(0, 51)` | `limit must be 1-50` |
| `get_record("deadbeef")` | `Unknown record` |
| `submit` with the same payload twice | `Record already exists` |

---

## 5. Getting a real `Verified`

Repoint `policy.json` at two documents you control, keeping the rules:

* `host` and `reference_url` must share the same hostname;
* both sources keep distinct `group` values (you need two authoritative groups, so
  `min_support` / `min_refute` can only be `2`);
* `source_id` matches `[a-z][a-z0-9_]{0,63}` and is unique.

Then submit matching subclaims whose `source_url` equals the new `reference_url`
exactly, and `verify`. Re-run `sha256sum policy.json` and update `policy_sha256` in the
register.

---

## 6. Redeploying after a contract change

1. Edit `contracts/source_ledger.py`.
2. `python3 scripts/check_contract.py` — must be green.
3. `sha256sum contracts/source_ledger.py` — the digest changes, so the old entry in
   `deployments/studionet.json` keeps its own (now historical) `source_sha256`.
4. Deploy, append a **new** entry, run `scripts/check_deployment.py`.

If `check_deployment.py` reports a mismatch, the local file no longer matches what a
record says was deployed — that is the signal to investigate, not to edit the digest.

---

## 7. What travels and what stays

| Path | Travels to Studio? |
| --- | --- |
| `contracts/source_ledger.py` | **yes — the entire submission** |
| `policy.json` | as constructor input, pasted into `policy_json` |
| `deployments/`, `docs/`, `tests/`, `samples/`, `scripts/` | no — repository record |
| `frontend/` | no — future application API contract |
| `frontend/`, `index.html`, `frontend/public/` | no — documentation site |
| `package.json`, `vite.config.ts`, `tsconfig.json` | no — dossier tooling |
