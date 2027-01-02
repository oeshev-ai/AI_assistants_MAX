"""Start-smoke without polling: settings, bind, handlers, tools, log."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


PROFILES = (
    "all_on",
    "text_only",
    "office",
    "no_memory",
    "rag_only",
    "docs_only",
    "no_external",
)
NEGATIVES = (
    "rag_without_s3",
    "save_offer_without_rag",
    "albums_without_vision",
    "search_without_key",
    "all_on_without_optional_key",
)


def _base_env() -> None:
    os.environ.setdefault("ENVIRONMENT", "development")
    os.environ.setdefault("MEMORY_S3_PREFIX", "memory/max/")
    os.environ.setdefault("TAVILY_API_KEY", "smoke-tavily")
    os.environ.setdefault("OPENWEATHER_API_KEY", "smoke-weather")
    os.environ.setdefault("EXCHANGERATE_API_KEY", "smoke-fx")
    os.environ.setdefault("YC_BUCKET_NAME", "smoke-bucket")
    os.environ.setdefault("YC_ACCESS_KEY_ID", "smoke-id")
    os.environ.setdefault("YC_SECRET_ACCESS_KEY", "smoke-secret")
    os.environ.setdefault("UPLOAD_PUBLIC_BASE_URL", "https://example.test")
    os.environ.setdefault("PROXYAPI_API_KEY", "smoke-proxy")
    os.environ.setdefault("POLZA_API_KEY", "smoke-polza")


def _apply_profile(profile: str) -> None:
    os.environ["CAPABILITY_PROFILE"] = profile
    if profile in {"all_on", "office", "no_external"}:
        os.environ["MEMORY_ENABLED"] = "1"
    if profile in {"rag_only", "docs_only"}:
        os.environ.pop("MEMORY_ENABLED", None)
    if profile == "no_external":
        os.environ.pop("TAVILY_API_KEY", None)
        os.environ.pop("OPENWEATHER_API_KEY", None)
        os.environ.pop("EXCHANGERATE_API_KEY", None)
    if profile in {"text_only", "no_memory"}:
        os.environ["MEMORY_ENABLED"] = "0"


def _apply_negative(name: str) -> None:
    os.environ["CAPABILITY_PROFILE"] = "all_on"
    os.environ["MEMORY_ENABLED"] = "1"
    if name == "rag_without_s3":
        os.environ["CAPABILITY_MEMORY_RAG"] = "1"
        os.environ["CAPABILITY_MEMORY_STORE"] = "1"
        os.environ["CAPABILITY_S3"] = "0"
        os.environ.pop("YC_BUCKET_NAME", None)
        os.environ.pop("YC_ACCESS_KEY_ID", None)
        os.environ.pop("YC_SECRET_ACCESS_KEY", None)
    elif name == "save_offer_without_rag":
        os.environ["MEMORY_ENABLED"] = "0"
        os.environ["CAPABILITY_SAVE_OFFER"] = "1"
        os.environ["CAPABILITY_MEMORY_RAG"] = "0"
        os.environ["CAPABILITY_MEMORY_STORE"] = "1"
    elif name == "albums_without_vision":
        os.environ["CAPABILITY_ALBUMS"] = "1"
        os.environ["CAPABILITY_VISION_IN"] = "0"
        os.environ["CAPABILITY_IMAGE_EDIT"] = "0"
    elif name == "search_without_key":
        os.environ["CAPABILITY_WEB_SEARCH"] = "1"
        os.environ.pop("TAVILY_API_KEY", None)
    elif name == "all_on_without_optional_key":
        os.environ.pop("TAVILY_API_KEY", None)
    else:
        raise SystemExit(f"unknown negative {name}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--profile", choices=PROFILES)
    parser.add_argument("--negative", choices=NEGATIVES)
    args = parser.parse_args()
    _base_env()
    if args.negative:
        _apply_negative(args.negative)
    else:
        _apply_profile(args.profile or "all_on")

    from app.bot.handlers import _register_handlers
    from app.infra.settings import bind_core, get_settings, require_valid_settings
    from app.llm.assist_ai import AssistAIClient, AssistAIConfig
    from app.max.dispatcher import Dispatcher

    bind_core()
    require_valid_settings()
    dispatcher = Dispatcher()
    _register_handlers(dispatcher)
    client = AssistAIClient(AssistAIConfig.from_env())
    from app.llm.capability_registry import register_capability_tools

    register_capability_tools(client, memory_store=object())
    tools = [item.get("function", {}).get("name") for item in client.get_tools_schema()]
    settings = get_settings()
    if settings.capabilities.enabled("text_chat") and not tools:
        raise SystemExit("no tools")
    if settings.capabilities.profile not in PROFILES:
        raise SystemExit("bad profile")
    print("capability_start_smoke_ok", settings.capability_profile, len(tools))


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as exc:
        print(f"capability_start_smoke_failed {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
