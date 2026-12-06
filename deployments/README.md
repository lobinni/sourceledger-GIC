# deployments/ — deployment register

Records of **where the Intelligent Contract has been deployed**. Nothing in this folder
is part of the submission payload: Studio only ever receives
[`contracts/source_ledger.py`](../contracts/source_ledger.py).

**Both reported deployments are recorded — no open slots.**

## Register

| # | Contract | Network | Chain | Address | Source revision | Status |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | SourceLedger (pre-fix) | Studionet | 61999 | [`0x2e090fa3397560cB24eC8d91F2FB278bF15eEcdd`](https://explorer-studio.genlayer.com/address/0x2e090fa3397560cB24eC8d91F2FB278bF15eEcdd) | `db1e1037…` | **superseded** |
| 2 | SourceLedger | Studionet | 61999 | [`0xB3f790A476EEf7B62E51b04f385E1d610F879A0c`](https://explorer-studio.genlayer.com/address/0xB3f790A476EEf7B62E51b04f385E1d610F879A0c) | `a853530f…` | **deployed** (`source_confirmed: false`) |

Network facts: **Studionet**, chain id **61999** (`0xf22f`), Studio at
<https://studio.genlayer.com>, Explorer at <https://explorer-studio.genlayer.com>.

## Statuses

| Status | Meaning |
| --- | --- |
| `deployed` | the address runs the revision recorded in `source_sha256` |
| `superseded` | the address still runs an older revision; `superseded_by_source_sha256` names the revision that replaced it |
| `address-not-supplied` | an address was reported but not yet supplied — no such entry remains |

`source_confirmed: false` on a `deployed` entry means the digest was recorded from the
reported redeploy and has **not** yet been cross-checked against the Explorer's
source-verified digest. Set it to `true` once you have.

## Files

| Path | Purpose |
| --- | --- |
| [`studionet.json`](studionet.json) | machine-readable register: network, digests, one entry per deployment |
| [`../docs/DEPLOYMENT.md`](../docs/DEPLOYMENT.md) | the full deploy → record → smoke-test → verify procedure |

## Source digests

The register records the SHA-256 of exactly what was submitted, so a reader can tell
whether a deployed address still matches the file in this repository.

| Artefact | SHA-256 |
| --- | --- |
| `contracts/source_ledger.py` — current local source (grounding fix) | `a853530fe421d60ceae15df8fbd19cd307105c36c07a3aba1a1e9f4894fd342e` |
| revision behind address #1 | `db1e103765b00d7a6530442c41e6a54e35421b0e2d7546ae8f73430e88f20f75` |
| `policy.json` | `4fc776460fd918c3207d1190d658949acb9cee80fe6ab57e8376a7f506c07320` |

Re-check them at any time:

```bash
cd intelligent
python3 scripts/check_deployment.py            # report + digest check
python3 scripts/check_deployment.py --strict   # also fail on a missing address
```

The script prints the register, recomputes both digests locally, lists `superseded`
addresses as informational, and exits non-zero if the local contract no longer matches
what a `deployed` entry records.

## Recording a new deployment

1. Deploy — [`../docs/DEPLOYMENT.md`](../docs/DEPLOYMENT.md) §2.
2. Copy the address from the Explorer.
3. Append **a new object** to `deployments` in `studionet.json`. Never overwrite an
   existing entry: an old address stays valid for its own source digest.
4. Set `source_sha256` to `sha256sum contracts/source_ledger.py` at the moment of
   deployment, and `source_confirmed` to `false` until the Explorer confirms it.
5. When an older entry becomes history, set its `status` to `superseded` and add
   `superseded_by_source_sha256` pointing at the new digest.
6. Run `python3 scripts/check_deployment.py` and `python3 scripts/check_contract.py`.
