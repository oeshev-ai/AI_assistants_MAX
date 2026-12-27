"""Write audit/divergence.csv with one-line rationales."""

from __future__ import annotations

import csv
from pathlib import Path

CMP = Path(r"D:\AI_assistants_MAX\audit\raw\tree_compare.csv")
OUT = Path(r"D:\AI_assistants_MAX\audit\divergence.csv")

# path -> (canonical, rationale, risk)
R = {
    "app/bot/__init__.py": ("max", "MAX/VK add python_version fail-fast; TG docstring still Telegram", "low"),
    "app/bot/__main__.py": ("max", "MAX/VK call ensure_supported_python before main", "low"),
    "app/bot/handlers/photo.py": ("max", "MAX accepts every image in a message as album frames; TG takes last photo size", "med"),
    "app/bot/screens/topics.py": ("max", "TG button text 'Готово' vs MAX/VK '🟢Готово' — UI chrome", "low"),
    "app/infra/circuit_breaker.py": ("max", "MAX/VK dropped unused circuit() decorator; TG still has it", "low"),
    "app/infra/cost_tracker.py": ("merge-needed", "TG has demo billing keys/TTL; MAX/VK always track user spend", "high"),
    "app/infra/health_server.py": ("max", "MAX/VK use aiohttp AppKey; TG still uses string key (pytest warning)", "low"),
    "app/infra/job_queue.py": ("merge-needed", "TG maps memory queue failures to 'памяти'; MAX/VK collapsed that branch", "med"),
    "app/infra/rate_limiter.py": ("max", "TG demo-tier limits; MAX/VK removed demo branch", "med"),
    "app/infra/worker.py": ("max", "MAX/VK add arq health_check_interval=30; TG still requires demo_pass config", "med"),
    "app/llm/assist_ai.py": ("max", "comment only: ассистента vs персоны", "low"),
    "app/llm/chat_runtime.py": ("max", "MAX/VK split payload/delta/billing out of chat_runtime", "med"),
    "app/llm/context.py": ("tg", "TG still exports CONTEXT_SAFETY_MARGIN_PCT and RESPONSE_RESERVE_TOKENS=4096", "low"),
    "app/llm/image_ops.py": ("max", "MAX/VK split scope/sizing/tool; TG monolith + demo-unrelated image path", "med"),
    "app/llm/media_api.py": ("max", "MAX/VK split media_types/cdn/video_api/audio_api; TG 1792 LOC remains", "med"),
    "app/llm/openweather.py": ("max", "TG keeps unused WeatherCondition model", "low"),
    "app/llm/polza_media.py": ("max", "MAX/VK split FLARE vs FLUX aspect catalogs; TG older combined table", "med"),
    "app/llm/search_tool.py": ("max", "comment/docstring only", "low"),
    "app/llm/tooling.py": ("max", "TG filters tools through demo_pass; MAX/VK expose full registry", "med"),
    "app/llm/transport.py": ("max", "MAX/VK document httpx timeout=None pitfall; TG keeps local 429 constants", "low"),
    "app/media/upload_server.py": ("max", "MAX/VK XHR upload page, 1MiB chunks, CORS origin helper; TG fetch+PUT fallback", "high"),
    "app/memory/extract_jobs.py": ("max", "TG skips extract for demo users", "med"),
    "app/memory/extractor.py": ("merge-needed", "TG has chat 'Запомни:' parser; MAX/VK renamed helpers and dropped demo guard", "high"),
    "app/memory/file_facts.py": ("max", "MAX/VK background file-facts when queue absent; TG waits inline", "med"),
    "app/memory/ingest.py": ("max", "TG rejects ingest for demo users", "med"),
    "app/memory/retrieve.py": ("merge-needed", "TG pins explicit facts + min_cosine 0.35; MAX/VK min_cosine 0.0 without pin", "high"),
    "app/memory/save_flow.py": ("max", "TG blocks memory save in demo", "med"),
    "app/memory/search_tool.py": ("merge-needed", "TG search_memory also returns remembered facts; MAX/VK files only", "high"),
    "app/storage/assistant_presets.py": ("max", "MAX/VK longer icon field and literal emoji presets", "low"),
    "app/storage/assistant_storage.py": ("merge-needed", "TG prompt still injects remembered facts across topics; MAX/VK web_search wording", "high"),
    "app/storage/persona_icons.py": ("max", "MAX/VK normalize ZWJ emoji and default icon", "low"),
    "app/storage/redis_config.py": ("max", "comment only: ассистентов vs персон", "low"),
    "app/storage/s3_storage.py": ("max", "MAX/VK CORS ensure/match helpers; TG simpler upload_cors_rule", "med"),
    "app/storage/upload_sessions.py": ("max", "prompt_message_ids allow str|int because MAX ids are strings", "low"),
    "bot.py": ("max", "MAX/VK python_version gate", "low"),
    "worker.py": ("max", "MAX/VK python_version gate", "low"),
    "app/infra/security.py": ("merge-needed", "VK additionally masks access_token= and vk1. keys", "low"),
    "app/memory/embeddings.py": ("vk", "VK longer 429 backoff for embeddings; TG==MAX still short retries", "med"),
    "app/bot/constants.py": ("adapter", "re-export hub of platform Bot/Dispatcher/types", "high"),
    "app/bot/file_retry.py": ("adapter", "imports platform RetryAfter/types", "med"),
    "app/bot/handlers/assistants.py": ("adapter", "platform keyboards, demo hooks in TG, VK extra screens", "high"),
    "app/bot/handlers/chat.py": ("adapter", "text limit copy and platform Message types", "med"),
    "app/bot/handlers/commands.py": ("adapter", "help text, demo leftovers, VK menu differences", "high"),
    "app/bot/handlers/media.py": ("adapter", "download path and attachment shapes differ", "high"),
    "app/bot/handlers/memory.py": ("adapter", "aiogram vs MAX/VK types; TG demo fixtures", "med"),
    "app/bot/handlers/memory_files.py": ("adapter", "download helper and TG demo; MAX still names telegram download", "med"),
    "app/bot/handlers/presets.py": ("adapter", "TG demo fixtures; small MAX/VK UI diffs", "med"),
    "app/bot/handlers/register.py": ("adapter", "handler registration and demo_pass in TG", "med"),
    "app/bot/handlers/settings.py": ("adapter", "VK extra settings UI; TG demo", "high"),
    "app/bot/handlers/topics.py": ("adapter", "TG demo sandbox; platform callbacks", "med"),
    "app/bot/image_retry.py": ("adapter", "platform exception types", "med"),
    "app/bot/main.py": ("adapter", "polling/webhook wiring per platform", "high"),
    "app/bot/middleware.py": ("adapter", "TG DemoLimitMiddleware; MAX/VK allowlist only", "high"),
    "app/bot/models.py": ("adapter", "clip helpers and platform text limits", "med"),
    "app/bot/photo_flow.py": ("adapter", "RetryAfter class and leftover telegram log names", "med"),
    "app/bot/runtime.py": ("merge-needed", "TG 3755 LOC god-module; MAX/VK re-export hub after split", "high"),
    "app/bot/screens/__init__.py": ("adapter", "TG still exports demo screens", "low"),
    "app/bot/screens/assistants.py": ("adapter", "keyboard chrome", "low"),
    "app/bot/screens/draft.py": ("adapter", "VK extra draft UI", "med"),
    "app/bot/screens/memory.py": ("adapter", "text limits and keyboard types", "low"),
    "app/bot/screens/presets.py": ("adapter", "text helpers differ by platform", "low"),
    "app/bot/screens/settings.py": ("adapter", "VK settings layout diverged strongly", "high"),
    "app/bot/states.py": ("adapter", "FSM import path aiogram vs app.max/app.vk", "low"),
    "app/bot/video_retry.py": ("adapter", "platform exception types", "med"),
    "app/infra/access.py": ("adapter", "TELEGRAM_/MAX_/VK_ALLOWED_USER_IDS", "low"),
    "app/infra/metrics.py": ("merge-needed", "TG demo counters; VK adds vk_flood_retries", "med"),
    "app/infra/settings.py": ("adapter", "platform token/webhook/allowlist properties", "high"),
    "app/llm/vision.py": ("merge-needed", "TG aiogram download; MAX URL download still named telegram; VK download moved to upload_flow", "high"),
    "app/media/media_tools.py": ("merge-needed", "MAX file_id on UserMedia; VK remember_recent_media; TG neither", "high"),
    "app/media/media_utils.py": ("merge-needed", "TG has fit_image_size_to_ratio and 14MiB STT chunks; MAX 15MiB; VK extra helpers", "med"),
    "app/memory/save_offer.py": ("adapter", "keyboard types: aiogram vs app.max vs injected factory in VK", "med"),
    "app/bot/chat_turn.py": ("adapter", "MAX held_av carry; VK recent media + stream interval helper", "high"),
    "app/bot/nav_screens.py": ("adapter", "small MAX/VK UI differences", "low"),
    "app/bot/outbound_media.py": ("adapter", "send photo/video path per platform", "high"),
    "app/bot/persona_header.py": ("adapter", "header/menu chrome per platform", "med"),
    "app/bot/selection_notice.py": ("adapter", "notice delivery per platform", "low"),
    "app/bot/text_delivery.py": ("adapter", "MAX leftover UTF-16/4096 comment; VK 4096 edit ceiling", "high"),
    "app/bot/transcript_delivery.py": ("adapter", "delivery limits per platform", "med"),
    "app/bot/ui_chrome.py": ("adapter", "chrome cleanup and keyboards per platform", "high"),
    "app/bot/upload_flow.py": ("adapter", "download_attachment lives here on VK; MAX URL download", "high"),
    "app/bot/vision_turn.py": ("adapter", "vision turn wiring per platform", "med"),
    "app/bot/history_prep.py": ("max", "split from TG runtime; identical MAX/VK", "low"),
    "app/llm/audio_api.py": ("max", "split from TG media_api", "low"),
    "app/llm/chat_billing.py": ("max", "split from TG chat_runtime", "low"),
    "app/llm/chat_delta.py": ("max", "split from TG chat_runtime", "low"),
    "app/llm/chat_payload.py": ("max", "split from TG chat_runtime", "low"),
    "app/llm/image_scope.py": ("max", "split from TG image_ops", "low"),
    "app/llm/image_sizing.py": ("max", "split from TG image_ops", "low"),
    "app/llm/image_tool.py": ("max", "split from TG image_ops; still imports app.bot.image_retry", "med"),
    "app/llm/media_call.py": ("max", "split from TG media_api", "low"),
    "app/llm/media_cdn.py": ("max", "split from TG media_api", "low"),
    "app/llm/media_types.py": ("max", "split from TG media_api", "low"),
    "app/llm/video_api.py": ("max", "split from TG media_api", "low"),
    "app/python_version.py": ("max", "MAX/VK fail-fast on unsupported Python", "low"),
    "app/bot/demo_policy.py": ("tg", "TG-only demo policy", "med"),
    "app/bot/handlers/demo_pass.py": ("tg", "TG-only demo handlers", "med"),
    "app/bot/screens/demo_fixtures.py": ("tg", "TG-only demo fixtures", "med"),
    "app/bot/screens/demo_pass.py": ("tg", "TG-only demo screens", "med"),
    "app/bot/telegram_format.py": ("tg", "TG transport formatting", "low"),
    "app/bot/telegram_text.py": ("tg", "TG UTF-16 4096 splitter", "low"),
    "app/infra/demo_pass.py": ("tg", "TG-only demo passes", "med"),
    "app/infra/demo_sandbox.py": ("tg", "TG-only demo sandbox", "med"),
    "app/bot/held_av.py": ("max", "MAX holds audio/video until next text turn", "med"),
    "app/bot/max_text.py": ("max", "MAX 4000 code-point splitter", "low"),
    "app/bot/vk_text.py": ("vk", "VK 4000/4096/9000 text limits", "low"),
}


def canon_for(path: str, category: str) -> tuple[str, str, str]:
    if path in R:
        return R[path]
    if path.startswith("app/max/"):
        return ("max", "MAX transport package", "low")
    if path.startswith("app/vk/"):
        return ("vk", "VK transport package", "low")
    if category == "identical_all":
        return ("max", "identical", "low")
    return ("merge-needed", f"no manual rationale; category={category}", "med")


def main() -> None:
    rows_in = list(csv.DictReader(CMP.open(encoding="utf-8")))
    out = []
    missing = []
    for r in rows_in:
        if r["category"] == "identical_all":
            continue
        path = r["path"]
        canonical, rationale, risk = canon_for(path, r["category"])
        if path not in R and not path.startswith(("app/max/", "app/vk/")):
            missing.append(path)
        if rationale.startswith("platform") or "transport" in rationale or canonical == "adapter":
            if canonical != "adapter" and (
                path.startswith("app/bot/") or path.startswith("app/max/") or path.startswith("app/vk/")
            ):
                pass
        out.append(
            {
                "path": path,
                "in_tg": r["in_tg"],
                "in_max": r["in_max"],
                "in_vk": r["in_vk"],
                "sha_equal_tg_max": r["sha_equal_tg_max"],
                "sha_equal_max_vk": r["sha_equal_max_vk"],
                "canonical": canonical,
                "rationale": rationale,
                "risk": risk,
                "loc_delta": r["loc_delta"],
            }
        )
    with OUT.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(
            f,
            fieldnames=[
                "path",
                "in_tg",
                "in_max",
                "in_vk",
                "sha_equal_tg_max",
                "sha_equal_max_vk",
                "canonical",
                "rationale",
                "risk",
                "loc_delta",
            ],
        )
        w.writeheader()
        w.writerows(out)
    print(f"wrote {OUT} rows={len(out)} missing_rationale={missing}")


if __name__ == "__main__":
    main()
