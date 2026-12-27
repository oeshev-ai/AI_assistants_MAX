# Максимальное замкнутое подмножество волны A

Источник: `audit/wave_a_closure.csv`. Импорты сняты AST-обходом MAX.
Пакетный импорт раскрывает `__init__.py`. Импорт `app.bot.constants` раскрывает hub.
Ленивые импорты внутри функций учтены.

Замкнутость: файл остаётся, только если все его внутренние импорты
(после раскрытия re-export) лежат внутри множества. Повтор до стабилизации.

Волна A: 44 файлов, 10179 LOC.
Замкнутое подмножество: **19 файлов, 1144 LOC**.

## Список

| path | LOC |
| --- | --- |
| `app/__init__.py` | 1 |
| `app/bot/photo_routing.py` | 120 |
| `app/infra/__init__.py` | 1 |
| `app/infra/db_url.py` | 35 |
| `app/infra/logging_setup.py` | 77 |
| `app/infra/redis_url.py` | 19 |
| `app/llm/__init__.py` | 1 |
| `app/llm/errors.py` | 140 |
| `app/llm/retry.py` | 18 |
| `app/llm/video_settings.py` | 197 |
| `app/media/__init__.py` | 1 |
| `app/memory/__init__.py` | 1 |
| `app/memory/chunking.py` | 140 |
| `app/memory/file_errors.py` | 30 |
| `app/memory/migrate.py` | 126 |
| `app/memory/parse.py` | 200 |
| `app/memory/turn_budget.py` | 19 |
| `app/storage/__init__.py` | 1 |
| `app/storage/redis_await.py` | 17 |
| **сумма** | **1144** |

## Выпали из-за исходящих рёбер

| path | LOC | исходящие рёбра вне множества |
| --- | --- | --- |
| `app/bot/album.py` | 440 | `app/infra/settings.py` |
| `app/bot/photo_router.py` | 455 | `app/llm/assist_ai.py`, `app/llm/vision.py` |
| `app/infra/envparse.py` | 53 | `app/infra/access.py`, `app/infra/settings.py` |
| `app/infra/image_gate.py` | 56 | `app/infra/rate_limiter.py` |
| `app/llm/builtin_tools.py` | 693 | `app/llm/exchangerate.py`, `app/llm/openweather.py`, `app/llm/tooling.py` |
| `app/llm/config.py` | 233 | `app/infra/envparse.py`, `app/infra/settings.py`, `app/llm/media_api.py`, `app/llm/models_config.py`, `app/llm/providers.py`, `app/llm/speechkit_tts.py` |
| `app/llm/exchangerate.py` | 242 | `app/infra/circuit_breaker.py`, `app/infra/metrics.py` |
| `app/llm/models_config.py` | 240 | `app/infra/settings.py` |
| `app/llm/providers.py` | 264 | `app/infra/access.py`, `app/infra/settings.py` |
| `app/llm/speechkit_tts.py` | 292 | `app/infra/envparse.py`, `app/infra/settings.py` |
| `app/media/file_magic.py` | 183 | `app/media/media_utils.py` |
| `app/memory/cleanup.py` | 289 | `app/infra/cost_tracker.py`, `app/infra/metrics.py`, `app/infra/settings.py`, `app/memory/file_storage.py`, `app/memory/storage.py` |
| `app/memory/file_storage.py` | 1139 | `app/infra/metrics.py`, `app/infra/settings.py`, `app/memory/storage.py` |
| `app/memory/notices.py` | 156 | `app/memory/cleanup.py`, `app/memory/file_facts.py`, `app/memory/file_storage.py` |
| `app/memory/rerank.py` | 194 | `app/infra/cost_tracker.py`, `app/infra/metrics.py`, `app/infra/settings.py`, `app/memory/file_storage.py` |
| `app/memory/search.py` | 148 | `app/infra/metrics.py`, `app/infra/settings.py`, `app/memory/file_storage.py`, `app/memory/rerank.py` |
| `app/memory/storage.py` | 694 | `app/infra/metrics.py`, `app/infra/settings.py` |
| `app/memory/vision.py` | 230 | `app/infra/cost_tracker.py`, `app/infra/settings.py`, `app/llm/vision.py`, `app/memory/extractor.py` |
| `app/storage/file_delivery.py` | 275 | `app/storage/image_delivery.py` |
| `app/storage/image_delivery.py` | 489 | `app/llm/media_api.py` |
| `app/storage/message_trim.py` | 173 | `app/llm/context.py` |
| `app/storage/pending_media.py` | 501 | `app/infra/access.py`, `app/infra/settings.py` |
| `app/storage/s3_endpoint.py` | 172 | `app/infra/access.py`, `app/storage/s3_storage.py` |
| `app/storage/topic_history.py` | 1079 | `app/infra/access.py`, `app/infra/settings.py`, `app/storage/message_trim.py` |
| `app/storage/video_delivery.py` | 345 | `app/llm/media_api.py`, `app/storage/image_delivery.py` |

Выпало **25** файлов. Топ исходящих рёбер, из-за которых файлы не входят в замкнутое множество:

| ребро | сколько выпавших файлов его имеют |
| --- | --- |
| `app/infra/settings.py` | 14 |
| `app/infra/metrics.py` | 6 |
| `app/infra/access.py` | 5 |
| `app/memory/file_storage.py` | 4 |
| `app/llm/media_api.py` | 3 |
| `app/infra/cost_tracker.py` | 3 |
| `app/llm/vision.py` | 2 |
| `app/infra/envparse.py` | 2 |
| `app/memory/storage.py` | 2 |
| `app/storage/image_delivery.py` | 2 |

`file_storage` / `storage` / `image_delivery` / `envparse` сами выпали раньше, поэтому их потребители тоже не замыкаются. Главный внешний якорь — `settings.py`. `photo_router.py` транзитивно доходит до `app.bot.constants` через `assist_ai` → `media_tools` → `app.bot.image_retry`.

## Транзитивная проверка

Файлов, у которых вся транзитивная оболочка уже внутри исходных 44: 19.

- `app/__init__.py` (1 LOC)
- `app/bot/photo_routing.py` (120 LOC)
- `app/infra/__init__.py` (1 LOC)
- `app/infra/db_url.py` (35 LOC)
- `app/infra/logging_setup.py` (77 LOC)
- `app/infra/redis_url.py` (19 LOC)
- `app/llm/__init__.py` (1 LOC)
- `app/llm/errors.py` (140 LOC)
- `app/llm/retry.py` (18 LOC)
- `app/llm/video_settings.py` (197 LOC)
- `app/media/__init__.py` (1 LOC)
- `app/memory/__init__.py` (1 LOC)
- `app/memory/chunking.py` (140 LOC)
- `app/memory/file_errors.py` (30 LOC)
- `app/memory/migrate.py` (126 LOC)
- `app/memory/parse.py` (200 LOC)
- `app/memory/turn_budget.py` (19 LOC)
- `app/storage/__init__.py` (1 LOC)
- `app/storage/redis_await.py` (17 LOC)

