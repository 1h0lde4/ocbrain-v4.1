"""FZ-01, increment 1: a structured internal result channel for Orchestrator.handle().

Contract (owner decision FZ-D1, option (a), KNOWN_ISSUES.md "Owner decision record"):
  * the public ``handle() -> str`` compatibility contract is preserved;
  * a structured internal result is provided and consumed by the API;
  * ``handle()``'s return type is NOT changed and a typed exception is NOT the primary result channel.

What this increment classifies (and nothing else):
  * a workflow that failed (``WorkflowResult.success is False`` with no DEBT-020
    ``constraint_violations``) on the K4.2 branch and on the legacy branch;
  * an unexpected exception contained by the K4.2 / legacy / bridge branches.

What it deliberately does NOT decide (docs/engineering/FZ01_RESULT_CHANNEL_INCREMENT_1.md, section 6):
  * R1 (governance reject / escalate, planner and compilation rejections, the "unclassified" reply) and
    R2 (DEBT-020 constraint misses) keep today's ``success=True`` semantics. The ``...PinnedUnchanged``
    tests below pin that as TEMPORARY behaviour: they document it, they do not endorse it, and they do
    not close R1/R2. Some of those paths already emit ``orchestrator.query_failed`` while the result says
    success; that inconsistency is the open question.
  * R5: what ``handle()`` returns after a K4.2 workflow failure is unchanged (the workflow's output,
    usually ""). R6: ``POST /query`` publishes only the existing ``internal_error`` code and wording.

Reproduction source: the review's probes K3 and J2 (a failing adapter made the API report
``success: true`` with an empty answer); the real K4.2 stack is built by the repository's own
``tests.test_runtime_integration`` helpers.
"""
import dataclasses
import logging
import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from core.orchestrator import GovernanceVerdict, Orchestrator
from core.orchestrator_result import OrchestratorResult
from core.workflow.runtime import WorkflowResult
from interface import api as api_module
from tests.test_runtime_integration import _build_runtime_stack, _mock_llm_calls

QUERY = "Summarize the quarterly report."
RAW_ADAPTER_ERROR = "stub failure"  # FakeSuccessAdapter(fail=True): must never reach a caller
SHADOW = "core.orchestrator.shadow_learner.record_interaction"
API_FAILED_ANSWER = "I encountered an internal error. Check logs for details."


async def _run(tmp_path, *, k42: bool = True, adapter_fails: bool = False, call=None, patches=None):
    """Build the real stack, run one query through ``call(orchestrator)``, always close.

    ``patches`` maps a name to an unstarted ``unittest.mock.patch``; the started mocks are available
    afterwards as ``orchestrator._test_mocks[name]``. ``orchestrator._test_memory_write_mock`` wraps
    ``memory.write`` so every write the run made can be inspected.
    Returns (orchestrator, event_stream, memory, outcome_of_call)."""
    orchestrator, event_stream, memory, _, _ = _build_runtime_stack(
        tmp_path, use_k42_frontend=k42, adapter_fails=adapter_fails)
    p1, p2, p3 = _mock_llm_calls()
    started, mocks = [], {}
    try:
        with p1 as engine_cls, p2, p3:
            engine_cls.return_value.assemble_context = AsyncMock(return_value="")
            writes = patch.object(orchestrator.memory, "write",
                                  new=AsyncMock(wraps=orchestrator.memory.write))
            orchestrator._test_memory_write_mock = writes.start()
            started.append(writes)
            try:
                for name, p in (patches or {}).items():
                    mocks[name] = p.start()
                    started.append(p)
                outcome = await call(orchestrator)
            finally:
                for p in reversed(started):
                    p.stop()
    finally:
        await orchestrator.close()
    orchestrator._test_mocks = mocks
    return orchestrator, event_stream, memory, outcome


def _writes(orchestrator, content_type=None):
    calls = orchestrator._test_memory_write_mock.await_args_list
    if content_type is None:
        return calls
    return [c for c in calls if c.kwargs.get("content_type") == content_type]


async def _events(event_stream, event_type):
    return [e for e in await event_stream.query(limit=500) if e.event_type == event_type]


# ── The result type ────────────────────────────────────────────────────

class TestOrchestratorResultType:
    def test_defaults_describe_an_ordinary_success(self):
        r = OrchestratorResult(text="hi")
        assert (r.text, r.success, r.outcome) == ("hi", True, "success")
        assert r.error_type is None and r.error_ref is None and dict(r.metadata) == {}

    def test_is_immutable(self):
        r = OrchestratorResult(text="hi")
        with pytest.raises(dataclasses.FrozenInstanceError):
            r.success = False  # type: ignore[misc]

    def test_metadata_default_is_not_shared_between_instances(self):
        a, b = OrchestratorResult(text="a"), OrchestratorResult(text="b")
        assert a.metadata is not b.metadata

    def test_internal_normaliser_treats_a_plain_str_as_todays_success_and_passes_results_through(self):
        assert Orchestrator._as_result("plain") == OrchestratorResult(text="plain")
        failed = OrchestratorResult(text="x", success=False, outcome="internal_error")
        assert Orchestrator._as_result(failed) is failed


# ── K4.2 branch: workflow failure ──────────────────────────────────────

class TestK42WorkflowFailure:
    @pytest.mark.asyncio
    async def test_failed_workflow_is_reported_as_a_failure_not_a_success(self, tmp_path):
        _, _, _, result = await _run(
            tmp_path, adapter_fails=True, call=lambda o: o.handle_result(QUERY))
        assert result.success is False
        assert result.outcome == "workflow_failed"
        assert result.error_type == "WorkflowFailure"
        uuid.UUID(result.error_ref)  # an opaque reference, not error text
        assert RAW_ADAPTER_ERROR not in result.text  # CWE-209: raw failure text stays internal

    @pytest.mark.asyncio
    async def test_handle_is_unchanged_for_existing_callers_pinned_pending_R5(self, tmp_path):
        """Pinned, not endorsed. After a K4.2 workflow failure handle() still returns exactly what it
        returned before this increment: the workflow's output, here "". The failure is now visible
        through handle_result(); whether handle() itself should return an error message (as the legacy
        branch does) is open decision R5."""
        (tmp_path / "a").mkdir()
        (tmp_path / "b").mkdir()
        _, _, _, text = await _run(tmp_path / "a", adapter_fails=True, call=lambda o: o.handle(QUERY))
        _, _, _, result = await _run(tmp_path / "b", adapter_fails=True,
                                     call=lambda o: o.handle_result(QUERY))
        assert isinstance(text, str)
        assert text == ""
        assert text == result.text

    @pytest.mark.asyncio
    async def test_the_orchestrator_event_agrees_with_the_classification(self, tmp_path):
        _, event_stream, _, result = await _run(
            tmp_path, adapter_fails=True, call=lambda o: o.handle_result(QUERY))
        failed = await _events(event_stream, "orchestrator.query_failed")
        assert len(failed) == 1
        # The event carries error_type / error_ref (equal to the result's). It does not carry the
        # result's ``outcome`` field: that is derived from the classification, not copied from the event.
        assert failed[0].payload["error_type"] == result.error_type == "WorkflowFailure"
        assert failed[0].payload["error_ref"] == result.error_ref
        assert failed[0].payload["execution_path"] == "k42_cognitive_frontend"
        assert "outcome" not in failed[0].payload
        # The raw error stays on the internal event channel only (same as the legacy branch).
        assert RAW_ADAPTER_ERROR in failed[0].payload["error"]
        assert not await _events(event_stream, "orchestrator.query_completed")

    @pytest.mark.asyncio
    async def test_exactly_what_a_failed_run_persists(self, tmp_path):
        """Failed interactions are not stored as answers; evidence of the failure still is."""
        orch, _, _, _ = await _run(
            tmp_path, adapter_fails=True, call=lambda o: o.handle_result(QUERY),
            patches={"shadow": patch(SHADOW)})
        assert _writes(orch, "interaction") == []          # no interaction record
        orch.context.save.assert_not_called()               # no short-term context entry
        orch._test_mocks["shadow"].assert_not_called()      # no shadow-learning call
        written = {c.kwargs.get("content_type") for c in _writes(orch)}
        # The post-execution hooks are unchanged: their evaluation / reflection records are still written.
        assert {"evaluation", "reflection"} <= written

    @pytest.mark.asyncio
    async def test_post_execution_evaluation_still_runs_on_failure_unchanged(self, tmp_path):
        _, event_stream, _, _ = await _run(
            tmp_path, adapter_fails=True, call=lambda o: o.handle_result(QUERY))
        started = {e.payload.get("worker_type") for e in await _events(event_stream, "worker.started")}
        assert "EvaluatorWorker" in started

    @pytest.mark.asyncio
    async def test_success_path_is_unchanged(self, tmp_path):
        orch, event_stream, _, result = await _run(
            tmp_path, call=lambda o: o.handle_result(QUERY), patches={"shadow": patch(SHADOW)})
        assert result.success is True and result.outcome == "success"
        assert result.error_type is None and result.error_ref is None
        assert "stub answer to" in result.text
        completed = await _events(event_stream, "orchestrator.query_completed")
        assert len(completed) == 1 and completed[0].payload["outcome"] == "success"
        assert not await _events(event_stream, "orchestrator.query_failed")
        assert len(_writes(orch, "interaction")) == 1
        orch.context.save.assert_called_once()
        orch._test_mocks["shadow"].assert_called_once()

    @pytest.mark.asyncio
    async def test_handle_and_handle_result_agree_on_success(self, tmp_path):
        (tmp_path / "a").mkdir()
        (tmp_path / "b").mkdir()
        _, _, _, via_handle = await _run(tmp_path / "a", call=lambda o: o.handle(QUERY))
        _, _, _, via_result = await _run(tmp_path / "b", call=lambda o: o.handle_result(QUERY))
        assert isinstance(via_handle, str) and via_handle == via_result.text


# ── Shadow learning is a best-effort post-execution hook ──────────────

class TestShadowLearningIsBestEffort:
    @pytest.mark.asyncio
    async def test_a_shadow_learning_failure_does_not_invalidate_a_completed_request(self, tmp_path, caplog):
        boom = patch(SHADOW, side_effect=RuntimeError("shadow boom secret"))
        caplog.set_level(logging.WARNING)
        orch, event_stream, _, result = await _run(
            tmp_path, call=lambda o: o.handle_result(QUERY), patches={"shadow": boom})
        # The answer is available and the request succeeded ...
        assert result.success is True and result.outcome == "success"
        assert "stub answer to" in result.text
        # ... the interaction stays persisted ...
        assert len(_writes(orch, "interaction")) == 1
        orch.context.save.assert_called_once()
        # ... the orchestrator outcome stays successful ...
        completed = await _events(event_stream, "orchestrator.query_completed")
        assert len(completed) == 1 and completed[0].payload["outcome"] == "success"
        assert not await _events(event_stream, "orchestrator.query_failed")
        # ... and the secondary failure is observable in the log (type only, never the message).
        messages = [r.getMessage() for r in caplog.records]
        assert any("Shadow learning failed" in m and "RuntimeError" in m for m in messages)
        assert not any("shadow boom secret" in m for m in messages)

    def test_the_helper_swallows_and_logs_and_otherwise_passes_arguments_through(self, caplog):
        caplog.set_level(logging.WARNING)
        with patch(SHADOW, side_effect=ValueError("nope")):
            Orchestrator._record_shadow_interaction(query="q", answer="a", module_name="m", confidence=0.5)
        assert any("Shadow learning failed" in r.getMessage() and "ValueError" in r.getMessage()
                   for r in caplog.records)
        with patch(SHADOW) as ok:
            Orchestrator._record_shadow_interaction(query="q", answer="a", module_name="m", confidence=0.5)
        ok.assert_called_once_with(query="q", answer="a", module_name="m", confidence=0.5)


# ── Contained unexpected exceptions ────────────────────────────────────

class TestK42ContainedException:
    @pytest.mark.asyncio
    async def test_an_exception_in_a_critical_step_before_persistence_is_a_failure_and_persists_nothing(self, tmp_path):
        """The injected fault is in workflow execution (a critical operation BEFORE the persistence
        boundary), not in a post-execution hook."""
        async def call(o):
            o._workflow_runtime.execute = AsyncMock(side_effect=RuntimeError("secret internal detail"))
            return await o.handle_result(QUERY)

        orch, event_stream, _, result = await _run(
            tmp_path, call=call, patches={"shadow": patch(SHADOW)})
        assert result.success is False and result.outcome == "internal_error"
        assert result.error_type == "RuntimeError"
        assert "secret internal detail" not in result.text
        assert result.text == ("I'm sorry, something went wrong while processing "
                               "your request. Please try again.")  # unchanged from today
        failed = await _events(event_stream, "orchestrator.query_failed")
        assert failed and failed[-1].payload["error_type"] == "RuntimeError"
        assert _writes(orch, "interaction") == []
        orch.context.save.assert_not_called()
        orch._test_mocks["shadow"].assert_not_called()


class TestK42ConstraintViolationsPinnedUnchanged:
    """DEBT-020 behaviour is NOT changed by this increment and is pinned, not endorsed: a workflow that
    under-delivers against a measurable constraint still yields its output with a note, and the result
    still says success. Whether it should be ``success=False`` is open decision R2."""

    @pytest.mark.asyncio
    async def test_constraint_miss_keeps_output_note_and_success(self, tmp_path):
        missed = WorkflowResult(success=False, output="partial text", error="constraint",
                                constraint_violations=["asked for 500 words, produced 340"])

        async def call(o):
            o._workflow_runtime.execute = AsyncMock(return_value=missed)
            return await o.handle_result(QUERY)

        _, event_stream, _, result = await _run(tmp_path, call=call)
        assert "partial text" in result.text and "may not fully satisfy" in result.text
        assert result.success is True and result.outcome == "success"
        assert result.metadata["constraint_violations"] == ["asked for 500 words, produced 340"]
        assert await _events(event_stream, "orchestrator.response_incomplete")


# ── Legacy (K2.2) branch and compatibility bridge ──────────────────────

class TestLegacyBranch:
    @pytest.mark.asyncio
    async def test_workflow_failure_is_a_structured_failure_with_the_same_text(self, tmp_path):
        failed = WorkflowResult(success=False, error="legacy raw detail")

        async def call(o):
            o._workflow_runtime.execute = AsyncMock(return_value=failed)
            return await o.handle_result(QUERY)

        _, event_stream, _, result = await _run(tmp_path, k42=False, call=call)
        assert result.success is False and result.outcome == "workflow_failed"
        assert result.error_type == "WorkflowFailure"
        uuid.UUID(result.error_ref)
        assert result.text == f"Sorry, I encountered an internal error: WorkflowFailure (ref {result.error_ref})"
        ev = await _events(event_stream, "orchestrator.query_failed")
        assert ev and ev[-1].payload["error_ref"] == result.error_ref

    @pytest.mark.asyncio
    async def test_contained_exception_is_a_structured_failure(self, tmp_path):
        async def call(o):
            o._workflow_runtime.execute = AsyncMock(side_effect=RuntimeError("legacy secret"))
            return await o.handle_result(QUERY)

        _, _, _, result = await _run(tmp_path, k42=False, call=call)
        assert result.success is False and result.outcome == "internal_error"
        assert result.error_type == "RuntimeError"
        assert result.text == "Sorry, I encountered an internal error: RuntimeError"  # unchanged from today
        assert "legacy secret" not in result.text


class TestLegacyCompatibilityBridge:
    """The outermost contained exception: the branch reached when there is no workflow runtime."""

    @pytest.mark.asyncio
    async def test_contained_exception_is_a_structured_failure(self, tmp_path):
        async def call(o):
            o._workflow_runtime = None  # no runtime: the legacy compatibility bridge
            return await o.handle_result(QUERY)

        boom = patch("core.orchestrator.classify", side_effect=RuntimeError("bridge secret"))
        _, _, _, result = await _run(tmp_path, k42=False, call=call, patches={"classify": boom})
        assert result.success is False and result.outcome == "internal_error"
        assert result.error_type == "RuntimeError"
        assert result.text == "Sorry, I encountered an internal error: RuntimeError"
        assert "bridge secret" not in result.text


# ── R1: paths this increment deliberately leaves unclassified ──────────

class TestR1UnclassifiedPathsPinnedUnchanged:
    """TEMPORARY semantics, pinned so that increment 1 provably changes none of them. Pinned, not endorsed,
    and not a closure of R1: today these paths return ``success=True`` although some already emit
    ``orchestrator.query_failed``. Changing that is open owner decision R1."""

    @staticmethod
    def _governance(verdict):
        return SimpleNamespace(evaluate_action=lambda action: SimpleNamespace(
            verdict=verdict, reason="policy reason", governor="TestGovernor"))

    @pytest.mark.asyncio
    async def test_governance_reject(self, tmp_path):
        async def call(o):
            o._governance = self._governance(GovernanceVerdict.REJECT)
            return await o.handle_result(QUERY)

        _, event_stream, _, result = await _run(tmp_path, call=call)
        assert (result.success, result.outcome) == (True, "success")
        assert result.text == "This request was blocked by governance (TestGovernor): policy reason"
        assert await _events(event_stream, "orchestrator.rejected")

    @pytest.mark.asyncio
    async def test_governance_escalate(self, tmp_path):
        async def call(o):
            o._governance = self._governance(GovernanceVerdict.ESCALATE)
            return await o.handle_result(QUERY)

        _, event_stream, _, result = await _run(tmp_path, call=call)
        assert (result.success, result.outcome) == (True, "success")
        assert result.text == "This request requires human approval (TestGovernor): policy reason"
        assert await _events(event_stream, "orchestrator.escalated")

    @pytest.mark.asyncio
    async def test_planner_rejection(self, tmp_path):
        rejected = SimpleNamespace(status="rejected_precheck", impasse_detail="conflict", execution_plan=None)
        plan = patch("core.cognitive.planner.plan", new=AsyncMock(return_value=rejected))
        _, event_stream, _, result = await _run(
            tmp_path, call=lambda o: o.handle_result(QUERY), patches={"plan": plan})
        assert (result.success, result.outcome) == (True, "success")
        assert result.text == ("I found conflicting requirements in your request that I can't "
                               "resolve. Could you clarify what you'd like me to do?")
        failed = await _events(event_stream, "orchestrator.query_failed")
        assert [e.payload["error_type"] for e in failed] == ["PlannerRejection"]  # the event says failed

    @pytest.mark.asyncio
    async def test_compilation_rejected(self, tmp_path):
        rejected = SimpleNamespace(status="rejected", workflow_definition=None, governance_result=None)
        compile_ = patch("core.cognitive.compiler.compile", new=AsyncMock(return_value=rejected))
        _, event_stream, _, result = await _run(
            tmp_path, call=lambda o: o.handle_result(QUERY), patches={"compile": compile_})
        assert (result.success, result.outcome) == (True, "success")
        assert result.text == ("I'm sorry, I wasn't able to prepare your request for execution. "
                               "Please try rephrasing or simplifying your request.")
        failed = await _events(event_stream, "orchestrator.query_failed")
        assert [e.payload["error_type"] for e in failed] == ["CompilationRejected"]  # the event says failed

    @pytest.mark.asyncio
    async def test_unclassified_request(self, tmp_path):
        async def call(o):
            o._workflow_runtime = None  # legacy compatibility bridge
            return await o.handle_result(QUERY)

        nothing = patch("core.orchestrator.classify", return_value=[])
        _, event_stream, _, result = await _run(
            tmp_path, k42=False, call=call, patches={"classify": nothing})
        assert (result.success, result.outcome) == (True, "success")
        assert result.text == "I'm not sure which module should handle this. Could you rephrase?"
        done = await _events(event_stream, "orchestrator.query_completed")
        assert [e.payload["outcome"] for e in done] == ["unclassified"]


# ── POST /query consumes the structured result ────────────────────────

class _FakeOrchestrator:
    """handle() must not be what /query consumes any more."""
    def __init__(self, result=None, exc=None):
        self._result, self._exc = result, exc

    async def handle(self, *a, **kw):
        raise AssertionError("/query must consume handle_result(), not handle()")

    async def handle_result(self, *a, **kw):
        if self._exc is not None:
            raise self._exc
        return self._result


class TestQueryEndpoint:
    @pytest.mark.asyncio
    async def test_failed_workflow_is_no_longer_reported_as_success(self, tmp_path, monkeypatch):
        holder = {}

        async def call(o):
            monkeypatch.setattr(api_module, "_orchestrator", o)
            holder["resp"] = await api_module.query(api_module.QueryRequest(query=QUERY))

        await _run(tmp_path, adapter_fails=True, call=call)
        resp = holder["resp"]
        assert resp.success is False
        # Only the already-public code and wording are used (open decision R6).
        assert resp.error == "internal_error"
        assert resp.answer == API_FAILED_ANSWER
        uuid.UUID(resp.meta["error_id"])
        assert resp.meta["execution_id"]
        assert RAW_ADAPTER_ERROR not in resp.answer and RAW_ADAPTER_ERROR not in str(resp.meta)

    @pytest.mark.asyncio
    async def test_success_response_is_unchanged(self, tmp_path, monkeypatch):
        holder = {}

        async def call(o):
            monkeypatch.setattr(api_module, "_orchestrator", o)
            holder["resp"] = await api_module.query(api_module.QueryRequest(query=QUERY))

        await _run(tmp_path, call=call)
        resp = holder["resp"]
        assert resp.success is True and resp.error is None
        assert "stub answer to" in resp.answer
        assert resp.data == {"query": QUERY}
        assert set(resp.meta) == {"version", "orchestrator", "phase", "execution_id"}

    @pytest.mark.asyncio
    async def test_contained_exception_result_maps_to_internal_error_without_an_error_id(self, monkeypatch):
        monkeypatch.setattr(api_module, "_orchestrator", _FakeOrchestrator(OrchestratorResult(
            text="oops text", success=False, outcome="internal_error", error_type="RuntimeError")))
        resp = await api_module.query(api_module.QueryRequest(query="hi"))
        assert (resp.success, resp.error, resp.answer) == (False, "internal_error", API_FAILED_ANSWER)
        assert "error_id" not in resp.meta

    @pytest.mark.asyncio
    async def test_a_failure_never_echoes_the_orchestrators_text(self, monkeypatch):
        """A workflow's partial output (result.text) must not reach the caller as an answer."""
        monkeypatch.setattr(api_module, "_orchestrator", _FakeOrchestrator(OrchestratorResult(
            text="PARTIAL RAW OUTPUT", success=False, outcome="workflow_failed",
            error_type="WorkflowFailure", error_ref=str(uuid.uuid4()))))
        resp = await api_module.query(api_module.QueryRequest(query="hi"))
        assert resp.success is False and resp.error == "internal_error"
        assert "PARTIAL RAW OUTPUT" not in resp.answer and "PARTIAL RAW OUTPUT" not in str(resp.meta)

    @pytest.mark.asyncio
    async def test_success_result_maps_to_the_standard_success_contract(self, monkeypatch):
        monkeypatch.setattr(api_module, "_orchestrator",
                            _FakeOrchestrator(OrchestratorResult(text="fine")))
        resp = await api_module.query(api_module.QueryRequest(query="hi", execution_id="E-1"))
        assert (resp.success, resp.answer, resp.error) == (True, "fine", None)
        assert resp.meta["execution_id"] == "E-1"

    @pytest.mark.asyncio
    async def test_an_exception_raised_by_the_orchestrator_is_still_redacted(self, monkeypatch):
        monkeypatch.setattr(api_module, "_orchestrator", _FakeOrchestrator(
            exc=RuntimeError("psycopg2: connection to 10.0.0.5 failed, password=hunter2")))
        resp = await api_module.query(api_module.QueryRequest(query="hi"))
        assert resp.success is False and resp.error == "internal_error"
        assert resp.answer == API_FAILED_ANSWER
        assert "hunter2" not in resp.answer and "hunter2" not in str(resp.meta)
