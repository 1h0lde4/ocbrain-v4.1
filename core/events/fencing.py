"""core/events/fencing.py -- atomic fencing contract for protected event appends.

DEBT-028 / ADR-KERNEL-10 (D-5).  A workflow instance claim (a lease plus a monotonic
fencing token) is only worth something if a holder that has LOST it cannot publish
anything authoritative afterwards.  "Check the claim, then write" is two independent
steps, and a takeover can land between them.  The fix is to make them ONE step: the
protected event is inserted by a statement that carries the claim check inside it,
in the same transaction, in the same database as the claims themselves.

Nothing here is hidden: a :class:`Fence` is an explicit value that a producer passes
to ``EventStream.append(..., fence=...)``.  A store that cannot enforce it must say so
(``supports_fencing``) and refuses the append; it never silently ignores the fence.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Optional

# The table the claim store owns.  It lives in the SAME database file as the events
# table so that claim validation and the protected insert share one transaction.
CLAIMS_TABLE = "workflow_instance_claims"
EPOCH_TABLE = "workflow_claim_epoch"

# Reported to the holder when a protected write is refused.
OnRejected = Callable[[str], None]


class FencingError(Exception):
    """Base class for fencing failures."""


class FencedOutError(FencingError):
    """A protected append was refused: this holder no longer owns the claim.

    Raised when the claim row is gone, belongs to a newer claimant (different holder or
    token), or its lease has expired.  It means LOSS OF AUTHORITY, not an ordinary
    persistence failure: nothing was written and no subscriber was notified.
    """

    def __init__(self, instance_id: str, reason: str) -> None:
        super().__init__(f"protected write refused for instance '{instance_id}': {reason}")
        self.instance_id = instance_id
        self.reason = reason


class FencingUnsupportedError(FencingError):
    """The configured event store cannot enforce a fence atomically.

    Host scope must stop at startup rather than pretend: a fence that is not enforced
    in the same transaction as the write is the bug this module exists to remove.
    """


@dataclass(frozen=True)
class Fence:
    """Proof of a claim, carried with a protected write.

    ``on_rejected`` is how the holder learns, synchronously, that the store refused the
    write.  ``EventStream.append`` invokes it BEFORE re-raising :class:`FencedOutError`,
    so a producer that catches (or a containment handler that logs) the exception cannot
    thereby forget that authority is gone.
    """

    instance_id: str
    holder_id: str
    fencing_token: int
    on_rejected: Optional[OnRejected] = field(default=None, compare=False, repr=False)
    # Re-evaluated at WRITE time, with no I/O: a fence may be minted long before it is used (a
    # node's worker-level event is written when the node ends), and a holder that has meanwhile
    # learned it is lost must not publish. Raises FencedOutError. The store's atomic check
    # remains the authority; this only avoids writing what the holder already knows is refused.
    precheck: Optional[Callable[[], None]] = field(default=None, compare=False, repr=False)

    def reject(self, reason: str) -> None:
        if self.on_rejected is not None:
            self.on_rejected(reason)

    def check(self) -> None:
        if self.precheck is not None:
            self.precheck()


__all__ = [
    "CLAIMS_TABLE",
    "EPOCH_TABLE",
    "FencedOutError",
    "Fence",
    "FencingError",
    "FencingUnsupportedError",
    "OnRejected",
]
