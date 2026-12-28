"""
tests/core/cognitive/test_debt046_compiler_precheck.py -- DEBT-046 (A3, A4, A5).

Planner -> Orchestrator -> Plan Compiler hand-off invariants, Compiler side.
Every test goes through the public ``compile()``. Expected diagnostics are
literal strings written from the acceptance criteria
(docs/engineering/debt-046/DEBT046_ACCEPTANCE_CRITERIA_DRAFT.md), never
derived from the implementation under test.

A4 literals below are the three pre-existing messages, byte for byte
(U+00A7 and U+2014 preserved).
"""
import pytest

from core.cognitive.compiler import CompilationStatus, compile as compile_plan
from core.cognitive.planner import ExecutionPlan, PlanStep

# A4: pre-existing messages, copied from the source at the baseline.
GOAL_REQUIRED = 'ExecutionPlan.goal_id is required (K4 \u00a716: "every plan has a goal")'
STEPS_EMPTY = (
    "ExecutionPlan.steps must be non-empty \u2014 an entry_node "
    "cannot be derived from zero steps"
)


def _dup(step_id: str) -> str:
    return f"Duplicate PlanStep.step_id: '{step_id}'"


class _Events:
    def __init__(self):
        self.events = []

    async def append(self, event_type, source, payload):
        self.events.append((event_type, source, payload))


class _ExplodingGovernance:
    """Raises if the Compiler consults governance (A5)."""

    def __init__(self):
        self.calls = 0

    def evaluate_action(self, action):
        self.calls += 1
        raise AssertionError("governance must not be consulted on structural rejection")


class _UnhashableStr(str):
    __hash__ = None  # hash() raises TypeError


class _HashableStr(str):
    pass


class _Bomb:
    """Member whose attribute access raises; must be skipped safely."""

    def __getattr__(self, name):
        raise RuntimeError("attribute access must not happen")


def _step(step_id) -> PlanStep:
    return PlanStep(step_id=step_id, description="d", capability_type="llm_completion")


_DEFAULT = object()


def _plan(goal_id="goal-1", steps=_DEFAULT) -> ExecutionPlan:
    if steps is _DEFAULT:
        steps = [_step("s1")]
    return ExecutionPlan(
        goal_id=goal_id, steps=steps, confidence=0.9,
        derived_from=[goal_id] if isinstance(goal_id, str) and goal_id else [],
    )


async def _run(plan):
    gov = _ExplodingGovernance()
    events = _Events()
    result = await compile_plan(plan, event_stream=events, governance=gov)
    return result, gov, events


async def _run_valid(plan):
    """Accepted plans legitimately reach governance; use the default kernel."""
    events = _Events()
    return await compile_plan(plan, event_stream=events), events


# ── category table: (id, plan factory, exact expected diagnostics) ─────────
CASES = [
    ("C1-object", lambda: object(),
     ["ExecutionPlan must be an ExecutionPlan, received object"]),
    ("C1-none", lambda: None,
     ["ExecutionPlan must be an ExecutionPlan, received NoneType"]),
    ("C2-empty", lambda: _plan(goal_id=""), [GOAL_REQUIRED]),
    ("C2-none", lambda: _plan(goal_id=None), [GOAL_REQUIRED]),
    ("C2-zero", lambda: _plan(goal_id=0), [GOAL_REQUIRED]),
    ("C3-int", lambda: _plan(goal_id=5),
     ["ExecutionPlan.goal_id must be a str, received int"]),
    ("C4-blank", lambda: _plan(goal_id="   "),
     ["ExecutionPlan.goal_id must not be blank"]),
    ("C5-none", lambda: _plan(steps=None),
     ["ExecutionPlan.steps must be a list, received NoneType"]),
    ("C5-tuple", lambda: _plan(steps=(_step("a"),)),
     ["ExecutionPlan.steps must be a list, received tuple"]),
    ("C5-str", lambda: _plan(steps="abc"),
     ["ExecutionPlan.steps must be a list, received str"]),
    ("C6-empty", lambda: _plan(steps=[]), [STEPS_EMPTY]),
    ("C7-object", lambda: _plan(steps=[object()]),
     ["ExecutionPlan.steps[0] must be a PlanStep, received object"]),
    ("C8-int", lambda: _plan(steps=[_step(7)]),
     ["PlanStep.step_id at index 0 must be a str, received int"]),
    ("C9-blank", lambda: _plan(steps=[_step(" \t")]),
     ["PlanStep.step_id at index 0 must not be blank"]),
    ("C10-unhashable", lambda: _plan(steps=[_step(_UnhashableStr("u"))]),
     ["PlanStep.step_id at index 0 must be hashable"]),
    ("C11-dup", lambda: _plan(steps=[_step("A"), _step("A")]), [_dup("A")]),
    ("C12-compound",
     lambda: _plan(goal_id="", steps=[
         object(), _step(5), _step(" "), _step(_UnhashableStr("u")),
         _step("A"), _step("A"),
     ]),
     [
         GOAL_REQUIRED,
         "ExecutionPlan.steps[0] must be a PlanStep, received object",
         "PlanStep.step_id at index 1 must be a str, received int",
         "PlanStep.step_id at index 2 must not be blank",
         "PlanStep.step_id at index 3 must be hashable",
         _dup("A"),
     ]),
]
IDS = [c[0] for c in CASES]


class TestA3Algorithm:
    @pytest.mark.asyncio
    @pytest.mark.parametrize("case_id,factory,expected", CASES, ids=IDS)
    async def test_category_exact_diagnostics(self, case_id, factory, expected):
        result, _, _ = await _run(factory())
        assert result.status == CompilationStatus.REJECTED_PRECHECK
        assert result.precheck_errors == expected

    @pytest.mark.asyncio
    async def test_identical_invalid_hashable_ids_are_not_duplicates(self):
        result, _, _ = await _run(_plan(steps=[_step(7), _step(7)]))
        assert result.precheck_errors == [
            "PlanStep.step_id at index 0 must be a str, received int",
            "PlanStep.step_id at index 1 must be a str, received int",
        ]

    @pytest.mark.asyncio
    async def test_duplicate_order_is_order_encountered(self):
        result, _, _ = await _run(_plan(
            steps=[_step(x) for x in ["A", "B", "C", "B", "A"]]))
        assert result.precheck_errors == [_dup("B"), _dup("A")]

    @pytest.mark.asyncio
    async def test_triple_repeat_yields_two_diagnostics(self):
        result, _, _ = await _run(_plan(steps=[_step("A")] * 1 + [_step("A"), _step("A")]))
        assert result.precheck_errors == [_dup("A"), _dup("A")]

    @pytest.mark.asyncio
    async def test_hashable_str_subclass_is_accepted(self):
        result, _ = await _run_valid(_plan(steps=[_step(_HashableStr("ok"))]))
        assert result.status == CompilationStatus.COMPILED

    @pytest.mark.asyncio
    async def test_hashable_str_subclass_participates_in_duplicates(self):
        result, _, _ = await _run(_plan(
            steps=[_step(_HashableStr("x")), _step(_HashableStr("x"))]))
        assert result.precheck_errors == [_dup("x")]

    @pytest.mark.asyncio
    async def test_unhashable_str_subclass_reported_once_never_duplicate_checked(self):
        u = _UnhashableStr("u")
        result, _, _ = await _run(_plan(steps=[_step(u), _step(u)]))
        assert result.precheck_errors == [
            "PlanStep.step_id at index 0 must be hashable",
            "PlanStep.step_id at index 1 must be hashable",
        ]

    @pytest.mark.asyncio
    async def test_sentinel_member_attribute_access_is_never_triggered(self):
        result, _, _ = await _run(_plan(steps=[_Bomb(), _step("ok")]))
        assert result.precheck_errors == [
            "ExecutionPlan.steps[0] must be a PlanStep, received _Bomb"]

    @pytest.mark.asyncio
    async def test_invalid_container_skips_all_member_checks(self):
        # Nothing iterated: a str container would otherwise yield characters.
        result, _, _ = await _run(_plan(steps="abc"))
        assert result.precheck_errors == [
            "ExecutionPlan.steps must be a list, received str"]

    @pytest.mark.asyncio
    async def test_diagnostics_never_use_repr_of_caller_data(self):
        class Evil:
            def __repr__(self):
                raise AssertionError("repr() must not be called")

            __str__ = __repr__

        result, _, _ = await _run(_plan(goal_id=Evil(), steps=[Evil(), _step(Evil())]))
        assert result.status == CompilationStatus.REJECTED_PRECHECK

    @pytest.mark.asyncio
    async def test_ambiguous_truthiness_goal_id_does_not_raise(self):
        class Ambiguous:
            def __bool__(self):
                raise ValueError("ambiguous")

        result, _, _ = await _run(_plan(goal_id=Ambiguous()))
        assert result.precheck_errors == [
            "ExecutionPlan.goal_id must be a str, received Ambiguous"]

    @pytest.mark.asyncio
    async def test_valid_plan_is_unaffected(self):
        result, _ = await _run_valid(_plan())
        assert result.status == CompilationStatus.COMPILED
        assert result.precheck_errors == []


class TestA4PreservedLiterals:
    @pytest.mark.asyncio
    async def test_goal_required_is_byte_for_byte(self):
        result, _, _ = await _run(_plan(goal_id=""))
        assert result.precheck_errors == [GOAL_REQUIRED]
        assert "\u00a7" in result.precheck_errors[0]

    @pytest.mark.asyncio
    async def test_steps_empty_is_byte_for_byte(self):
        result, _, _ = await _run(_plan(steps=[]))
        assert result.precheck_errors == [STEPS_EMPTY]
        assert "\u2014" in result.precheck_errors[0]

    @pytest.mark.asyncio
    async def test_duplicate_is_byte_for_byte(self):
        result, _, _ = await _run(_plan(steps=[_step("dup"), _step("dup")]))
        assert result.precheck_errors == ["Duplicate PlanStep.step_id: 'dup'"]


class TestA5BypassesCompilerGovernance:
    @pytest.mark.asyncio
    @pytest.mark.parametrize("case_id,factory,expected", CASES, ids=IDS)
    async def test_structural_rejection_never_reaches_governance(
            self, case_id, factory, expected):
        result, gov, events = await _run(factory())
        assert result.status == CompilationStatus.REJECTED_PRECHECK
        assert gov.calls == 0                      # no plan_compile evaluation
        assert result.governance_result is None    # no Compiler verdict
        assert events.events == []                 # no plan_rejected / plan_compiled
