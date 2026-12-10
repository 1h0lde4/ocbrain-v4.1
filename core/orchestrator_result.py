"""core/orchestrator_result.py -- the structured internal result of Orchestrator.handle().

FZ-01 / owner decision FZ-D1, option (a) (KNOWN_ISSUES.md, "Owner decision record"): the public
``Orchestrator.handle() -> str`` compatibility contract is preserved, and a structured internal
result is provided for the API to consume. ``handle()``'s return type is not changed and a typed
exception is not the primary result channel.

Rules for this type:

* It is the *same fact* the orchestrator already records as an event, not a second source of truth:
  ``outcome`` / ``error_type`` / ``error_ref`` match the terminal ``orchestrator.query_failed`` event
  payload (event sourcing: the result must be reconstructible from the event history).
* It never carries raw failure text. ``error_ref`` is an opaque reference minted by
  ``core.error_ref`` (CWE-209); the raw text stays in the server log and on the internal event channel.
* ``text`` is exactly what ``handle()`` returns, so existing ``handle()`` callers see no change other
  than the failure texts documented in docs/engineering/FZ01_RESULT_CHANNEL_INCREMENT_1.md.

Increment 1 classifies only workflow failures and contained unexpected exceptions. Any path that has
not been classified yet is returned as the default ``OrchestratorResult(text=...)``, i.e. exactly
today's success semantics; the unclassified paths are listed, with the open decisions, in that note.
That default is a statement about *today's* behaviour, not an endorsement of it.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Optional

OUTCOME_SUCCESS = "success"
OUTCOME_WORKFLOW_FAILED = "workflow_failed"
OUTCOME_INTERNAL_ERROR = "internal_error"


@dataclass(frozen=True)
class OrchestratorResult:
    """Outcome of one Orchestrator query.

    Attributes:
        text: what ``handle()`` returns (the user-facing answer, or the user-facing failure message).
        success: False only for a classified failure (see module docstring).
        outcome: ``OUTCOME_SUCCESS``, ``OUTCOME_WORKFLOW_FAILED`` or ``OUTCOME_INTERNAL_ERROR``.
        error_type: the ``error_type`` of the matching ``orchestrator.query_failed`` event, or None.
        error_ref: opaque reference to the server-side log entry (``core.error_ref``), or None.
        metadata: small, JSON-safe, non-sensitive facts about the result (for example the DEBT-020
            ``constraint_violations``). The mapping is not deep-frozen; treat it as read-only.
    """
    text: str
    success: bool = True
    outcome: str = OUTCOME_SUCCESS
    error_type: Optional[str] = None
    error_ref: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
