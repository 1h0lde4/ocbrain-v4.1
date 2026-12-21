"""
tests/test_debt046_supervisor_composition.py -- DEBT-046 (A6, PROVISIONAL).

A6 stays provisional until the D8 specification record is accepted (met
2026-12-18) AND this test is revalidated on the implementation base; the
tracker is in docs/engineering/debt-046/DEBT046_ACCEPTANCE_CRITERIA_DRAFT.md.

Composition: the production registration in ``main.py`` is reproduced with
real objects -- WorkerRegistry, ExecutionRuntime(worker_registry=,
governance=, event_stream=), THEN SupervisorWorker registered with
``constructor_kwargs={"execution_runtime": <that runtime>}``, a real
WorkflowRuntime and a real Orchestrator on the same runtime, recorder and
governance. The real Compiler runs. Spies are delegating wrappers (record,
then call the real code): never AsyncMock.

A static parity test parses main.py with ``ast`` so the fixture cannot
silently diverge from the production form.
"""
import ast
import pathlib
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from core.cognitive import compiler as compiler_module
from core.cognitive.intent import Goal
from core.cognitive.planner import (
    ExecutionPlan, PlanStep, PlannerResult, PlannerStatus,
)
from core.context import ContextMemory
from core.governance.governance_kernel import GovernanceResult
from core.memory.unified_memory import UnifiedMemory
from core.model_router import RouteResult
from core.orchestrator import Orchestrator
from core.runtime.execution_runtime import ExecutionRuntime
from core.runtime.worker_registry import WorkerRegistry
from core.workers.supervisor import SupervisorOutcome, SupervisorWorker
from core.workflow.runtime import WorkflowRuntime

MAIN_PY = pathlib.Path(__file__).resolve().parent.parent / "main.py"

CLARIFICATION_FREE_RESPONSE = (
    "I'm sorry, I wasn't able to prepare your request for execution. "
    "Please try rephrasing or simplifying your request."
)


class _Recorder:
    """Shared event recorder (accepts the optional fence keyword)."""

    def __init__(self):
        self.events = []

    async def append(self, event_type, source, payload, checkpoint="", **kwargs):
        self.events.append((event_type, source, payload))


class _Governance:
    """Shared governance: records every action and allows it."""

    def __init__(self):
        self.actions = []

    def evaluate_action(self, action):
        self.actions.append(action)
        return GovernanceResult()


def _step(step_id):
    return PlanStep(step_id=step_id, description="d", capability_type="llm_completion")


def _defective_plan(kind: str) -> ExecutionPlan:
    steps = {
        "duplicate": [_step("A"), _step("A")],      # C11
        "type": [_step(7)],                          # C8
        "member": [object()],                        # C7
        "empty": [],                                 # C6
    }[kind]
    return ExecutionPlan(goal_id="g1", resource_id="plan-resource-1",
                         steps=steps, confidence=0.9, derived_from=["g1"])


async def _build_and_run(kind: str):
    recorder = _Recorder()
    governance = _Governance()

    # --- production composition (mirrors main.py, in the same order) ---
    worker_registry = WorkerRegistry()
    execution_runtime = ExecutionRuntime(
        worker_registry=worker_registry, governance=governance,
        event_stream=recorder)
    worker_registry.register(SupervisorWorker, constructor_kwargs={
        "execution_runtime": execution_runtime,
    })
    workflow_runtime = WorkflowRuntime(
        execution_runtime=execution_runtime, event_stream=recorder)

    router = MagicMock()
    router.route = AsyncMock(return_value=RouteResult(answer="unused", source="mock"))
    orch = Orchestrator(
        {}, MagicMock(spec=ContextMemory), router,
        memory=AsyncMock(spec=UnifiedMemory), governance=governance,
        event_stream=recorder, execution_runtime=execution_runtime,
        workflow_runtime=workflow_runtime, capability_registry=MagicMock(),
        use_k42_frontend=True, max_recovery_attempts=5)

    # --- delegating spies (record, then call the real code) ---
    invoke_calls, compile_calls, execute_calls = [], [], []
    invoke_results = []
    compile_results = []
    real_invoke = execution_runtime.invoke
    real_compile = compiler_module.compile
    real_execute = workflow_runtime.execute

    async def invoke_spy(*args, **kwargs):
        invoke_calls.append((args, kwargs))
        result = await real_invoke(*args, **kwargs)
        invoke_results.append(result)
        return result

    async def compile_spy(*args, **kwargs):
        compile_calls.append((args, kwargs))
        result = await real_compile(*args, **kwargs)
        compile_results.append(result)
        return result

    async def execute_spy(*args, **kwargs):
        execute_calls.append((args, kwargs))
        return await real_execute(*args, **kwargs)

    execution_runtime.invoke = invoke_spy
    workflow_runtime.execute = execute_spy

    plan = _defective_plan(kind)
    goal = Goal(resource_id="g1", structured_form={"description": "t", "raw_request": "t"})
    planner_result = PlannerResult(
        status=PlannerStatus.READY_FOR_COMPILATION, execution_plan=plan)

    with patch("core.cognitive.intent.interpret_request",
               new=AsyncMock(return_value=[goal])), \
         patch("core.cognitive.planner.plan", new=AsyncMock(return_value=planner_result)), \
         patch("core.cognitive.compiler.compile", new=compile_spy):
        response = await orch.handle("a request with a structurally defective plan")

    return {
        "response": response, "recorder": recorder, "governance": governance,
        "plan": plan, "invoke_calls": invoke_calls, "compile_calls": compile_calls,
        "compile_results": compile_results, "execute_calls": execute_calls,
        "invoke_results": invoke_results,
    }


KINDS = ["duplicate", "type", "member", "empty"]


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", KINDS)
async def test_structural_rejection_flows_through_the_real_supervisor_route(kind):
    run = await _build_and_run(kind)
    plan, events = run["plan"], run["recorder"].events

    # compile called once; its result is a governance-free early rejection
    assert len(run["compile_calls"]) == 1
    (result,) = run["compile_results"]
    assert result.status == "rejected_precheck"
    assert result.governance_result is None

    # Governance: no plan_compile evaluation; exactly one worker_execute for
    # the Supervisor, scoped to the plan's resource_id.
    kinds = [a.action_type for a in run["governance"].actions]
    assert "plan_compile" not in kinds
    assert kinds.count("worker_execute") == 1
    (action,) = [a for a in run["governance"].actions if a.action_type == "worker_execute"]
    assert action.metadata["worker_type"] == "SupervisorWorker"
    assert action.metadata["workflow_id"] == plan.resource_id

    # Identity: one Supervisor invocation, exact keyword set, same objects.
    assert len(run["invoke_calls"]) == 1
    args, kwargs = run["invoke_calls"][0]
    assert args == ("SupervisorWorker",)
    assert set(kwargs) == {"query", "workflow_id", "metadata"}
    assert kwargs["workflow_id"] == plan.resource_id
    assert kwargs["metadata"]["parameters"]["compilation_result"] is result

    # Event ordering on the shared recorder, pinned literally from the
    # sequence observed at the implementation base. orchestrator.query_started
    # is the Orchestrator's own opening event; the worker source carries a
    # per-instance suffix. No Compiler (cognitive.*) event, nothing else.
    assert [(t, s.split(":")[0]) for (t, s, _) in events] == [
        ("orchestrator.query_started", "Orchestrator"),
        ("worker.started", "SupervisorWorker"),
        ("worker.completed", "SupervisorWorker"),
        ("execution.completed", "ExecutionRuntime"),
        ("orchestrator.query_failed", "Orchestrator"),
    ]
    assert not any(t.startswith("cognitive.") for (t, _, _) in events)

    # Rejection classification and request identity.
    (worker_result,) = run["invoke_results"]
    assert worker_result.success is False
    assert worker_result.output["outcome"] == SupervisorOutcome.REJECTED
    started = next(p for (t, _, p) in events if t == "orchestrator.query_started")

    exec_payload = next(p for (t, _, p) in events if t == "execution.completed")
    assert exec_payload["worker_type"] == "SupervisorWorker"
    assert exec_payload["success"] is False
    assert exec_payload["request_id"] == worker_result.metadata["request_id"]
    failed = next(p for (t, _, p) in events if t == "orchestrator.query_failed")
    assert failed["error_type"] == "CompilationRejected"
    assert failed["error"] == "rejected_precheck"
    assert failed["interaction_id"] == started["interaction_id"]
    assert set(failed) == {"interaction_id", "error", "error_type"}

    # Response
    assert run["response"] == CLARIFICATION_FREE_RESPONSE

    # No execution: no second compile, no workflow execution.
    assert run["execute_calls"] == []


def _parse_main():
    return ast.parse(MAIN_PY.read_text(encoding="utf-8"))


def _kw(call, name):
    for k in call.keywords:
        if k.arg == name:
            return k.value
    return None


def test_main_py_composition_matches_the_fixture():
    """Static parity: fails if the production registration form changes."""
    tree = _parse_main()
    runtime_assign = None
    register_call = None
    orchestrator_call = None
    for node in ast.walk(tree):
        if (isinstance(node, ast.Assign) and isinstance(node.value, ast.Call)
                and isinstance(node.value.func, ast.Name)
                and node.value.func.id == "ExecutionRuntime"):
            runtime_assign = node
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr == "register" and node.args
                and isinstance(node.args[0], ast.Name)
                and node.args[0].id == "SupervisorWorker"):
            register_call = node
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id == "Orchestrator"):
            orchestrator_call = node
    assert runtime_assign is not None and register_call is not None
    assert orchestrator_call is not None

    # runtime built with registry, governance and event stream
    rc = runtime_assign.value
    for name in ("worker_registry", "governance", "event_stream"):
        assert _kw(rc, name) is not None, f"ExecutionRuntime lost {name}="
    assert isinstance(_kw(rc, "worker_registry"), ast.Name)
    assert _kw(rc, "worker_registry").id == "worker_registry"

    # Supervisor registered AFTER the runtime exists, with exactly this kwargs
    assert register_call.lineno > runtime_assign.lineno
    ck = _kw(register_call, "constructor_kwargs")
    assert isinstance(ck, ast.Dict)
    assert [k.value for k in ck.keys] == ["execution_runtime"]
    assert isinstance(ck.values[0], ast.Name)
    assert ck.values[0].id == runtime_assign.targets[0].id == "execution_runtime"

    # Orchestrator given that same runtime
    ov = _kw(orchestrator_call, "execution_runtime")
    assert isinstance(ov, ast.Name) and ov.id == "execution_runtime"
