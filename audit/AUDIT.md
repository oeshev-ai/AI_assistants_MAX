# Аудит трёх репозиториев перед assistant-core

READ-ONLY. Код приложений не менялся. Клоны: `C:\Users\Олег\audit-workspace\{tg,max,vk}`, ветка `main`. Перенос не начинался.

## 1. HEAD и baseline

| repo | HEAD | дата | baseline |
| --- | --- | --- | --- |
| TG `AI_assistants` | `d44ffeefb6dbf1924267b65ca6186a01a5cbc9cb` | 2026-12-22 01:29:33 +0700 | зелёный |
| MAX `AI_assistants_MAX` | `e622ec5e59574b58b64193bc45953d9a522cfdb9` | 2026-12-21 16:06:26 +0100 | зелёный |
| VK `AI_assistants_VK` | `cf450711fa8646e2f1a5511e6c997b3f931a1ac6` | 2026-12-21 18:43:48 +0100 | зелёный |

Прогон: Python 3.11.9, ruff 0.17.6, mypy 2.4.1, pytest 9.2.0. `ruff check`, `ruff format --check`, `mypy app bot.py worker.py --ignore-missing-imports` — без ошибок. pytest: TG 1166 passed (1 aiohttp warning), MAX 1166 passed, VK 1209 passed. Полный вывод: `audit/baseline.md`. Блокеров baseline нет.

Точки входа одинаковые по схеме: `bot.py` → `app.bot.main`; `python -m app.bot`; `worker.py` → `arq worker.WorkerSettings` (`app.infra.worker`). Задачи arq: `generate_image_task`, `edit_image_task`, `synthesize_speech_task`, `transcribe_audio_task`, `ingest_file_task`, `extract_file_facts_task`; cron памяти при `MEMORY_ENABLED=1`. TG polling через aiogram. MAX: `MAX_UPDATE_MODE=polling|webhook`, webhook на health-порту. VK: long poll / Callback webhook.

## 2. Цифры

`app/**/*.py` + `bot.py` + `worker.py`: TG 125 файлов / 45024 LOC; MAX 152 / 45943; VK 154 / 48081.

| слой | TG files/LOC | MAX files/LOC | VK files/LOC |
| --- | --- | --- | --- |
| transport | 2 / 341 | 11 / 2017 | 14 / 3431 |
| bot-ui | 26 / 7647 | 27 / 7603 | 27 / 8231 |
| orchestration | 14 / 7834 | 21 / 7658 | 20 / 7620 |
| llm | 21 / 9760 | 32 / 9978 | 32 / 9958 |
| memory | 22 / 6104 | 22 / 6075 | 22 / 6070 |
| storage | 15 / 4921 | 15 / 4979 | 15 / 4979 |
| infra | 19 / 4768 | 18 / 4025 | 18 / 4034 |
| media | 5 / 2648 | 5 / 2665 | 5 / 2780 |
| config | 1 / 1001 | 1 / 943 | 1 / 978 |

Сверка blob SHA `app/*.py` подтвердила известные факты с одной поправкой к формулировке «35 отличаются во всех трёх»:

- 46 идентичны во всех трёх, 378265 байт
- 34 идентичны в MAX+VK и отличаются в TG, 495147 байт
- 33 отличаются во всех трёх
- 2 файла TG=MAX, VK отличается: `app/infra/security.py`, `app/memory/embeddings.py`
- 57 путей есть не везде

Итого 33+2=35 «не канон MAX+VK среди общих файлов» — так, вероятно, считалась исходная цифра 35.

## 3. Канон MAX/VK

**Подтверждён для продуктового ядра llm/infra/storage, с оговорками.** Доказательства:

- 34 общих файла MAX=VK≠TG: MAX/VK уже разрезали `runtime` 3755→178, `media_api` 1792→79, `image_ops`, `chat_runtime`; убрали demo-ветки; починили health AppKey, CORS upload, file-facts в фоне, `min_cosine=0`.
- Decomposition MAX/VK покрывает TG `runtime`/`media_api`/`image_ops`/`chat_runtime` как re-export + новые модули. Имена функций TG runtime находятся в `chat_turn` / `history_prep` / `text_delivery` / `upload_flow` / `vision_turn` / `ui_chrome` / `nav_screens`.
- Канон **не** полный: TG содержит продуктовую память, которой нет в MAX/VK (см. ниже). VK ушёл дальше MAX в `embeddings.py` retry и `media_tools.remember_recent_media`. 10 bot-модулей MAX≠VK — транспортная адаптация, их не надо сводить.

Следствие «TG отстал по llm/infra/memory» верно для структуры и части багфиксов. Обратное тоже верно: TG новее в UX памяти.

### Только в TG — что решать отдельно от demo

Demo (переносить вперёд, если demo остаётся продуктом): `demo_policy`, `handlers/demo_pass`, `screens/demo_*`, `infra/demo_pass`, `demo_sandbox`, плюс хуки в settings/metrics/cost/rate_limiter/tooling/memory.

Кроме demo, в TG есть и нет в MAX/VK:

1. Чат-фраза `Запомни: …` пишет факт сразу (`runtime._save_chat_memory`, `extractor.explicit_memory_text`).
2. `retrieve.explicit_facts` всегда подмешивает explicit/dialogue факты в промпт.
3. `search_memory` возвращает remembered facts вместе с файлами.
4. Default prompt обещает, что запомненные факты действуют во всех темах.
5. `min_cosine=0.35` и синхронный file-facts — это скорее отставание TG, не фича.

`telegram_text.py` / `telegram_format.py` — транспорт, не продуктовая фича.

### Только в MAX/VK

Decomposition: `chat_turn`, `history_prep`, `text_delivery`, `vision_turn`, `chat_billing`, `chat_delta`, `image_tool`, `media_call`, `video_api`, `audio_api` и соседние `chat_payload`, `image_scope`, `image_sizing`, `media_cdn`, `media_types`, `transcript_delivery`, `ui_chrome`, `nav_screens`, `upload_flow`, `outbound_media`, `persona_header`, `selection_notice`, `python_version`. Это разбиение крупных TG-модулей. Покрытие TG-логики полное по чату/медиа/картинкам; не покрыты demo и перечисленные выше memory UX.

MAX-only: `app/max/*` (10), `max_text.py`, `held_av.py`. VK-only: `app/vk/*` (13), `vk_text.py`.

## 4. Протечки импортов

Заявление README/TRANSPORT MAX «транспорт изолирован, сценарии не знают мессенджер» **графом не подтверждается**.

`app/max/*` сам по себе чистый: внутренних импортов продукта нет. Но продуктовые модули импортируют platform/bot:

| repo | product→bot/transport | худшие места |
| --- | --- | --- |
| TG | 8 | `llm/vision`→aiogram; `memory/save_offer`→aiogram.types; `media/media_tools`→`app.bot.*`; `llm/image_ops`→`app.bot.image_retry` |
| MAX | 6 | `memory/save_offer`→`app.max.types`; `media/media_tools`→`app.bot.*`; `llm/image_tool`→`app.bot.image_retry` |
| VK | 4 | `media/media_tools`→`app.bot.*`; `llm/image_tool`→`app.bot.image_retry` (save_offer уже на MarkupFactory) |

Сценарии `app.bot` массово импортируют transport: TG 48, MAX 50, VK 59. Для текущего дизайна это ожидаемо, для assistant-core — граница адаптера.

Transport→bot-ui: нет, кроме ложного срабатывания `telegram_format`→`telegram_text`. VK transport→product: `vk/client`→metrics, `vk/types`→settings/media_utils.

Циклы: `infra.access ↔ envparse ↔ settings`; `storage.s3_endpoint ↔ s3_storage`; большой SCC внутри `app.bot`+часть llm/memory; в MAX/VK ещё цикл media/llm вокруг split-модулей.

Топ худших протечек: `save_offer`, `vision`, `media_tools`, `image_ops`/`image_tool`, `settings` platform fields, `constants.py` re-export hub.

Пересечение 46 идентичных файлов с `import_leaks.csv` пустое. Повторный обход нашёл две скрытые протечки волны A: `photo_pacer.py` → `app.bot.runtime._flood_send` (стр. 47) и `handlers/__init__.py` → `register` (стр. 5). Разбор: `audit/wave_a_leaks.md`.

Подробности: `audit/import_graph.md`, `audit/import_leaks.csv`, `audit/wave_a_leaks.md`.

## 5. Блокеры переноса

Красного baseline нет. Блокеры процесса, не CI:

1. Неясный канон памяти: слепой MAX/VK потеряет TG «Запомни:» и pinned facts.
2. Протечки platform types в memory/llm/media — ядро нельзя вынести копипастой.
3. Идентификаторы без `platform`: один инстанс на три мессенджера смешает Redis/Postgres/S3.
4. `settings.py` смешивает core env и platform token/webhook.
5. God `runtime` в TG vs split в MAX/VK: волна C должна выбрать MAX/VK split как форму адаптера.

## 6. Открытые вопросы

1. Канон памяти: (a) MAX/VK как есть, без чат-`Запомни:` и pinned facts; (b) вернуть TG-поведение поверх MAX/VK; (c) pinned facts да, чат-`Запомни:` нет.
2. Demo: (a) вынести в ядро как optional feature; (b) оставить только в TG-приложении; (c) удалить из горизонта переноса.
3. `platform` в данных: (a) три отдельных деплоя/БД, колонку не вводить; (b) один инстанс, ключ `(platform, user_id)` / `(platform, chat_id)`.
4. VK `embeddings.py` backoff и `remember_recent_media`: (a) взять в канон ядра; (b) оставить только VK; (c) портировать во все адаптеры.
5. `held_av.py` только в MAX: (a) MAX adapter; (b) общая оркестрация для площадок без повторной доставки байтов.
6. Album default 5 при лимите Telegram 10: (a) продуктовый лимит 5; (b) adapter cap = min(product, platform).
7. Контракт клавиатуры: (a) VK `MarkupFactory`; (b) свои DTO кнопок в ядре.
8. `job_queue` текст ошибки memory jobs в TG: (a) вернуть ветку «памяти»; (b) оставить MAX/VK.

## 7. Оценка часов

| волна | часы | содержание |
| --- | --- | --- |
| A | 10–14 | 44 идентичных файла без platform/bot-импортов + миграции + контракт-тесты |
| B | 28–40 | 34 MAX/VK + decomposition + merge памяти/demo |
| C | 48–72 | три адаптера `app/bot` + transport packages, включая `photo_pacer` и `handlers/__init__` |
| **сумма** | **86–126** | без дробления god-модулей |

Исходные 10–14 ч на все 46 файлов занижали работу: два файла нельзя вынести без правки импортов. Если волна A всё же берёт все 46, оценка A становится 13–18 ч, сумма 89–130 ч. Рекомендация и разбор: `audit/wave_a_leaks.md`.

Стоп. Жду ревью `audit/AUDIT.md`. Код не переносится.
