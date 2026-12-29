"""printf-аргументы structlog попадают в текст события, а не в positional_args."""

from __future__ import annotations

import json
import logging

import structlog

from app.infra.logging_setup import (
    bind_request_context,
    clear_request_context,
    configure_logging,
)


def _json_records(raw: str) -> list[dict[str, object]]:
    records: list[dict[str, object]] = []
    for line in raw.splitlines():
        line = line.strip()
        if line.startswith("{"):
            records.append(json.loads(line))
    return records


def test_percent_s_is_interpolated_into_json_event(capsys, monkeypatch) -> None:
    monkeypatch.setenv("LOG_REDACT_IDS", "0")
    root = logging.getLogger()
    previous_handlers = list(root.handlers)
    previous_level = root.level
    configure_logging()
    try:
        log = structlog.get_logger("test.positional.arguments")
        log.info("Redis: активная тема chat_id=%s topic_id=%s", 7, "t-1")
        log.info("state", chat_id=7)
        log.warning("PDF: страница %s слишком большая (%.0f px)", 2, 1500.4)
        logging.getLogger("test.foreign.arguments").info("file %s", "a.txt")
        out = capsys.readouterr().out
    finally:
        root.handlers.clear()
        for handler in previous_handlers:
            root.addHandler(handler)
        root.setLevel(previous_level)

    records = _json_records(out)
    ours = [
        item for item in records if item.get("logger") == "test.positional.arguments"
    ]
    assert [item["event"] for item in ours] == [
        "Redis: активная тема chat_id=7 topic_id=t-1",
        "state",
        "PDF: страница 2 слишком большая (1500 px)",
    ]
    assert all("positional_args" not in item for item in ours)
    assert ours[1]["chat_id"] == 7
    foreign = next(
        item for item in records if item.get("logger") == "test.foreign.arguments"
    )
    assert foreign["event"] == "file a.txt"
    assert "positional_args" not in foreign


def test_default_logging_hides_raw_identifiers(capsys, monkeypatch) -> None:
    monkeypatch.delenv("LOG_REDACT_IDS", raising=False)
    root = logging.getLogger()
    previous_handlers = list(root.handlers)
    previous_level = root.level
    configure_logging()
    try:
        bind_request_context(user_id=712345678901, chat_id=9988776655)
        structlog.get_logger("test.redact").info(
            "turn chat_id=%s", 9988776655, peer_id=44556677
        )
        logging.getLogger("test.foreign").info("user_id=%s", 712345678901)
        out = capsys.readouterr().out
    finally:
        clear_request_context()
        root.handlers.clear()
        for handler in previous_handlers:
            root.addHandler(handler)
        root.setLevel(previous_level)

    for raw in ("712345678901", "9988776655", "44556677"):
        assert raw not in out
    record = next(
        item for item in _json_records(out) if item.get("logger") == "test.redact"
    )
    for key in ("user_id", "chat_id", "peer_id"):
        assert str(record[key]).startswith("id:")
