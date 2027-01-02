"""Старые профили без голосовых полей читаются с дефолтами."""

from __future__ import annotations

from app.storage.assistant_storage import (
    DEFAULT_PERSONA_PROMPT,
    DEFAULT_SYSTEM_PROMPT,
    AssistantProfile,
    compose_system_prompt,
    default_assistant_profile,
)
from app.storage.persona_icons import DEFAULT_ICON


def test_old_profile_gets_voice_defaults() -> None:
    profile = AssistantProfile.model_validate(
        {
            "id": "abc12345",
            "name": "Старый",
            "system_prompt": DEFAULT_PERSONA_PROMPT,
            "text_model": "openai/gpt-4o-mini",
            "image_model": None,
            "image_size": None,
        }
    )

    assert profile.voice_mode == "auto"
    assert profile.icon == DEFAULT_ICON
    assert profile.tts_model is None
    assert profile.tts_voice is None
    assert profile.tts_role is None
    assert profile.tts_format is None
    assert profile.stt_language is None
    assert profile.vision_model is None
    assert profile.image_background is None
    assert profile.image_as_file == {}


def test_compose_system_prompt_appends_shared_rules() -> None:
    composed = compose_system_prompt("Ты строгий репетитор математики.")
    assert composed.startswith("Ты строгий репетитор математики.")
    assert str(DEFAULT_SYSTEM_PROMPT) in composed
    assert "generate_image" in composed
    assert "только инструменты из списка" in composed


def test_compose_system_prompt_strips_saved_tail() -> None:
    from app.prompts import known_tails

    already = f"Кастом.\n\n{known_tails()[0]}"
    composed = compose_system_prompt(already)
    assert composed.startswith("Кастом.")
    assert known_tails()[0] not in composed
    assert str(DEFAULT_SYSTEM_PROMPT) in composed


def test_default_profile_stores_persona_only() -> None:
    profile = default_assistant_profile()
    assert profile.system_prompt == DEFAULT_PERSONA_PROMPT
    assert profile.prompt_schema == 2
    assert str(DEFAULT_SYSTEM_PROMPT) not in profile.system_prompt
    assert str(DEFAULT_SYSTEM_PROMPT) in compose_system_prompt(profile.system_prompt)
