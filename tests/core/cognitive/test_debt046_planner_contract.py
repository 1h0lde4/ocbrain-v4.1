"""
tests/core/cognitive/test_debt046_planner_contract.py -- DEBT-046 (A1).

Contract: a postcondition of Planner.plan() -- NOT a constructor invariant.
Whenever plan() returns READY_FOR_COMPILATION, execution_plan is an
ExecutionPlan; every other status carries none.
"""
import dataclasses
import typing
from typing import Optional

import pytest

from core.cognitive import planner as planner_module
from core.cognitive.planner import (
    ExecutionPlan, PlannerResult, PlannerStatus,
)


class TestPlannerResultShape:
    def test_execution_plan_annotation_is_optional_execution_plan(self):
        hints = typing.get_type_hints(PlannerResult)
        assert hints["execution_plan"] == Optional[ExecutionPlan]

    def test_four_fields_unchanged(self):
        assert [f.name for f in dataclasses.fields(PlannerResult)] == [
            "status", "execution_plan", "impasse_detail", "operation_id"]

    def test_defaults_are_unchanged(self):
        result = PlannerResult()
        assert result.status == PlannerStatus.READY_FOR_COMPILATION
        assert result.execution_plan is None
        assert result.impasse_detail is None
        assert result.operation_id is None

    def test_no_post_init_so_the_contract_is_not_enforced_by_the_constructor(self):
        assert "__post_init__" not in vars(PlannerResult)
        PlannerResult(status=PlannerStatus.READY_FOR_COMPILATION, execution_plan=None)

    def test_docstring_states_the_postcondition_and_that_default_is_not_valid(self):
        doc = PlannerResult.__doc__
        assert "postcondition" in doc
        assert "not valid for hand-off" in doc
