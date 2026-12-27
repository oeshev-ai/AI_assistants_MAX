# План переноса в assistant-core

Перенос в этой задаче не начинался. Ниже порядок для следующего проекта.

Канон продуктовых файлов: **MAX/VK**, с ручным merge там, где TG сохранил поведение, которого нет в MAX/VK, или где VK ушёл вперёд MAX.

Не делать в проекте переноса: дробление god-модулей сверх уже существующего MAX/VK split, Alembic, смена библиотек, объединение трёх ботов в один процесс.

## Волна A — 44 идентичных файла без platform/bot-импортов

Риск низкий. Брать любой из трёх blob, они совпадают. Исходный список из 46 файлов сверен с протечками в `audit/wave_a_leaks.md`.

Файлы:

- `app/__init__.py`
- `app/bot/album.py`, `photo_router.py`, `photo_routing.py`
- `app/infra/__init__.py`, `db_url.py`, `envparse.py`, `image_gate.py`, `logging_setup.py`, `redis_url.py`
- `app/llm/__init__.py`, `builtin_tools.py`, `config.py`, `errors.py`, `exchangerate.py`, `models_config.py`, `providers.py`, `retry.py`, `speechkit_tts.py`, `video_settings.py`
- `app/media/__init__.py`, `file_magic.py`
- `app/memory/__init__.py`, `chunking.py`, `cleanup.py`, `file_errors.py`, `file_storage.py`, `migrate.py`, `notices.py`, `parse.py`, `rerank.py`, `search.py`, `storage.py`, `turn_budget.py`, `vision.py`
- `app/memory/migrations/*.sql` (не `.py`, но идентичны и должны ехать вместе с `migrate.py`)
- `app/storage/__init__.py`, `file_delivery.py`, `image_delivery.py`, `message_trim.py`, `pending_media.py`, `redis_await.py`, `s3_endpoint.py`, `topic_history.py`, `video_delivery.py`

Не входят в волну A, хотя байтово общие:

- `app/bot/photo_pacer.py` — строка 47 импортирует `app.bot.runtime._flood_send`
- `app/bot/handlers/__init__.py` — строка 5 импортирует `app.bot.handlers.register`

Зависимости внутри волны: `memory/storage` ← `file_storage` ← `cleanup`; `llm/errors` ← почти всё llm; `storage/topic_history` ← `message_trim`; `infra/envparse` ↔ `settings` появится только в волне B. `photo_router.py` и `memory/vision.py` импортируют `app.llm.vision.build_image_content`: в MAX/VK это безопасно, в TG `vision.py` ещё тянет aiogram.

Оценка: **10–14 часов** (копирование 44 файлов, пакет, импорт-пути, прогон 88 идентичных тестов). Если оставить все 46 и править импорты в A: **13–18 часов**.

Тесты: идентичные `tests/test_memory_*`, `test_topic_history` пока нельзя — он различается; `test_cost_tracker` идентичен, но сам `cost_tracker.py` ещё не в волне A. `test_image_delivery_pacing` остаётся в адаптере вместе с `photo_pacer`.

Риск: `album.py` / `photo_router.py` лежат в `app/bot`, но байтово общие — не тащить вместе с ними platform handlers.

## Волна B — 34 файла MAX/VK-канона + demo и TG-only память

Канон по умолчанию: MAX, он совпадает с VK на этих 34 путях. Исключения — merge.

34 файла MAX=VK ≠ TG (`app/*.py`):

`app/bot/__init__.py`, `__main__.py`, `handlers/photo.py`, `screens/topics.py`,
`app/infra/circuit_breaker.py`, `cost_tracker.py`, `health_server.py`, `job_queue.py`, `rate_limiter.py`, `worker.py`,
`app/llm/assist_ai.py`, `chat_runtime.py`, `context.py`, `image_ops.py`, `media_api.py`, `openweather.py`, `polza_media.py`, `search_tool.py`, `tooling.py`, `transport.py`,
`app/media/upload_server.py`,
`app/memory/extract_jobs.py`, `extractor.py`, `file_facts.py`, `ingest.py`, `retrieve.py`, `save_flow.py`, `search_tool.py`,
`app/storage/assistant_presets.py`, `assistant_storage.py`, `persona_icons.py`, `redis_config.py`, `s3_storage.py`, `upload_sessions.py`.

Плюс MAX/VK decomposition, которой нет в TG (брать MAX=VK):

`history_prep.py`, `audio_api.py`, `chat_billing.py`, `chat_delta.py`, `chat_payload.py`, `image_scope.py`, `image_sizing.py`, `image_tool.py`, `media_call.py`, `media_cdn.py`, `media_types.py`, `video_api.py`, `python_version.py`.

Плюс merge-needed, не слепой канон MAX:

- `app/memory/retrieve.py`, `extractor.py`, `search_tool.py`, `assistant_storage.py` — вернуть TG-поведение «Запомни:» / pinned facts, если продукт это ещё обещает;
- `app/infra/cost_tracker.py`, `rate_limiter.py`, `tooling.py`, `settings.py` — demo hooks, если demo переносится;
- `app/memory/embeddings.py` — решить, брать ли VK backoff;
- `app/infra/security.py` — взять VK маскировку токенов как более полную;
- `app/media/media_tools.py`, `media_utils.py`, `llm/vision.py` — три стороны разошлись.

Demo из TG, если переносим: `demo_policy.py`, `handlers/demo_pass.py`, `screens/demo_*.py`, `infra/demo_pass.py`, `demo_sandbox.py` + куски в settings/metrics/cost/rate_limiter/tooling/memory.

Зависимости: волна B опирается на A (`assist_ai` → `chat_runtime` → split-модули; `media_api` → split; `image_ops` → split; `worker` → `job_queue` + memory tasks).

Оценка: **28–40 часов**. Из них merge памяти/demo — половина.

Тесты: различающиеся `test_memory_retrieve`, `test_assist_ai`, `test_polza_*`, `test_s3_storage`, `test_upload_server`; TG `test_demo_*`.

Риск: слепой канон MAX потеряет TG memory UX. Это главный продуктовый риск аудита.

## Волна C — app/bot и адаптеры

Сюда всё, что в трёх репо разное и знает Message/Bot/клавиатуру:

- handlers, screens, `constants.py`, `models.py`, `states.py`, `middleware.py`, `main.py`, `runtime.py` hub
- из бывшей волны A: `photo_pacer.py` (`runtime._flood_send`) и `handlers/__init__.py` (`register`)
- MAX/VK splits: `chat_turn`, `text_delivery`, `ui_chrome`, `upload_flow`, `vision_turn`, `outbound_media`, `persona_header`, `nav_screens`, `selection_notice`, `transcript_delivery`
- MAX-only: `app/max/*`, `max_text.py`, `held_av.py`
- VK-only: `app/vk/*`, `vk_text.py`
- TG-only transport: `telegram_text.py`, `telegram_format.py`
- `settings.py` platform properties, `access.py`, `bot.py`

Зависимости: адаптер вызывает core из волн A/B. Нельзя начинать C, пока `save_offer` / `vision` / `media_tools` не перестанут импортировать platform types.

Оценка: **48–72 часа** на три адаптера, если контракт Bot/Message зафиксирован заранее. Без контракта — больше.

Тесты: platform tests + golden диалоги. Существующие 1166/1166/1209 тестов остаются страховкой приложений.

## Как проверять эквивалентность до/после

1. Контракт-тесты ядра из 88 идентичных тестовых файлов, без импорта `app.bot` / `aiogram` / `app.max` / `app.vk`.
2. Golden: один и тот же входной ход (текст, tool call, image prompt) → одинаковые payload Polza/ProxyAPI и одинаковый cost reservation. Фикстуры уже есть в `tests/fixtures/polza`.
3. Контракт транспорта: fake Bot с методами `answer` / `edit` / `download` / keyboard; сценарий не должен видеть platform types.
4. Регрессия приложений: полный `pytest tests/ -q` в каждом репо до и после выноса; baseline сейчас зелёный.
5. Миграции: checksum файлов `0001`…`0005` не менять в волнах A/B.
6. Запрещённый импорт: CI-проверка, что `assistant_core` не импортирует transport.

## Что не делать в этом проекте

- дробление `topic_history`, `file_storage`, `polza_media`, `settings`, `cost_tracker`;
- Alembic;
- смена aiogram / redis / arq / httpx;
- общий процесс на три платформы без решения по `platform`;
- переписывание MAX/VK транспорта «чтобы было красиво».
