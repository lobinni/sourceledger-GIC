# deployments/ — deployment register

Records of **where the Intelligent Contract has been deployed**. Nothing in this folder
is part of the submission payload: Studio only ever receives
[`contracts/source_ledger.py`](../contracts/source_ledger.py).

> **Status:** one address recorded, one address still missing. See
> [Open slot](#open-slot-second-deployment).

## Register

| # | Contract | Network | Chain | Address | Explorer | Status |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | SourceLedger | Studionet | 61999 | `0x2e090fa3397560cB24eC8d91F2FB278bF15eEcdd` | [explorer link](https://explorer-studio.genlayer.com/address/0x2e090fa3397560cB24eC8d91F2FB278bF15eEcdd) | deployed |
| 2 | SourceLedger (second) | Studionet | 61999 | *not supplied* | — | `address-not-supplied` |

Network facts: **Studionet**, chain id **61999** (`0xf22f`), Studio at
<https://studio.genlayer.com>, Explorer at <https://explorer-studio.genlayer.com>.

## Files

| Path | Purpose |
| --- | --- |
| [`studionet.json`](studionet.json) | machine-readable register: network, digests, one entry per deployment |
| [`../docs/DEPLOYMENT.md`](../docs/DEPLOYMENT.md) | the full deploy → record → smoke-test → verify procedure |

## Source digests

The register records the SHA-256 of exactly what was submitted, so a reader can tell
whether the deployed bytecode still matches the file in this repository.

| Artefact | SHA-256 |
| --- | --- |
| `contracts/source_ledger.py` (640 lines) | `db1e103765b00d7a6530442c41e6a54e35421b0e2d7546ae8f73430e88f20f75` |
| `policy.json` | `4fc776460fd918c3207d1190d658949acb9cee80fe6ab57e8376a7f506c07320` |

Re-check them at any time:

```bash
python3 scripts/check_deployment.py
```

The script prints the register, recomputes both digests locally and exits non-zero if
the local contract no longer matches what was recorded as deployed.

## Recording a new deployment

1. Deploy — [`docs/DEPLOYMENT.md`](../docs/DEPLOYMENT.md) §2.
2. Copy the address from the Explorer.
3. Append **a new object** to `deployments` in `studionet.json`. Never overwrite an
   existing entry: an old address stays valid for its own source digest.
4. Set `source_sha256` to `sha256sum contracts/source_ledger.py` at the moment of
   deployment.
5. Run `python3 scripts/check_deployment.py` and `python3 scripts/check_contract.py`.

## Open slot: second deployment

The hand-off reported **two** deployed contracts but only supplied one address. Entry
`studionet-sourceledger-02` therefore has `"address": null` and
`"status": "address-not-supplied"`.

To close it:

```bash
# 1. paste the address, then
python3 scripts/check_deployment.py --strict
```

`--strict` fails while any entry is still missing an address, so the register cannot be
published half-filled by accident.
