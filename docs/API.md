# API reference

Every method returns `typing.Any` — concrete return types are rejected by SDK
type-validation in some genlayer-js versions. The actual values are always `str`
(canonical JSON) or one of the four status strings.

Canonicalisation: every outgoing JSON string goes through
`json.dumps(..., sort_keys=True, separators=(",", ":"), ensure_ascii=True)`.

---

## Write

### `__init__(policy_json: str)`

Validates and stores the policy. Raises `gl.vm.UserError` when the policy is wrong.

The policy must contain **exactly** these 7 keys:

| Key | Value |
| --- | --- |
| `version` | string, 1–64 characters, no control characters |
| `mode` | `"all_required"` or `"quorum"` |
| `sources` | list of 2–6 sources |
| `min_support` | int in `[2, number of authoritative groups]` |
| `min_refute` | int in `[2, number of authoritative groups]` |
| `max_attempts` | int in `[1, 6]` |
| `require_group_coverage` | boolean |

Each source must contain **exactly** these 5 keys: `source_id`, `host`, `group`,
`authoritative`, `reference_url`.

* `source_id`: matches `/[a-z][a-z0-9_]{0,63}/`, unique.
* `host`: public ASCII hostname — no port, no IP literal, no `.local/.test/...` suffix,
  unique, normalised to lower case.
* `reference_url`: HTTPS on the same host as `host`.
* `group`: 1–64 characters after whitespace normalisation.
* `authoritative`: boolean. At least two distinct authoritative groups are required.

The repository ships a ready-to-paste policy at **`policy.json`**.

### `submit(subclaims_json, observed_at, metadata_json) -> str`

Returns the record ID (64 hex characters).

* `subclaims_json` — a JSON list with **exactly** `len(policy.sources)` elements, each
  element having exactly the 3 keys `{source_id, source_url, claim}`. `source_id` must be
  in the policy and unique; `source_url` must equal that source's `reference_url`; `claim`
  is 1–1200 characters after whitespace normalisation; the total of all `claim` values
  must be ≤ 2400 characters.
* `observed_at` — must match `/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/`.
* `metadata_json` — flat object, ≤ 16 keys; keys ≤ 64 characters, string values ≤ 256
  characters.

A new record starts as `status="Pending"`, `attempts="0"`, `reason="not evaluated"`,
`coverage=""`, `evidence="[]"`, with exactly one history entry at `seq="0"`.

The record ID is deterministic:

```
sha256(canonical({statement, observed_at, metadata, policy_hash, mode}))
```

Submitting the same content twice raises `Record already exists`.

### `verify(record_id) -> str`

Returns `Verified` | `Rejected` | `Disputed` | `Pending`.

Raises `UserError` when:

| Message | Cause |
| --- | --- |
| `Unknown record` | the record does not exist |
| `Only the submitter may request verification` | sender differs from the creator |
| `Attempt limit reached` | `attempts >= max_attempts` |
| `Consensus failure: validator rejected the leader payload` | the validator disagreed |
| `Consensus did not return a payload` | no quorum |
| `Malformed consensus payload` / `Unknown or duplicate finding source` / `Invalid finding label` / `Invalid content digest` | structurally invalid consensus payload |

**Every one of these happens before any storage write**, so the record keeps its
`attempts`, `status`, `evidence` and `history` untouched.

On success: `attempts += 1`, `status` / `reason` / `coverage` are written, `evidence` is
replaced with the finding list, and one history entry is appended.

---

## Read path (free, no wallet, no transaction)

| Method | Arguments | Returns |
| --- | --- | --- |
| `get_record(record_id)` | — | record JSON |
| `get_evidence(record_id)` | — | JSON array of `{source_id, source_url, label, quote, content_sha256}` |
| `get_coverage(record_id)` | — | coverage JSON object, or `""` before the first verify |
| `get_policy()` | — | canonical policy JSON |
| `get_history(record_id, offset, limit)` | `offset ≥ 0`, `limit` 1–8 | JSON array of entries |
| `list_records(offset, limit)` | `offset ≥ 0`, `limit` 1–50 | JSON array of record IDs |
| `record_count()` | — | decimal string |

### Coverage object

```json
{
  "mode": "all_required",
  "required_sources": 2, "answered_sources": 2,
  "authoritative_groups": 2,
  "groups_supporting": 2, "groups_refuting": 0, "groups_incomplete": 0,
  "supporting_groups": ["alpha-press", "beta-press"],
  "refuting_groups": [], "incomplete_groups": [],
  "min_support": 2, "min_refute": 2,
  "support_met": true, "refute_met": false,
  "group_coverage_required": true
}
```

`groups_*` are **counts**; `*_groups` are **name lists**.

### History entry

```json
{"seq": "1", "status": "Verified",
 "reason": "every required subclaim supported and group coverage met",
 "attempts": "1", "mode": "all_required",
 "policy_hash": "…64 hex…", "observed_at": "2026-02-14T09:30:00Z"}
```

---

## Finding labels

| Label | Meaning | `content_sha256` |
| --- | --- | --- |
| `supports` | the document supports the subclaim and the quotation is grounded | 64 hex |
| `contradicts` | the document refutes the subclaim | 64 hex |
| `insufficient` | the document is present but inconclusive, or the quotation was not grounded | 64 hex |
| `inconsistent` | the document contradicts itself internally | 64 hex |
| `unavailable` | HTTP ≠ 200, or the body was empty | `""` |

---

## Statuses

```
                 ┌────────────── Disputed   (inconsistent / both thresholds met)
                 │
Pending ─ verify ─┼────────────── Verified
   ▲              │
   └──────────────┴────────────── Rejected
        (every accepted verify appends one history entry)
```

### Decision order

1. Any `inconsistent` finding → `Disputed` (both modes).
2. `all_required`: all `supports` + coverage → `Verified`; all `contradicts` + coverage →
   `Rejected`; `supports` mixed with `contradicts` → `Disputed`; otherwise `Pending`.
3. `quorum`: both thresholds met → `Disputed`; `min_support` met → `Verified`;
   `min_refute` met → `Rejected`; otherwise `Pending`.
