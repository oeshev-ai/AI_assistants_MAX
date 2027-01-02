"""Normalize saved profiles to prompt_schema=2. Dry-run is required."""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _known_tails() -> tuple[str, ...]:
    try:
        from app.prompts import known_tails

        return known_tails()
    except Exception:
        path = ROOT / "prompts" / "known_tails.json"
        if not path.is_file():
            path = Path("/tmp/known_tails.json")  # noqa: S108
        raw = json.loads(path.read_text(encoding="utf-8"))
        return tuple(str(item) for item in raw)


def _strip(text: str, tails: tuple[str, ...]) -> str:
    cleaned = text
    for tail in tails:
        if tail and tail in cleaned:
            cleaned = cleaned.replace(tail, "")
    return " ".join(cleaned.split()).strip() if cleaned != text else cleaned.strip()


def _persona_default() -> str:
    try:
        from app.prompts import persona_default

        return persona_default()
    except Exception:
        path = ROOT / "prompts" / "persona_default.txt"
        if not path.is_file():
            path = Path("/tmp/persona_default.txt")  # noqa: S108
        return path.read_text(encoding="utf-8").strip()


def _preset_bodies() -> set[str]:
    try:
        from app.storage.assistant_presets import ASSISTANT_PRESETS

        return {item.system_prompt.strip() for item in ASSISTANT_PRESETS}
    except Exception:
        return set()


def _embedded(prompt: str, tails: tuple[str, ...]) -> bool:
    for tail in tails:
        if not tail or tail not in prompt:
            continue
        if prompt.endswith(tail) or prompt.endswith("\n\n" + tail):
            continue
        return True
    return False


def _scan_redis() -> list[dict[str, object]]:
    import redis

    url = os.environ.get("REDIS_URL", "").strip()
    if not url:
        host = os.environ.get("REDIS_HOST", "").strip()
        password = os.environ.get("REDIS_PASSWORD", "")
        port = os.environ.get("REDIS_PORT", "6379").strip() or "6379"
        if not host:
            raise SystemExit("REDIS_URL missing")
        auth = f":{password}@" if password else ""
        url = f"redis://{auth}{host}:{port}/0"
    client = redis.Redis.from_url(
        url, decode_responses=True, socket_connect_timeout=5, socket_timeout=30
    )
    client.ping()
    rows: list[dict[str, object]] = []
    for key in client.scan_iter(match="chat:*:assistants", count=500):
        mapping = client.hgetall(key)
        for raw in mapping.values():
            try:
                payload = json.loads(raw)
            except json.JSONDecodeError:
                rows.append({"prompt_schema": None, "system_prompt": ""})
                continue
            if not isinstance(payload, dict):
                rows.append({"prompt_schema": None, "system_prompt": ""})
                continue
            rows.append(
                {
                    "prompt_schema": payload.get("prompt_schema"),
                    "system_prompt": str(payload.get("system_prompt") or ""),
                }
            )
    return rows


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", required=True)
    parser.add_argument("--input", type=Path, help="JSON list of profile objects")
    parser.add_argument("--redis", action="store_true", help="Read chat:*:assistants")
    args = parser.parse_args()
    if not args.dry_run:
        raise SystemExit("dry-run is required")

    try:
        from app.infra.settings import bind_core

        bind_core()
    except Exception:
        pass

    tails = _known_tails()
    persona = _persona_default()
    presets = _preset_bodies()
    rows: list[dict[str, object]] = []
    if args.redis:
        rows = _scan_redis()
    elif args.input is not None:
        rows = json.loads(args.input.read_text(encoding="utf-8"))

    scanned = 0
    would_change = 0
    already_v2 = 0
    embedded = 0
    custom = 0
    schema_missing = 0
    for row in rows:
        scanned += 1
        schema = row.get("prompt_schema")
        if schema != 2:
            schema_missing += 1
        prompt = str(row.get("system_prompt") or "")
        stripped = _strip(prompt, tails)
        if _embedded(prompt, tails):
            embedded += 1
        body = stripped.strip()
        if body and body != persona and body not in presets:
            custom += 1
        if schema == 2 and stripped == prompt:
            already_v2 += 1
            continue
        # would_change is a stored-text change. A missing schema with the same
        # text is counted in schema_missing and does not rewrite the persona.
        if stripped != prompt:
            would_change += 1
    print(
        json.dumps(
            {
                "dry_run": True,
                "as_of_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "scanned": scanned,
                "already_v2": already_v2,
                "would_change": would_change,
                "embedded": embedded,
                "custom": custom,
                "schema_missing": schema_missing,
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
