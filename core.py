"""OrbitSplit core: exact stroop allocation for one-transaction Stellar split payments.

Stellar amounts are integers of stroops (1 XLM = 10_000_000 stroops). Splitting
a payment by percentage with floats loses or invents stroops; this module uses
the largest-remainder method on integers so the parts always sum exactly to
the total, deterministically (ties broken by recipient order).
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass

STROOPS_PER_XLM = 10_000_000
MAX_OPS_PER_TX = 100  # Stellar protocol limit per transaction


@dataclass(frozen=True)
class Share:
    address: str
    weight_bps: int  # basis points; all shares must sum to 10_000


@dataclass(frozen=True)
class Allocation:
    address: str
    stroops: int

    @property
    def xlm(self) -> str:
        whole, frac = divmod(self.stroops, STROOPS_PER_XLM)
        return f"{whole}.{frac:07d}"


def allocate(total_stroops: int, shares: list[Share]) -> list[Allocation]:
    """Split `total_stroops` by basis-point weights, exact to the stroop."""
    if total_stroops <= 0:
        raise ValueError("total must be positive")
    if not shares:
        raise ValueError("at least one recipient is required")
    if len(shares) > MAX_OPS_PER_TX:
        raise ValueError(f"at most {MAX_OPS_PER_TX} recipients per transaction")
    if any(s.weight_bps <= 0 for s in shares):
        raise ValueError("every weight must be positive")
    if sum(s.weight_bps for s in shares) != 10_000:
        raise ValueError("weights must sum to 10000 bps")
    if len({s.address for s in shares}) != len(shares):
        raise ValueError("duplicate recipient address")

    floors, remainders = [], []
    for s in shares:
        exact = total_stroops * s.weight_bps  # numerator over 10_000
        floors.append(exact // 10_000)
        remainders.append(exact % 10_000)
    leftover = total_stroops - sum(floors)
    order = sorted(range(len(shares)), key=lambda i: (-remainders[i], i))
    for i in order[:leftover]:
        floors[i] += 1
    if any(f == 0 for f in floors):
        raise ValueError("total too small: a recipient would receive 0 stroops")
    return [Allocation(s.address, f) for s, f in zip(shares, floors)]


def invoice_digest(invoice: dict) -> str:
    """SHA-256 of the canonical invoice JSON; first 28 bytes fit a text memo
    as hex, the full digest is stored on-chain via manage_data by the CLI."""
    canonical = json.dumps(invoice, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()
