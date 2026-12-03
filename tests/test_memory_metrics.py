"""Gauge активных фактов не хранит их текст."""

from __future__ import annotations

from app.infra.metrics import MEMORY_FACTS_ACTIVE, set_memory_facts_active


def test_memory_facts_active_gauge() -> None:
    set_memory_facts_active(4)
    assert MEMORY_FACTS_ACTIVE._value.get() == 4
    set_memory_facts_active(-1)
    assert MEMORY_FACTS_ACTIVE._value.get() == 0
