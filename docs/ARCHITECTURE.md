# SourceLedger architecture

## 1. Where each layer lives

```
┌──────────────────────────────────────────────────────────────┐
│  frontend/              NOT PART OF THE SUBMISSION           │
│  (separate; reads through view methods only)                 │
└───────────────────────────┬──────────────────────────────────┘
                            │ readContract / writeContract
┌───────────────────────────▼──────────────────────────────────┐
│  contracts/source_ledger.py   ← THE ENTIRE SUBMISSION SCOPE  │
│                                                              │
│  ┌─ pure layer (never touches the VM) ─────────────────────┐  │
│  │ policy_from_json   subclaims_from_json   statement_of   │  │
│  │ group_states       coverage_of           decide         │  │
│  │ normalize_evidence canonical require text parse_json    │  │
│  └─────────────────────────────────────────────────────────┘  │
│  ┌─ public write path ─────────────────────────────────────┐  │
│  │ __init__  submit  verify                                │  │
│  └─────────────────────────────────────────────────────────┘  │
│  ┌─ public read path ──────────────────────────────────────┐  │
│  │ get_record get_evidence get_coverage get_policy         │  │
│  │ get_history list_records record_count                   │  │
│  └─────────────────────────────────────────────────────────┘  │
│  ┌─ nondeterministic boundary ─────────────────────────────┐  │
│  │ gl.nondet.web.get      gl.nondet.exec_prompt            │  │
│  │ gl.vm.run_nondet_unsafe(leader_fn, validator_fn)        │  │
│  └─────────────────────────────────────────────────────────┘  │
└──────────────────────────────────────────────────────────────┘
```

**Rule:** everything in the pure layer is a static function — data in, data out, no storage
access. That is why all 110 tests can call it directly without simulating a VM.

---

## 2. Design invariants

| # | Invariant | Enforced by |
| --- | --- | --- |
| I1 | One self-contained submission file, no internal imports | repository layout + `scripts/check_contract.py` |
| I2 | The policy is immutable after `__init__` | no method writes `self.policy`; every record carries the `policy_hash` it was born with |
| I3 | Every subclaim is bound to exactly one approved document | `subclaims_from_json`: `source_url == approved[source_id].reference_url` |
| I4 | There is no caller-supplied headline | `submit` accepts `subclaims_json`, never a free-text `claim` |
| I5 | Coverage is arithmetic, not opinion | pure `coverage_of()`, returned to the caller via `get_coverage()` |
| I6 | History is append-only | `verify` only ever calls `entries.append(...)` |
| I7 | A failed consensus changes nothing | every `require` runs before any storage write |
| I8 | Results are identical on every validator | no wall-clock time; `canonical()` for every comparison |

---

## 3. Record lifecycle

```
submit(subclaims_json, observed_at, metadata_json)
   │  policy_from_json → subclaims_from_json → statement_of
   │  record_id = sha256(statement ‖ observed_at ‖ metadata ‖ policy_hash ‖ mode)
   ▼
Pending  (attempts=0, coverage="", evidence="[]", history=[seq 0])
   │
   ▼  verify(record_id)   ← creator only, attempts < max_attempts
   │
   │  ── nondeterministic boundary ────────────────────────────
   │  leader:    for each subclaim: web.get → exec_prompt → finding
   │  validator: repeats it independently, compares canonical(finding list)
   │  failure → UserError → NOTHING is written, record stays Pending
   │  ────────────────────────────────────────────────────────
   │
   │  normalize_evidence → labels → decide → coverage_of
   ▼
Verified | Rejected | Disputed | Pending      (attempts += 1)
   + evidence[record_id]  = findings
   + record.coverage      = coverage JSON
   + history[record_id]  += {seq, status, reason, attempts, mode, policy_hash, observed_at}
```

`verify` may be called up to `max_attempts` times; each call appends one history entry.
A recheck **may** flip a previous status but never deletes an earlier entry.

---

## 4. Threat model

| Threat | Mitigation | Residual risk |
| --- | --- | --- |
| Caller swaps a source URL for a friendlier document | `source_url` must equal the policy `reference_url` | — |
| Caller supplies a headline that inherits the verdict | no free-text field exists; the statement is generated from subclaims | — |
| Policy edited after records exist | immutable policy + `policy_hash` stored on every record | — |
| Duplicate JSON keys silently overriding security fields | `parse_json` rejects duplicates through `object_pairs_hook` | — |
| Internal, IP-literal, ported or traversal URLs | deliberately narrow `https_url()` grammar | DNS/egress still depend on node infrastructure |
| Quotation that is not in the document (hallucination) | `quote in body`; otherwise demoted to `insufficient` | — |
| Document swapped between leader and validator | leader and validator compare `content_sha256` → consensus fails | changed bytes always block agreement |
| Model returns malformed JSON | `as_object()` swallows it → `insufficient` | — |
| Prompt injection inside a subclaim | the subclaim is only data; labels must still be grounded | model risk remains |
| Another writer calling `verify` | `record["submitter"] == sender` | losing the creator's key blocks rechecks |
| Unbounded resource use | `max_attempts` 1–6 | — |
| Oversized reads | `list_records` ≤ 50, `get_history` ≤ 8 | — |
| Forged consensus payload | `normalize_evidence` requires exactly the policy's `source_id` set | — |

### What this contract never claims

* It does not authenticate publishers cryptographically or prove that two `group` values
  are genuinely independent.
* It does not discover conflicting sources outside the policy.
* It does not render JavaScript, read PDFs, screenshots, authenticated pages or paywalls.
* Appeal and finality belong to the GenLayer protocol, not to this contract.
* `observed_at` is the sender's assertion, not a historical snapshot.
* An application-level `Verified` is not protocol finality.

---

## 5. Why there is no wall-clock time

`datetime.now()` would produce different values on different validators executing the same
transaction, and would make the record ID non-deterministic. Instead:

* history ordering uses `seq` — a decimal string counter starting at `"0"`;
* the observation time is supplied by the sender and validated as `YYYY-MM-DDTHH:MM:SSZ`;
* the record ID hashes `observed_at`, so the same content observed at different moments
  still produces two distinct records.
