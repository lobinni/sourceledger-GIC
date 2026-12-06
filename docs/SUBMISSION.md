# SUBMISSION.md — Deploying to GenLayer Studio

The entire submission scope of this repository is **one file**:

```
contracts/source_ledger.py
```

No frontend, no scripts, no tests, no samples travel with it. Everything under
`frontend/` is **outside the submission scope**.

---

## 0. Local preparation (optional, ~30 seconds)

```bash
python3 -m pip install -r requirements.txt
python3 scripts/check_contract.py
```

The gate must print `check_contract: all stages passed` before you submit.

---

## 1. Deploy the contract

In GenLayer Studio:

1. Create a new contract and choose **Python / Intelligent Contract**.
2. Paste the **entire** contents of `contracts/source_ledger.py` into the editor.
   Keep line 1 exactly as it is:
   ```
   # { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
   ```
3. The constructor takes **exactly one** positional argument: `policy_json` (a string).

### Constructor input — `policy_json`

Copy the contents of **`policy.json`** from the repository root and paste them into the
`policy_json` field as a **string** that starts with `{` and ends with `}`:

```json
{
  "version": "1.0.0",
  "mode": "all_required",
  "min_support": 2,
  "min_refute": 2,
  "max_attempts": 4,
  "require_group_coverage": true,
  "sources": [
    {
      "source_id": "alpha_handbook",
      "host": "alpha.example.org",
      "group": "alpha-press",
      "authoritative": true,
      "reference_url": "https://alpha.example.org/handbook.txt"
    },
    {
      "source_id": "beta_register",
      "host": "beta.example.org",
      "group": "beta-press",
      "authoritative": true,
      "reference_url": "https://beta.example.org/register.txt"
    }
  ]
}
```

> ⚠️ Paste the **decoded object**, never an argument array such as
> `["{\"version\": ...}"]`, and never escape it by hand.
>
> If the Studio editor insists on an escaped JSON argument list, keep the structure that
> editor expects — only the *inner* value is the policy.

The policy must contain **exactly these 7 keys**; an extra or missing key is rejected with
`Invalid policy fields`.

| Key | Constraint |
| --- | --- |
| `version` | string, 1–64 characters, no control characters |
| `mode` | `all_required` or `quorum` |
| `sources` | list of 2–6 sources |
| `min_support` | int in `[2, number of authoritative groups]` |
| `min_refute` | int in `[2, number of authoritative groups]` |
| `max_attempts` | int in `[1, 6]` |
| `require_group_coverage` | boolean |

Each source must contain **exactly these 5 keys**: `source_id`, `host`, `group`,
`authoritative`, `reference_url`.

* `source_id` matches `[a-z][a-z0-9_]{0,63}` and must be unique.
* `host` is a public ASCII hostname with no port, no IP literal and no private suffix.
* `reference_url` must be HTTPS on the **same host** as `host`.
* At least two distinct `group` values must be marked `authoritative`.

With the shipped `policy.json` there are two authoritative groups (`alpha-press`,
`beta-press`), so `min_support` and `min_refute` can only be `2`. Raising either to `3`
is rejected.

---

## 2. Submit a record

### `submit`

| Argument | Type | Value |
| --- | --- | --- |
| `subclaims_json` | string | JSON array with **exactly one entry per policy source** |
| `observed_at` | string | `YYYY-MM-DDTHH:MM:SSZ`, not later than transaction time |
| `metadata_json` | string | flat JSON object, every value a string |

Matching `subclaims_json` for the shipped `policy.json`:

```json
[
  {"source_id": "alpha_handbook",
   "source_url": "https://alpha.example.org/handbook.txt",
   "claim": "The handbook lists a March revision."},
  {"source_id": "beta_register",
   "source_url": "https://beta.example.org/register.txt",
   "claim": "The register records a March revision."}
]
```

`metadata_json` example: `{"category": "release-audit", "reviewer": "qa"}`.

`submit` returns the **record ID** — 64 hex characters, no `0x`, no quotes, no brackets
when you paste it into a Studio string field.

Submitting the same statement twice returns `Record already exists`: the record ID is
derived from `sha256(statement ‖ observed_at ‖ metadata ‖ policy_hash ‖ mode)`.

### `verify`

```
verify(<record_id>)
```

* Only the address that called `submit` may call `verify`.
* Wait for consensus — it can take tens of seconds.
* Returns `Verified` | `Rejected` | `Disputed` | `Pending`.
* If consensus fails the transaction aborts and **nothing** changes on the record; simply
  call `verify` again. Each accepted verification consumes one attempt
  (`max_attempts`, 1–6).

---

## 3. Read the result

```
get_record(<record_id>)            status, attempts, reason, policy_hash, coverage
get_coverage(<record_id>)          source-group coverage report ("" before first verify)
get_evidence(<record_id>)          label + quotation + sha256 per source ([] before verify)
get_history(<record_id>, 0, 8)     append-only history (limit is 8, never 10)
list_records(0, 50)                record IDs (limit is 50, never 51)
record_count()                     total number of records
get_policy()                       canonical policy JSON
```

Record ID in Studio: the bare 64-character hex string — no quotes, no `[...]`, no `0x`.

---

## 4. Pre-submission checklist

- [ ] `python3 scripts/check_contract.py` prints `all stages passed`
- [ ] The submission is exactly `contracts/source_ledger.py`
- [ ] The `Depends` line on line 1 is untouched
- [ ] `policy.json` pasted as a **string** with exactly 7 keys
- [ ] Every source has `source_id` + `reference_url` on the same host as `host`
- [ ] `subclaims_json` has exactly as many entries as sources, URLs matching the policy
- [ ] `observed_at` matches `YYYY-MM-DDTHH:MM:SSZ`
- [ ] No `.venv/`, `__pycache__/`, `*.pyc`, `.pytest_cache/`, `dist/` uploaded

---

## 5. What is NOT in the submission scope

| Path | Why |
| --- | --- |
| `frontend/` | future application interface; only reads through view methods |
| `frontend/`, `index.html`, `public/` | the technical dossier page and its build shim |
| `tests/` | local GenVM harness |
| `samples/` | local scenarios |
| `deployments/` | deployment register: addresses and source digests |
| `policy.json`, `scripts/`, `docs/` | constructor input, tooling and documentation |
| `package.json`, `vite.config.ts`, `tsconfig.json` | tooling for the dossier page only |

---

## 6. After it is live

An application-level `Verified` is **not** protocol finality. Once the transaction is
accepted, an appeal window opens and anyone can appeal, which triggers re-evaluation by a
larger validator set. That behaviour belongs to GenLayer, not to SourceLedger.

Compare the Studio result against `samples/`. A difference is a difference in infrastructure
or model behaviour — never in application logic, which the 114 offline tests already pin down.
