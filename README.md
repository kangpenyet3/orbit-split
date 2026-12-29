# OrbitSplit — one-transaction split payments on Stellar

OrbitSplit splits a single Stellar payment among many recipients (up to 100)
in **one transaction**, with amounts that are exact to the stroop, and anchors
the invoice hash on-chain so anyone can verify what was paid and why.

**Who it is for:** teams, DAOs, marketplaces and agent operators who pay
revenue shares, royalties or contractor splits and currently send N separate
payments — paying N fees, risking partial failure, and losing stroops to
float rounding. OrbitSplit makes the split atomic: either every recipient is
paid in the same ledger, or nobody is.

## How it works

1. Shares are given in basis points (must sum to 10,000).
2. Allocation uses the largest-remainder method on integer stroops
   (1 XLM = 10,000,000 stroops), so the parts always sum **exactly** to the
   total — no float, no lost stroop, deterministic tie-breaking.
3. All payments are operations in a single transaction; the memo carries the
   invoice digest prefix.
4. A second transaction anchors the full SHA-256 invoice digest via
   `manage_data`, binding the payment to the off-chain invoice document.
5. `verify` re-reads the transaction from Horizon and checks every payment
   operation against the receipt, stroop for stroop.

## Live on Stellar testnet

Demo run (100.0000001 XLM split 50/30/20 — deliberately indivisible; the odd
stroop goes to the largest remainder):

- Payer: `GBEJEN3FGCNLURXCQHAOHDXQYPC3WSCQRYTZAYWRQZXKJYDNBOKPKGOJ`
- Split payment tx: `1585b9767c15a8e37124363f1b9f513be47167b57aa0d1a2403fe7a9d7c51483` (ledger 6452556)
- Invoice anchor tx: `a576e9bfd520a7c415e5c520c963c422b01281b7f195d7903f1b517760f6929e` (ledger 6452557)
- Explorer: https://stellar.expert/explorer/testnet/tx/1585b9767c15a8e37124363f1b9f513be47167b57aa0d1a2403fe7a9d7c51483
- Full receipt: [`receipt.json`](receipt.json)

## How to run

Requires Python 3.10+.

```sh
pip install -r requirements.txt

# unit tests (allocation math, no network)
python3 -m unittest discover -s tests -v

# print an allocation without sending anything
python3 -m orbit_split.cli plan --total-stroops 1000000001 \
  --share GAAA...:5000 --share GBBB...:3000 --share GCCC...:2000

# end-to-end testnet demo: creates disposable Friendbot-funded accounts,
# sends the split + anchor transactions, writes receipt.json
python3 -m orbit_split.cli demo

# verify the receipt against Horizon
python3 -m orbit_split.cli verify
```

No environment variables or secrets are needed. The demo is testnet-only and
refuses mainnet by construction (hard-coded testnet Horizon + passphrase);
demo secret keys are written to `.testnet-keys.json` with `0600` permissions
and never printed. That file is git-ignored and must never be committed.

## Honest status

Working: exact allocation, one-transaction multi-recipient payment, invoice
anchoring, Horizon verification, CLI, tests. Not yet: mainnet mode, non-native
assets (USDC etc.), a web UI, and Soroban contract escrow — the current design
deliberately uses classic operations, which already give atomicity for this
use case without contract risk.

## Layout

- `orbit_split/core.py` — allocation math + invoice digest (pure, tested)
- `orbit_split/cli.py` — `demo` / `verify` / `plan` commands
- `tests/test_core.py` — unit tests incl. 500-case randomised exactness check
- `receipt.json` — the testnet demo receipt quoted above
