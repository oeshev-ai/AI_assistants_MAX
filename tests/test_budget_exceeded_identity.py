"""App BudgetExceededError is the core class, not a copy."""

from __future__ import annotations

from assistant_core.cost import BudgetExceededError as CoreBudgetExceededError

from app.infra.cost_tracker import BudgetExceededError


def test_budget_exceeded_error_is_core_class() -> None:
    assert BudgetExceededError is CoreBudgetExceededError
