"""FZ-01, increment 1: a structured internal result channel for Orchestrator.handle().

Contract (owner decision FZ-D1, option (a), KNOWN_ISSUES.md "Owner decision record"):
  * the public ``handle() -> str`` compatibility contract is preserved;
  * a structured internal result is provided and consumed by the API;
  * ``handle()``'s return type is NOT changed and a typed exception is NOT the primary channel.

What this increment classifies (and nothing else):
  * a workflow that failed (``WorkflowResult.success is False`` with no DEBT-020
    ``constraint_violations``) on the K4.2 branch and on the legacy branch;
  * an unexpected exception contained by the K4.2 / legacy branches.
Everything else (governance blocked / escalated, planner and compilation rejections, the
"unclassified" reply, DEBT-020 constraint notes, streaming, ``core/brain_api.py``) keeps today's
behaviour and is returned as ``success=True``; see docs/engineering/FZ01_RESULT_CHANNEL_INCREMENT_1.md
for the open classification decisions. The tests below that pin such unchanged behaviour say so.

Reproduction source: the review's probes K3 and J2 (a failing adapter made the API report
``success: true`` with an empty answer); the real K4.2 stack is built by the repository's own
``tests.test_runtime_integration`` helpers.
"""
import dataclasses
import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from core.orchestrator import Orchestrator
from core.orchestrator_result import OrchestratorResult
from core.workflow.runtime import WorkflowResult
from interface import api as api_module
from tests.test_runtime_integration import _build_runtime_stack, _mock_llm_calls

QUERY = "Summarize the quarterly report."
RAW_ADAPTER_ERROR = "stub failure"  # FakeSuccessAdapter(fail=True): must never reach a caller


async def _run(tmp_path, *, k42: bool = True, adapter_fails: bool = False, call=None, patches=()):
    """Build the real stack, run one query through ``call(orchestrator)``, always close.

    Returns (orchestrator, event_stream, memory, outcome_of_call)."""
    orchestrator, event_stream, memory, _, _ = _build_runtime_stack(
        tmp_path, use_k42_frontend=k42, adapter_fails=adapter_fails)
    p1, p2, p3 = _mock_llm_calls()
    try:
        with p1 as engine_cls, p2, p3:
            engine_cls.return_value.assemble_context = AsyncMock(return_value="")
            stack = [patch.object(orchestrator.memory, "write", new=AsyncMock(wraps=orchestrator.memory.write)),
                     *patches]
            mocks = [p.start() for p in stack]
            try:
                outcome = await call(orchestrator)
            finally:
                for p in reversed(stack):
                    p.stop()
    finally:
        await orchestrator.close()
    orchestrator._test_memory_write_mock = mocks[0]
    return orchestrator, event_stream, memory, outcome


def _interaction_writes(orchestrator):
    return [c for c in orchestrator._test_memory_write_mock.await_args_list
            if c.kwargs.get("content_type") == "interaction"]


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
        orch, events, _, result = await _run(
            tmp_path, adapter_fails=True, call=lambda o: o.handle_result(QUERY))
        assert result.success is False
        assert result.outcome == "workflow_failed"
        assert result.error_type == "WorkflowFailure"
        uuid.UUID(result.error_ref)  # an opaque reference, not error text
        assert result.text.strip() != ""  # the empty-output symptom of FZ-01
        assert result.error_ref in result.text
        assert RAW_ADAPTER_ERROR not in result.text  # CWE-209: raw failure text stays internal

    @pytest.mark.asyncio
    async def test_handle_keeps_returning_str_with_the_same_text(self, tmp_path):
        _, _, _, text = await _run(tmp_path, adapter_fails=True, call=lambda o: o.handle(QUERY))
        assert isinstance(text, str)
        assert text.strip() != ""
        assert "WorkflowFailure (ref " in text and RAW_ADAPTER_ERROR not in text

    @pytest.mark.asyncio
    async def test_the_orchestrator_event_agrees_with_the_result(self, tmp_path):
        _, event_stream, _, result = await _run(
            tmp_path, adapter_fails=True, call=lambda o: o.handle_result(QUERY))
        events = await event_stream.query(limit=500)
        failed = [e for e in events if e.event_type == "orchestrator.query_failed"]
        assert len(failed) == 1
        assert failed[0].payload["error_type"] == "WorkflowFailure"
        assert failed[0].payload["error_ref"] == result.error_ref
        assert failed[0].payload["execution_path"] == "k42_cognitive_frontend"
        # The raw error stays on the internal event channel only (same as the legacy branch).
        assert RAW_ADAPTER_ERROR in failed[0].payload["error"]
        assert not [e for e in events if e.event_type == "orchestrator.query_completed"]

    @pytest.mark.asyncio
    async def test_a_failed_interaction_is_not_persisted_as_if_it_were_an_answer(self, tmp_path):
        shadow = patch("core.orchestrator.shadow_learner.record_interaction")
        orch, _, _, _ = await _run(
            tmp_path, adapter_fails=True, call=lambda o: o.handle_result(QUERY), patches=[shadow])
        assert _interaction_writes(orch) == []
        orch.context.save.assert_not_called()

    @pytest.mark.asyncio
    async def test_post_execution_evaluation_still_runs_on_failure_unchanged(self, tmp_path):
        _, event_stream, _, _ = await _run(
            tmp_path, adapter_fails=True, call=lambda o: o.handle_result(QUERY))
        events = await event_stream.query(limit=500)
        started = {e.payload.get("worker_type") for e in events if e.event_type == "worker.started"}
        assert "EvaluatorWorker" in started

    @pytest.mark.asyncio
    async def test_success_path_is_unchanged(self, tmp_path):
        orch, event_stream, _, result = await _run(
            tmp_path, call=lambda o: o.handle_result(QUERY))
        assert result.success is True and result.outcome == "success"
        assert result.error_type is None and result.error_ref is None
        assert "stub answer to" in result.text
        events = await event_stream.query(limit=500)
        completed = [e for e in events if e.event_type == "orchestrator.query_completed"]
        assert len(completed) == 1 and completed[0].payload["outcome"] == "success"
        assert not [e for e in events if e.event_type == "orchestrator.query_failed"]
        assert len(_interaction_writes(orch)) == 1

    @pytest.mark.asyncio
    async def test_handle_and_handle_result_agree_on_success(self, tmp_path):
        (tmp_path / "a").mkdir()
        (tmp_path / "b").mkdir()
        _, _, _, via_handle = await _run(tmp_path / "a", call=lambda o: o.handle(QUERY))
        _, _, _, via_result = await _run(tmp_path / "b", call=lambda o: o.handle_result(QUERY))
        assert isinstance(via_handle, str) and via_handle == via_result.text


class TestK42ContainedException:
    @pytest.mark.asyncio
    async def test_an_unexpected_exception_is_a_failure_and_keeps_its_text(self, tmp_path):
        boom = patch("core.orchestrator.shadow_learner.record_interaction",
                     side_effect=RuntimeError("secret internal detail"))
        _, event_stream, _, result = await _run(
            tmp_path, call=lambda o: o.handle_result(QUERY), patches=[boom])
        assert result.success is False and result.outcome == "internal_error"
        assert result.error_type == "RuntimeError"
        assert "secret internal detail" not in result.text
        assert result.text == ("I'm sorry, something went wrong while processing "
                               "your request. Please try again.")  # unchanged from today
        events = await event_stream.query(limit=500)
        failed = [e for e in events if e.event_type == "orchestrator.query_failed"]
        assert failed and failed[-1].payload["error_type"] == "RuntimeError"


class TestK42ConstraintViolationsPinnedUnchanged:
    """DEBT-020 behaviour is NOT changed by this increment and is pinned, not endorsed: a workflow that
    under-delivers against a measurable constraint still yields its output with a note. Whether such a
    result should be ``success=False`` is open decision R2 in the increment note."""

    @pytest.mark.asyncio
    async def test_constraint_miss_keeps_output_and_note(self, tmp_path):
        missed = WorkflowResult(success=False, output="partial text", error="constraint",
                                constraint_violations=["asked for 500 words, produced 340"])

        async def call(o):
            o._workflow_runtime.execute = AsyncMock(return_value=missed)
            return await o.handle_result(QUERY)

        _, event_stream, _, result = await _run(tmp_path, call=call)
        assert "partial text" in result.text and "may not fully satisfy" in result.text
        assert result.outcome != "workflow_failed"
        assert result.metadata["constraint_violations"] == ["asked for 500 words, produced 340"]
        events = await event_stream.query(limit=500)
        assert [e for e in events if e.event_type == "orchestrator.response_incomplete"]


# ── Legacy (K2.2) branch ───────────────────────────────────────────────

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
        events = await event_stream.query(limit=500)
        ev = [e for e in events if e.event_type == "orchestrator.query_failed"]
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
        _, _, _, result = await _run(tmp_path, k42=False, call=call, patches=[boom])
        assert result.success is False and result.outcome == "internal_error"
        assert result.error_type == "RuntimeError"
        assert result.text == "Sorry, I encountered an internal error: RuntimeError"
        assert "bridge secret" not in result.text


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
        resp_holder = {}

        async def call(o):
            monkeypatch.setattr(api_module, "_orchestrator", o)
            resp_holder["resp"] = await api_module.query(api_module.QueryRequest(query=QUERY))

        await _run(tmp_path, adapter_fails=True, call=call)
        resp = resp_holder["resp"]
        assert resp.success is False
        assert resp.error == "workflow_failed"
        assert resp.answer.strip() != ""
        uuid.UUID(resp.meta["error_id"])
        assert resp.meta["error_id"] in resp.answer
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
        assert (resp.success, resp.error, resp.answer) == (False, "internal_error", "oops text")
        assert "error_id" not in resp.meta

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
        assert "hunter2" not in resp.answer and "hunter2" not in str(resp.meta)
