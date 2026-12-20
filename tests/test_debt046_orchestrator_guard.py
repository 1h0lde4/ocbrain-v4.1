"""
tests/test_debt046_orchestrator_guard.py -- DEBT-046 (A2).

Orchestrator guard: READY_FOR_COMPILATION without a valid ExecutionPlan.
The guard itself (not the outer exception handler) must emit exactly one
``orchestrator.query_failed`` event with exactly the keys
interaction_id/error/error_type and error_type "PlannerContractViolation",
return the generic response, and stop before compile_plan, the Supervisor
and WorkflowRuntime.execute. Real ``Orchestrator.handle()``; spies only on
the collaborators that must NOT be reached.
"""
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from core.cognitive.compiler import CompilationResult, CompilationStatus
from core.cognitive.intent import Goal
from core.cognitive.planner import PlannerResult, PlannerStatus
from core.context import ContextMemory
from core.governance.governance_kernel import GovernanceResult
from core.memory.unified_memory import UnifiedMemory
from core.model_router import RouteResult
from core.orchestrator import Orchestrator

GENERIC_RESPONSE = (
    "I'm sorry, something went wrong while processing your request. "
    "Please try again."
)


class _Recorder:
    def __init__(self):
        self.events = []

    async def append(self, event_type, source, payload):
        self.events.append((event_type, payload))


class _ReprBomb:
    def __repr__(self):
        raise AssertionError("repr() must never be called on the planner payload")

    __str__ = __repr__


def _orchestrator():
    recorder = _Recorder()
    router = MagicMock()
    router.route = AsyncMock(return_value=RouteResult(answer="unused", source="mock"))
    governance = MagicMock()
    governance.evaluate_action = MagicMock(return_value=GovernanceResult())
    execution_runtime = AsyncMock()
    workflow_runtime = MagicMock()
    workflow_runtime.execute = AsyncMock()
    orch = Orchestrator(
        modules={}, context=MagicMock(spec=ContextMemory), router=router,
        memory=AsyncMock(spec=UnifiedMemory), governance=governance,
        event_stream=recorder, execution_runtime=execution_runtime,
        workflow_runtime=workflow_runtime, capability_registry=MagicMock(),
        use_k42_frontend=True, max_recovery_attempts=5,
    )
    return orch, recorder, execution_runtime, workflow_runtime


CASES = [
    ("none", None, "NoneType"),
    ("object", object(), "object"),
    ("dict", {}, "dict"),
    ("default-PlannerResult", "DEFAULT", "NoneType"),
    ("repr-bomb", _ReprBomb(), "_ReprBomb"),
]


@pytest.mark.asyncio
@pytest.mark.parametrize("case_id,bad_plan,type_name", CASES, ids=[c[0] for c in CASES])
async def test_ready_without_valid_plan_is_a_contract_violation(case_id, bad_plan, type_name, caplog):
    orch, recorder, execution_runtime, workflow_runtime = _orchestrator()
    goal = Goal(resource_id="g1", structured_form={"description": "t", "raw_request": "t"})
    planner_result = (
        PlannerResult() if bad_plan == "DEFAULT"
        else PlannerResult(status=PlannerStatus.READY_FOR_COMPILATION,
                           execution_plan=bad_plan)
    )
    compile_spy = AsyncMock(return_value=CompilationResult(status=CompilationStatus.REJECTED))

    with patch("core.cognitive.intent.interpret_request", new=AsyncMock(return_value=[goal])), \
         patch("core.cognitive.planner.plan", new=AsyncMock(return_value=planner_result)), \
         patch("core.cognitive.compiler.compile", new=compile_spy):
        response = await orch.handle("a request whose planner result is malformed")

    failed = [p for (t, p) in recorder.events if t == "orchestrator.query_failed"]
    assert len(failed) == 1                                      # exactly one
    payload = failed[0]
    assert set(payload) == {"interaction_id", "error", "error_type"}  # exactly these keys
    assert payload["error_type"] == "PlannerContractViolation"
    assert PlannerStatus.READY_FOR_COMPILATION in payload["error"]
    assert type_name in payload["error"]
    assert response == GENERIC_RESPONSE
    # observability: one structured error log line, type name only (no repr of the payload)
    logged = [r for r in caplog.records if "PlannerContractViolation" in r.getMessage()]
    assert len(logged) == 1 and type_name in logged[0].getMessage()

    compile_spy.assert_not_called()                              # Compiler never consulted
    execution_runtime.invoke.assert_not_called()                 # no Supervisor invocation
    workflow_runtime.execute.assert_not_called()                 # no workflow execution
    assert not any(t == "orchestrator.query_completed" for (t, _) in recorder.events)
