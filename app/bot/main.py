"""Bot entrypoint: startup, polling, ChromeBot."""

from __future__ import annotations

import asyncio
import functools
import sys

from app.bot import runtime as R
from app.bot.constants import (
    _CHROME_BUCKET,
    _KEEP_OUTGOING,
    _SKIP_PERSONA_HEADER,
    AioHttpIntegration,
    Any,
    AssistAIClient,
    AssistAIConfig,
    AssistantStorage,
    Bot,
    BotCommand,
    Dispatcher,
    LoggingIntegration,
    MemoryStorage,
    Message,
    Redis,
    RedisConfig,
    TopicConfig,
    TopicHistoryStorage,
    UploadSession,
    UploadSessionStore,
    ValidationError,
    cost_tracker,
    create_assistant_storage,
    create_topic_storage,
    get_storage,
    is_upload_feature_ready,
    job_queue,
    logger,
    logging,
    rate_limiter,
    sentry_sdk,
    setup_upload_routes,
    start_health_server,
    start_metrics_server,
)
from app.bot.handlers import _register_handlers
from app.bot.middleware import AllowlistMiddleware
from app.infra.access import (
    is_production,
    parse_allowed_user_ids,
    require_redis_password,
)
from app.infra.logging_setup import configure_logging
from app.infra.security import redact_url_credentials
from app.infra.settings import get_settings, load_project_dotenv, require_valid_settings
from app.max.client import MaxClient
from app.max.errors import MaxNetworkError
from app.max.fsm import RedisStorage
from app.max.types import _UNSET as _REPLY_MARKUP_UNSET
from app.storage.pending_media import PendingMediaStorage, create_pending_media_storage

_SENSITIVE_KEYS = frozenset(
    {
        "password",
        "token",
        "api_key",
        "authorization",
        "secret",
        "redis_url",
        "redis_password",
    }
)


def _redact_sentry_value(value: Any) -> Any:
    if isinstance(value, dict):
        out: dict[Any, Any] = {}
        for key, item in value.items():
            if isinstance(key, str) and key.lower() in _SENSITIVE_KEYS:
                out[key] = "[REDACTED]"
            else:
                out[key] = _redact_sentry_value(item)
        return out
    if isinstance(value, list):
        return [_redact_sentry_value(item) for item in value]
    if isinstance(value, str):
        return redact_url_credentials(value)
    return value


def filter_sensitive_data(event: Any, hint: dict[str, Any]) -> Any:
    """Strip secrets, URL passwords, and Telegram identity from Sentry payloads."""
    _ = hint
    if not isinstance(event, dict):
        return event
    event.pop("user", None)
    contexts = event.get("contexts")
    if isinstance(contexts, dict):
        contexts.pop("chat", None)
    return _redact_sentry_value(event)


def init_sentry() -> None:
    """Initialize Sentry when ``SENTRY_DSN`` is present."""
    settings = get_settings()
    dsn = settings.sentry_dsn
    if not dsn:
        if is_production():
            logger.error(
                "sentry_disabled",
                reason="SENTRY_DSN not set",
                hint="Set SENTRY_DSN in .env for production error tracking",
            )
        else:
            logger.warning("sentry_disabled", reason="SENTRY_DSN not set")
        return
    sentry_sdk.init(
        dsn=dsn,
        environment=settings.environment,
        release=settings.app_version,
        integrations=[
            AioHttpIntegration(),
            LoggingIntegration(level=logging.INFO, event_level=logging.ERROR),
        ],
        traces_sample_rate=0.1,
        send_default_pii=False,
        before_send=filter_sensitive_data,  # type: ignore[arg-type]
    )
    logger.info(
        "sentry_initialized",
        environment=settings.environment,
    )


def warn_polza_user_hash_secret() -> None:
    """In production, plain SHA256 user hashes are dictionary-guessable."""
    if not is_production():
        return
    if get_settings().polza_user_hash_secret:
        return
    logger.error(
        "polza_user_hash_secret_missing",
        hint="Set POLZA_USER_HASH_SECRET in .env for HMAC aliases to Polza",
    )


# Тот же горизонт, что у тем и персон. Без TTL volatile-ttl не снимает ключи FSM.
_FSM_TTL_SECONDS = 30 * 24 * 60 * 60


async def create_fsm_storage(redis_url: str) -> MemoryStorage | RedisStorage:
    """Redis FSM; память процесса только вне production."""
    if not redis_url:
        if is_production():
            logger.error("fsm_redis_required_in_production")
            raise SystemExit(1)
        logger.warning("fsm_memory_storage", reason="REDIS_URL not set")
        return MemoryStorage()
    try:
        probe = Redis.from_url(
            redis_url,
            socket_connect_timeout=2.0,
            socket_timeout=2.0,
        )
        try:
            await probe.ping()
        finally:
            await probe.aclose()
        storage = RedisStorage.from_url(
            redis_url,
            state_ttl=_FSM_TTL_SECONDS,
            data_ttl=_FSM_TTL_SECONDS,
        )
        safe_url = redact_url_credentials(redis_url)
        logger.info("fsm_redis_storage", url=safe_url, ttl_seconds=_FSM_TTL_SECONDS)
        return storage
    except SystemExit:
        raise
    except Exception as exc:
        if is_production():
            logger.error("fsm_redis_failed_fatal", error=str(exc))
            raise SystemExit(1) from exc
        logger.error("fsm_redis_failed", error=str(exc), fallback="memory")
        return MemoryStorage()


async def _open_shared_redis(redis_url: str) -> Redis | None:
    """Shared Redis for rate limits, cost tracker, and upload sessions.

    Required in production (same fail-closed policy as FSM/topics). Outside
    production an empty or unreachable URL falls back to in-process memory.
    """
    if not redis_url:
        if is_production():
            logger.error("shared_redis_required_in_production")
            raise SystemExit(1)
        return None
    try:
        client = Redis.from_url(
            redis_url,
            decode_responses=True,
            socket_connect_timeout=2.0,
            socket_timeout=2.0,
        )
        await client.ping()
        return client
    except Exception as exc:
        if is_production():
            logger.error("shared_redis_failed_fatal", error=str(exc))
            raise SystemExit(1) from exc
        logger.warning("shared_redis_unavailable", error=str(exc))
        return None


async def on_startup(dispatcher: Dispatcher, bot: Bot) -> None:
    """Создаёт клиент LLM, темы и профили персон. Все живут в workflow_data."""
    topic_storage: TopicHistoryStorage | None = None
    assistant_storage: AssistantStorage | None = None
    pending_media: PendingMediaStorage | None = None
    memory_store = None
    settings = get_settings()
    redis_url = settings.redis_url
    shared_redis = await _open_shared_redis(redis_url)
    rate_limiter.attach_redis(shared_redis)
    cost_tracker.attach_redis(shared_redis)
    cost_tracker.require_llm_budgets_configured()
    from app.bot.album import get_album_hub

    get_album_hub().attach_redis(shared_redis)
    if settings.photo_router_fast_path:
        logger.warning(
            "photo_router_fast_path_enabled",
            hint="Skips LLM router; forces edit at confidence 1.0 — keep 0 in production",
        )
    await job_queue.init_job_queue(settings.queue_redis_url)
    dispatcher.workflow_data["shared_redis"] = shared_redis
    try:
        from app.memory.storage import open_fact_store

        memory_store = await open_fact_store()
        topic_storage = await create_topic_storage(TopicConfig.from_env())
        assistant_storage = await create_assistant_storage(RedisConfig.from_env())
        assistant = AssistAIClient(AssistAIConfig.from_env())
        pending_media = await create_pending_media_storage(redis_url)
    except (ValidationError, ValueError, SystemExit) as exc:
        # SystemExit уже залогирован без URL. traceback asyncpg содержит пароль.
        if not isinstance(exc, SystemExit):
            logger.exception("bot_config_invalid", error=str(exc))
        if memory_store is not None:
            await memory_store.close()
        if pending_media is not None:
            await pending_media.close()
        if assistant_storage is not None:
            await assistant_storage.close()
        if topic_storage is not None:
            await topic_storage.close()
        try:
            await job_queue.close_job_queue()
        except Exception as exc:
            logger.warning("job_queue_close_failed", error=str(exc))
        if shared_redis is not None:
            await shared_redis.aclose()
        raise
    dispatcher.workflow_data["memory_store"] = memory_store
    from app.memory.extract_jobs import bind_fact_store
    from app.memory.file_storage import bind_file_store, file_store_for

    bind_fact_store(memory_store)
    memory_files = file_store_for(memory_store) if memory_store is not None else None
    bind_file_store(memory_files)
    dispatcher.workflow_data["memory_files"] = memory_files
    dispatcher.workflow_data["topic_storage"] = topic_storage
    dispatcher.workflow_data["assistant_storage"] = assistant_storage
    dispatcher.workflow_data["assistant"] = assistant
    if getattr(settings, "memory_enabled", False) and memory_files is not None:
        from app.memory.search_tool import SearchMemoryTool

        assistant.register_tool(SearchMemoryTool(assistant))
    dispatcher.workflow_data["pending_media"] = pending_media
    try:
        await _start_background(
            dispatcher,
            bot,
            assistant,
            topic_storage,
            assistant_storage,
        )
    except Exception:
        logger.exception("startup_failed")
        try:
            await on_shutdown(dispatcher)
        except Exception:
            logger.exception("startup_cleanup_failed")
        raise


async def _start_background(
    dispatcher: Dispatcher,
    bot: Bot,
    assistant: AssistAIClient,
    topic_storage: TopicHistoryStorage,
    assistant_storage: AssistantStorage,
) -> None:
    """Фоновые задачи и health-сервер. При ошибке вызывающий закрывает клиентов."""
    settings = get_settings()
    shared_redis = dispatcher.workflow_data.get("shared_redis")
    from app.bot.image_retry import bind_image_delivery, image_delivery_loop
    from app.storage.image_delivery import open_image_delivery_store

    image_store = open_image_delivery_store(shared_redis)
    bind_image_delivery(image_store)
    from app.bot.persona_header import bind_persona_header

    bind_persona_header(assistant_storage, topic_storage)

    async def _resume_image(provider: str, job_id: str) -> bytes:
        return await assistant.recover_paid_file(provider, job_id, kind="image")

    image_task = asyncio.create_task(
        image_delivery_loop(
            bot, image_store, R._download_image_url, resume=_resume_image
        )
    )
    dispatcher.workflow_data["image_delivery_task"] = image_task
    from app.bot.video_retry import (
        bind_video_delivery,
        download_video_for_retry,
        video_delivery_loop,
    )
    from app.storage.video_delivery import open_video_delivery_store

    video_store = open_video_delivery_store(shared_redis)
    bind_video_delivery(video_store)

    async def _resume_video(provider: str, job_id: str) -> bytes:
        return await assistant.recover_paid_file(provider, job_id, kind="video")

    video_task = asyncio.create_task(
        video_delivery_loop(
            bot, video_store, download_video_for_retry, resume=_resume_video
        )
    )
    dispatcher.workflow_data["video_delivery_task"] = video_task

    metrics_port = settings.metrics_port
    health_port = settings.health_port
    start_metrics_server(port=metrics_port)

    upload_store = UploadSessionStore(shared_redis)
    s3_storage = get_storage()
    if s3_storage is not None:
        try:
            await s3_storage.ensure_transcript_lifecycle()
        except Exception:
            logger.exception("transcript_lifecycle_failed")
        if settings.upload_public_base_url:
            try:
                await s3_storage.ensure_upload_cors(settings.upload_public_base_url)
            except Exception:
                logger.exception("upload_cors_failed")
    from app.bot.file_retry import bind_file_delivery, file_delivery_loop
    from app.storage.file_delivery import open_file_delivery_store

    file_store = open_file_delivery_store(shared_redis)
    bind_file_delivery(file_store, s3_storage)
    file_task = asyncio.create_task(file_delivery_loop(bot, file_store, s3_storage))
    dispatcher.workflow_data["file_delivery_task"] = file_task
    if getattr(settings, "memory_enabled", False):
        from app.memory.file_storage import current_file_store
        from app.memory.notices import ingest_notice_loop

        if current_file_store() is not None:
            notice_task = asyncio.create_task(ingest_notice_loop(bot))
            dispatcher.workflow_data["memory_notice_task"] = notice_task
    assistant.upload_session_store = upload_store  # type: ignore[attr-defined]
    dispatcher.workflow_data["bot"] = bot
    dispatcher.workflow_data["upload_store"] = upload_store
    dispatcher.workflow_data["s3_storage"] = s3_storage

    def _setup_http(app: Any) -> None:
        if s3_storage is None or not settings.upload_public_base_url:
            logger.info(
                "large_upload_disabled",
                reason="YC_* or UPLOAD_PUBLIC_BASE_URL not configured",
            )
        else:

            async def _on_complete(session: UploadSession) -> None:
                await R._process_s3_upload_session(
                    bot=bot,
                    assistant=assistant,
                    topic_storage=topic_storage,
                    assistant_storage=assistant_storage,
                    store=upload_store,
                    storage=s3_storage,
                    session=session,
                )

            setup_upload_routes(
                app,
                store=upload_store,
                storage=s3_storage,
                on_complete=_on_complete,
            )
            from app.infra.health_server import UPLOAD_ENABLED_KEY

            app[UPLOAD_ENABLED_KEY] = True
            logger.info(
                "large_upload_enabled",
                public_base=settings.upload_public_base_url,
            )

        if settings.max_update_mode == "webhook":
            from app.max.webhook import setup_webhook_route

            async def _on_update(update: dict[str, Any]) -> None:
                await dispatcher.feed(bot, update)

            setup_webhook_route(
                app,
                secret=settings.max_webhook_secret,
                on_update=_on_update,
            )

    health_runner = await start_health_server(
        port=health_port,
        redis_client=shared_redis,
        proxy_probe=lambda: assistant.probe_provider("proxyapi"),
        provider_probes={
            provider_id: functools.partial(assistant.probe_provider, provider_id)
            for provider_id in assistant.provider_ids()
            if provider_id != "proxyapi"
        },
        setup_app=_setup_http,
    )
    dispatcher.workflow_data["health_runner"] = health_runner
    logger.info(
        "assistant_ready",
        tools=len(assistant.get_tools_schema()),
        metrics_port=metrics_port,
        health_port=health_port,
        large_upload=is_upload_feature_ready(),
    )
    try:
        from app.bot.handlers.memory import memory_commands

        await bot.set_my_commands(
            [
                BotCommand(command="start", description="Начать"),
                BotCommand(command="help", description="Что умеет бот"),
                BotCommand(command="menu", description="Главное меню"),
                BotCommand(command="cancel", description="Отменить ввод"),
                *memory_commands(),
            ]
        )
    except Exception:
        logger.exception("bot_commands_failed")


async def on_shutdown(dispatcher: Dispatcher) -> None:
    """Закрывает клиент LLM, темы и профили, если startup успел их создать."""
    image_task = dispatcher.workflow_data.get("image_delivery_task")
    if isinstance(image_task, asyncio.Task):
        image_task.cancel()
        try:
            await image_task
        except asyncio.CancelledError:
            pass
    from app.bot.image_retry import bind_image_delivery

    bind_image_delivery(None)
    video_task = dispatcher.workflow_data.get("video_delivery_task")
    if isinstance(video_task, asyncio.Task):
        video_task.cancel()
        try:
            await video_task
        except asyncio.CancelledError:
            pass
    from app.bot.video_retry import bind_video_delivery

    bind_video_delivery(None)
    file_task = dispatcher.workflow_data.get("file_delivery_task")
    if isinstance(file_task, asyncio.Task):
        file_task.cancel()
        try:
            await file_task
        except asyncio.CancelledError:
            pass
    from app.bot.file_retry import bind_file_delivery

    bind_file_delivery(None)
    from app.bot.persona_header import bind_persona_header

    bind_persona_header(None)
    health_runner = dispatcher.workflow_data.get("health_runner")
    if health_runner is not None:
        app = getattr(health_runner, "app", None)
        if app is not None:
            from app.max.webhook import drain_webhook_tasks
            from app.media.upload_server import drain_upload_tasks

            await drain_webhook_tasks(app)
            await drain_upload_tasks(app)
        await health_runner.cleanup()
    await job_queue.close_job_queue()
    assistant = dispatcher.workflow_data.get("assistant")
    if isinstance(assistant, AssistAIClient):
        await assistant.close()
        logger.info("assistant_closed")
    storage = dispatcher.workflow_data.get("topic_storage")
    if isinstance(storage, TopicHistoryStorage):
        await storage.close()
    profiles = dispatcher.workflow_data.get("assistant_storage")
    if isinstance(profiles, AssistantStorage):
        await profiles.close()
    pending = dispatcher.workflow_data.get("pending_media")
    if isinstance(pending, PendingMediaStorage):
        await pending.close()
    from app.memory.extract_jobs import bind_fact_store, drain_memory_extract
    from app.memory.file_facts import drain_file_facts
    from app.memory.file_storage import bind_file_store
    from app.memory.retrieve import drain_memory_touches
    from app.memory.storage import MemoryFactStorage

    notice_task = dispatcher.workflow_data.get("memory_notice_task")
    if isinstance(notice_task, asyncio.Task):
        notice_task.cancel()
        try:
            await notice_task
        except asyncio.CancelledError:
            pass
    await drain_memory_touches()
    await drain_memory_extract()
    await drain_file_facts()
    bind_fact_store(None)
    bind_file_store(None)
    memory_store = dispatcher.workflow_data.get("memory_store")
    if isinstance(memory_store, MemoryFactStorage):
        await memory_store.close()
    shared_redis = dispatcher.workflow_data.get("shared_redis")
    if isinstance(shared_redis, Redis):
        await shared_redis.aclose()
    fsm_storage = dispatcher.storage
    close = getattr(fsm_storage, "close", None)
    if callable(close):
        result = close()
        if asyncio.iscoroutine(result):
            await result


def _message_has_buttons(reply_markup: object) -> bool:
    """Клавиатура у сообщения. ``None`` и «не менять кнопки» — это не экран с кнопками."""
    return reply_markup is not None and reply_markup is not _REPLY_MARKUP_UNSET


class _ChromeBot(Bot):
    """Запоминает исходящий текст, чтобы убрать служебные реплики из чата.

    Ответ персоны, меню и строка «Персона / Тема» уходят с выключенным
    учётом и остаются. Имя активной персоны и темы — первая строка текста и
    подписи к медиа. Строка выбора эту подпись не получает.
    Сообщение с кнопками (меню, персоны, темы, настройки) остаётся без этой строки.
    """

    async def send_message(
        self,
        chat_id: int,
        text: str,
        reply_markup: object | None = None,
        **kwargs: object,
    ) -> Message:
        labeled = text
        if not _message_has_buttons(reply_markup) and not _SKIP_PERSONA_HEADER.get():
            from app.bot.persona_header import attach_persona_header

            labeled = await attach_persona_header(chat_id, text) or text
        result = await super().send_message(
            chat_id, labeled, reply_markup=reply_markup, **kwargs
        )
        if not _KEEP_OUTGOING.get() and result.message_id:
            bucket = _CHROME_BUCKET.get()
            if bucket is not None and result.message_id not in bucket:
                bucket.append(result.message_id)
        return result

    async def edit_message_text(
        self,
        text: str,
        *,
        chat_id: int,
        message_id: str | int,
        reply_markup: object = _REPLY_MARKUP_UNSET,
    ) -> Message:
        labeled = text
        if not _message_has_buttons(reply_markup):
            from app.bot.persona_header import attach_persona_header

            labeled = await attach_persona_header(chat_id, text) or text
        return await super().edit_message_text(
            labeled,
            chat_id=chat_id,
            message_id=message_id,
            reply_markup=reply_markup,
        )

    async def _send_bytes(
        self,
        chat_id: int,
        *,
        kind: str,
        payload: object,
        filename: str,
        caption: str | None,
        reply_markup: object | None,
    ) -> Message:
        labeled = caption
        if not _message_has_buttons(reply_markup):
            from app.bot.persona_header import attach_persona_header

            labeled = await attach_persona_header(chat_id, caption)
        return await super()._send_bytes(
            chat_id,
            kind=kind,
            payload=payload,
            filename=filename,
            caption=labeled,
            reply_markup=reply_markup,
        )


async def _poll(bot: Bot, dispatcher: Dispatcher) -> None:
    """Long polling. Marker двигаем только после успешной обработки пачки.

    Иначе сбой хендлера навсегда теряет апдейт. Три подряд неудачи на той же
    пачке считаем poison и всё же сдвигаем marker, чтобы цикл не клинил.
    """
    marker: int | None = None
    pause = 1.0
    poison_hits = 0
    poison_marker: int | None = None
    while True:
        try:
            updates, next_marker = await bot.client.get_updates(marker)
        except asyncio.CancelledError:
            raise
        except MaxNetworkError as exc:
            logger.warning("max_poll_retry", error=str(exc), pause=pause)
            await asyncio.sleep(pause)
            pause = min(pause * 2, 30.0)
            continue
        except Exception:
            logger.exception("max_poll_failed")
            await asyncio.sleep(pause)
            pause = min(pause * 2, 30.0)
            continue
        pause = 1.0
        failed = False
        for update in updates:
            try:
                await dispatcher.feed(bot, update)
            except Exception:
                logger.exception("max_update_failed")
                failed = True
                break
        if not failed:
            marker = next_marker
            poison_hits = 0
            poison_marker = None
            continue
        if next_marker != poison_marker:
            poison_marker = next_marker
            poison_hits = 1
        else:
            poison_hits += 1
        if poison_hits >= 3:
            logger.error(
                "max_update_poison_skipped",
                marker=marker,
                next_marker=next_marker,
                updates=len(updates),
            )
            marker = next_marker
            poison_hits = 0
            poison_marker = None
            continue
        await asyncio.sleep(pause)
        pause = min(pause * 2, 30.0)


def _require_webhook_settings() -> tuple[str, str]:
    """URL + secret для webhook. В production без них процесс не стартует."""
    from app.max.webhook import secret_is_valid, validate_webhook_url

    settings = get_settings()
    secret = settings.max_webhook_secret
    if not secret or not secret_is_valid(secret):
        logger.error(
            "max_webhook_secret_invalid",
            hint="MAX_WEBHOOK_SECRET: 5–256 символов [A-Za-z0-9_-]",
        )
        raise SystemExit(1)
    try:
        url = validate_webhook_url(settings.max_webhook_url)
    except ValueError as exc:
        logger.error(
            "max_webhook_url_invalid",
            error=str(exc),
            hint="Задайте MAX_WEBHOOK_URL=https://host/max/webhook "
            "или UPLOAD_PUBLIC_BASE_URL",
        )
        raise SystemExit(1) from exc
    return url, secret


async def _serve_webhook(
    bot: Bot, dispatcher: Dispatcher, *, url: str, secret: str
) -> None:
    """Подписывается на webhook и ждёт, пока health-сервер принимает POST."""
    await bot.client.subscribe(url, secret=secret)
    logger.info("max_webhook_subscribed", url=url)
    try:
        await asyncio.Event().wait()
    finally:
        logger.info("max_webhook_stopping", url=url)


async def main() -> None:
    """Точка входа: ``MAX_UPDATE_MODE=polling`` или ``webhook``."""
    load_project_dotenv()
    configure_logging()
    from app.infra.settings import bind_core

    bind_core()
    require_valid_settings()
    require_redis_password()
    init_sentry()
    warn_polza_user_hash_secret()
    settings = get_settings()
    token = settings.max_bot_token
    if not token:
        logger.error("max_token_missing")
        raise SystemExit(1)

    mode = settings.max_update_mode
    webhook_url = ""
    webhook_secret = ""
    if mode == "webhook":
        webhook_url, webhook_secret = _require_webhook_settings()
    elif is_production():
        logger.warning(
            "max_update_mode_polling_in_production",
            hint="MAX рекомендует webhook; long polling ограничен по скорости и хранению",
        )

    client = MaxClient(token)
    bot = _ChromeBot(client)
    storage = await create_fsm_storage(settings.redis_url)
    dispatcher = Dispatcher(storage=storage)
    allowed_ids = parse_allowed_user_ids()
    if allowed_ids:
        logger.info("allowlist_enabled", users=len(allowed_ids))
    else:
        if is_production():
            logger.error(
                "allowlist_required_in_production",
                hint="Set MAX_ALLOWED_USER_IDS to limit API spend",
            )
            raise SystemExit(1)
        logger.info("allowlist_disabled", mode="allow_all")
    allowlist = AllowlistMiddleware(allowed_ids)
    dispatcher.message.middleware(allowlist)
    dispatcher.callback_query.middleware(allowlist)
    dispatcher.startup.register(on_startup)
    dispatcher.shutdown.register(on_shutdown)
    _register_handlers(dispatcher)
    try:
        await on_startup(dispatcher, bot)
        if mode == "webhook":
            await _serve_webhook(
                bot, dispatcher, url=webhook_url, secret=webhook_secret
            )
        else:
            try:
                await bot.client.clear_subscriptions()
            except Exception:
                logger.warning("max_subscriptions_clear_failed")
            await _poll(bot, dispatcher)
    finally:
        await on_shutdown(dispatcher)
        await client.aclose()


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8")
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Остановка по Ctrl+C")
