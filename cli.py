"""OrbitSplit CLI.

Commands:
  demo    Create disposable TESTNET accounts (Friendbot), fund them, and send
          one split payment transaction + one manage_data invoice-anchor
          transaction. Prints the transaction hashes and writes receipt.json.
          Testnet only: this command refuses mainnet.
  verify  Re-read a transaction from Horizon and check every payment operation
          against a receipt.json produced by `demo` (or by hand).
  plan    Print the exact stroop allocation for a split without sending.

The demo secret keys are written to a local file with 0600 permissions and are
never printed. They control testnet-only accounts with no real value.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.request

from stellar_sdk import Asset, Keypair, Network, Server, TransactionBuilder

from .core import Share, allocate, invoice_digest

HORIZON_TESTNET = "https://horizon-testnet.stellar.org"
FRIENDBOT = "https://friendbot.stellar.org"


def _friendbot(address: str) -> None:
    req = urllib.request.Request(f"{FRIENDBOT}/?addr={address}",
                                 headers={"User-Agent": "orbit-split/0.1"})
    with urllib.request.urlopen(req, timeout=60) as r:
        if r.status != 200:
            raise RuntimeError(f"friendbot returned {r.status}")


def cmd_plan(args: argparse.Namespace) -> int:
    shares = []
    for item in args.share:
        addr, bps = item.rsplit(":", 1)
        shares.append(Share(addr, int(bps)))
    for a in allocate(args.total_stroops, shares):
        print(f"{a.address}  {a.stroops} stroops  ({a.xlm} XLM)")
    return 0


def cmd_demo(args: argparse.Namespace) -> int:
    server = Server(HORIZON_TESTNET)
    payer, alice, bob, carol = (Keypair.random() for _ in range(4))
    fd = os.open(args.keys, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump({"payer": payer.secret, "alice": alice.secret,
                   "bob": bob.secret, "carol": carol.secret}, f)
    for kp in (payer, alice, bob, carol):
        _friendbot(kp.public_key)
    print(f"payer   {payer.public_key}")
    print(f"alice   {alice.public_key}  (50%)")
    print(f"bob     {bob.public_key}  (30%)")
    print(f"carol   {carol.public_key}  (20%)")

    total_stroops = 1_000_000_001  # 100.0000001 XLM: deliberately not divisible
    shares = [Share(alice.public_key, 5000), Share(bob.public_key, 3000),
              Share(carol.public_key, 2000)]
    allocations = allocate(total_stroops, shares)
    invoice = {
        "id": "INV-2026-ORBIT-001",
        "total_stroops": total_stroops,
        "shares": [{"address": s.address, "bps": s.weight_bps} for s in shares],
        "note": "OrbitSplit demo split payment (Stellar testnet)",
    }
    digest = invoice_digest(invoice)

    account = server.load_account(payer.public_key)
    tx = TransactionBuilder(account, Network.TESTNET_NETWORK_PASSPHRASE, base_fee=100)
    for a in allocations:
        tx.append_payment_op(a.address, Asset.native(), a.xlm)
    tx.add_text_memo(f"orbitsplit:{digest[:16]}")
    built = tx.set_timeout(180).build()
    built.sign(payer)
    resp = server.submit_transaction(built)
    print(f"split tx   {resp['hash']}  ledger {resp['ledger']}")

    account = server.load_account(payer.public_key)
    anchor = (TransactionBuilder(account, Network.TESTNET_NETWORK_PASSPHRASE, base_fee=100)
              .append_manage_data_op("orbitsplit:invoice", bytes.fromhex(digest))
              .set_timeout(180).build())
    anchor.sign(payer)
    resp2 = server.submit_transaction(anchor)
    print(f"anchor tx  {resp2['hash']}  ledger {resp2['ledger']}")

    receipt = {
        "network": "testnet",
        "payer": payer.public_key,
        "invoice": invoice,
        "invoice_sha256": digest,
        "allocations": [{"address": a.address, "stroops": a.stroops, "xlm": a.xlm}
                        for a in allocations],
        "split_tx_hash": resp["hash"],
        "anchor_tx_hash": resp2["hash"],
        "explorer": f"https://stellar.expert/explorer/testnet/tx/{resp['hash']}",
    }
    with open(args.receipt, "w") as f:
        json.dump(receipt, f, indent=2)
    print(f"receipt written to {args.receipt}")

    print(f"testnet keys written to {args.keys} (0600, not printed)")
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    with open(args.receipt) as f:
        receipt = json.load(f)
    server = Server(HORIZON_TESTNET)
    ops = server.operations().for_transaction(receipt["split_tx_hash"]).call()
    payments = [o for o in ops["_embedded"]["records"] if o["type"] == "payment"]
    expected = {a["address"]: a["stroops"] for a in receipt["allocations"]}
    ok = True
    for p in payments:
        got = int(round(float(p["amount"]) * 10_000_000))
        want = expected.get(p["to"])
        status = "OK" if got == want else "MISMATCH"
        ok &= got == want
        print(f"{p['to']}  {got} stroops  expected {want}  {status}")
    print("VERIFIED" if ok and len(payments) == len(expected) else "FAILED")
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="orbit-split")
    sub = p.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("demo", help="run the testnet demo end to end")
    d.add_argument("--receipt", default="receipt.json")
    d.add_argument("--keys", default=".testnet-keys.json")
    d.set_defaults(fn=cmd_demo)
    v = sub.add_parser("verify", help="verify a receipt against Horizon")
    v.add_argument("--receipt", default="receipt.json")
    v.set_defaults(fn=cmd_verify)
    pl = sub.add_parser("plan", help="print an allocation without sending")
    pl.add_argument("--total-stroops", type=int, required=True)
    pl.add_argument("--share", action="append", required=True,
                    help="ADDRESS:BPS, repeatable; bps must sum to 10000")
    pl.set_defaults(fn=cmd_plan)
    args = p.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
