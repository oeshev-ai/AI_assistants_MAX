"""App memory modules re-export the core implementations."""

from __future__ import annotations

from assistant_core.memory import extractor as core_extractor
from assistant_core.memory import file_facts as core_file_facts
from assistant_core.memory import retrieve as core_retrieve

from app.infra.settings import get_settings
from app.memory import extractor, file_facts, retrieve


def test_extractor_is_core() -> None:
    assert extractor.parse_fact_ops is core_extractor.parse_fact_ops
    assert extractor.extract_turn is core_extractor.extract_turn
    assert extractor.choice_text is core_extractor.choice_text
    assert extractor.token_pair is core_extractor.token_pair


def test_retrieve_is_core() -> None:
    assert retrieve.load_memory_block is core_retrieve.load_memory_block
    assert retrieve.rank_facts is core_retrieve.rank_facts


def test_file_facts_is_core() -> None:
    assert file_facts.run_file_facts is core_file_facts.run_file_facts
    assert file_facts.select_even_chunks is core_file_facts.select_even_chunks
    assert file_facts.request_file_facts is core_file_facts.request_file_facts


def test_max_1c_defaults() -> None:
    settings = get_settings()
    pin = settings.memory_retrieve_pin_kinds
    cosine = settings.memory_retrieve_min_cosine
    parser = settings.memory_explicit_chat_parser
    inline = settings.memory_file_facts_inline
    reserve = settings.memory_file_facts_reserve_window
    assert pin is not None
    assert cosine is not None
    assert parser is not None
    assert inline is not None
    assert reserve is not None
    assert pin == ("explicit", "dialogue")
    assert cosine == 0.0
    assert parser is True
    assert inline is False
    assert reserve is True
    assert settings.memory_retrieve_pin_limit == 20
    assert settings.memory_prompt_tokens_personal == 400
    assert settings.memory_prompt_tokens_document == 200
    assert settings.memory_document_min_cosine == 0.0
    assert settings.memory_extract_max_ops == 5
