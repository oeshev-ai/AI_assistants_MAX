# Волна A и протечки транспорта

Пересечение 46 байтово идентичных `app/**/*.py` со списком протечек. Код приложений не менялся. Источники: `audit/raw/tree_compare.csv` (`identical_all` = 46 путей), `audit/import_leaks.csv`, повторный AST-обход этих 46 файлов в MAX (blob совпадает с TG и VK).

Протечка здесь: импорт platform-пакета (`aiogram`, `app.max`, `app.vk`) или модуля/типа `app.bot`. Ленивый импорт внутри функции учитывается.

## Пересечение с `import_leaks.csv`

Пустое. Ни один из 46 путей не встречается в CSV ни для TG, ни для MAX, ни для VK.

CSV ловил прямые импорты platform-пакетов и продуктовые модули `save_offer` / `vision` / `media_tools` / `image_ops` / `image_tool`. Эти пять файлов в набор 46 не входят: они различаются между репозиториями и стоят в волне B.

Повторный обход 46 файлов нашёл две протечки, которых нет в CSV: оба файла лежат в `app/bot`, импортируют `app.bot.*`, а не `aiogram` / `app.max` / `app.vk`. Классификатор сценариев помечал такие рёбра как внутренние, поэтому в CSV они не попали.

## Файлы пересечения после повторного обхода

### `app/bot/photo_pacer.py` (53 LOC)

Прямых импортов `aiogram` / `app.max` / `app.vk` / `Message` / `Bot` нет.

| строка | импорт | что это |
| --- | --- | --- |
| 47 | `from app.bot.runtime import _flood_send` | ленивый импорт функции оркестрации |

`_flood_send` сам platform-тип не принимает: аргумент — `Callable[[], Awaitable]`. Но реализация сидит в адаптере и ловит platform-ошибку flood control:

- TG: `app/bot/runtime.py:987`, внутри `_retry_after_flood` ловится `TelegramRetryAfter`, отказ строится через `aiogram.methods.SendMessage`
- MAX: реэкспорт `runtime.py:116` → `text_delivery.py:145`, ловится `MaxRetryAfter` / `app.max.errors.SendMessage`
- VK: реэкспорт `runtime.py:116` → `text_delivery.py:164`, ловится `VkRetryAfter` / `app.vk.errors.SendMessage`

Вынести без изменения импортов нельзя. Ядро не должно импортировать `app.bot.runtime`. Даже после переноса `_flood_send` останется завязан на тип retry площадки, пока его не внедрят колбэком или протоколом ошибок.

Тест `tests/test_image_delivery_pacing.py` в MAX уже импортирует `app.max.errors`; это страховка адаптера, не контракт ядра.

### `app/bot/handlers/__init__.py` (7 LOC)

| строка | импорт | что это |
| --- | --- | --- |
| 5 | `from app.bot.handlers.register import _register_handlers` | функция регистрации handlers площадки |

`register.py` во всех трёх репо разный и импортирует dispatcher/filters транспорта (`import_leaks.csv`: TG `aiogram`/`aiogram.filters`, MAX `app.max.dispatcher`/`app.max.filters`, VK `app.vk.dispatcher`/`app.vk.filters`). Типы `Message`/`Bot` этот `__init__.py` сам не импортирует, но тянет весь пакет handlers.

Вынести без изменения импортов нельзя. Файл — точка входа адаптера, не ядро. В волне A его быть не должно.

## Соседние случаи: своих platform/bot-импортов нет

Эти файлы входят в 46 и в CSV протечек не входят. Вынести без изменения *своих* импортов можно. Ограничение — зависимость, не строка импорта platform-типа.

### `app/bot/photo_router.py`

Импорты: `app.llm.assist_ai` (стр. 12), `app.llm.errors` (стр. 13), `app.llm.vision.build_image_content` (стр. 14). Platform/bot-типов нет.

`build_image_content` — чистая сборка `image_url`. В MAX/VK `app/llm/vision.py` platform-пакетов не импортирует. В TG тот же модуль на строках 11–12 импортирует `aiogram.Bot` и `aiogram.types.Message` (`download_telegram_file`, `extract_image_from_message`). Пока TG `vision.py` не очищен, загрузка `photo_router` в TG-процессе тянет aiogram транзитивно. Сам `photo_router.py` менять импорты не обязан: чистить нужно `vision.py` в волне B, канон MAX/VK.

### `app/memory/vision.py`

Импорт `from app.llm.vision import build_image_content` на строке 21. Та же транзитивная связка с TG `vision.py`. Свои импорты platform/bot-типов отсутствуют. Вынос без изменения своих импортов возможен после очистки `llm/vision` или при каноне MAX/VK.

### `app/memory/notices.py`

Импортов platform/bot нет. `deliver_ingest_notices(bot: object)` и `_deliver_fact_notices(bot: object, ...)` вызывают `bot.send_message` (строки 88 и 128) через duck typing. Вынести без изменения импортов можно. Контракт Bot для волны C всё равно нужен, иначе ядро останется на неявном `send_message`.

### `app/bot/album.py`, `app/bot/photo_routing.py`

Импортов `app.bot` / platform нет. `album.py` лениво берёт только `app.infra.settings`. Вынести без изменения импортов можно.

## Остальные 44 файла из 46

Прямых импортов `aiogram`, `app.max`, `app.vk`, `app.bot` нет. Список:

`app/__init__.py`, `app/bot/album.py`, `app/bot/photo_router.py`, `app/bot/photo_routing.py`, `app/infra/__init__.py`, `db_url.py`, `envparse.py`, `image_gate.py`, `logging_setup.py`, `redis_url.py`, `app/llm/__init__.py`, `builtin_tools.py`, `config.py`, `errors.py`, `exchangerate.py`, `models_config.py`, `providers.py`, `retry.py`, `speechkit_tts.py`, `video_settings.py`, `app/media/__init__.py`, `file_magic.py`, `app/memory/__init__.py`, `chunking.py`, `cleanup.py`, `file_errors.py`, `file_storage.py`, `migrate.py`, `notices.py`, `parse.py`, `rerank.py`, `search.py`, `storage.py`, `turn_budget.py`, `vision.py`, `app/storage/__init__.py`, `file_delivery.py`, `image_delivery.py`, `message_trim.py`, `pending_media.py`, `redis_await.py`, `s3_endpoint.py`, `topic_history.py`, `video_delivery.py`.

Их можно копировать в ядро без правки импортов platform/bot. Часть из них всё ещё зависит от модулей волны B (`settings`, `cost_tracker`, `media_api`, `tooling`, `openweather`, `assist_ai`, `llm.vision`, `metrics`, `rate_limiter`, `context`, `file_facts`). Это очередь пакета, не протечка транспорта.

## Пересчёт волны A

Исходная оценка **10–14 ч** считала все 46 файлов копируемыми без правки импортов. Это неверно для двух файлов.

| набор | файлов | можно без правки platform/bot-импортов | часы |
| --- | --- | --- | --- |
| исходная волна A | 46 | 44 да, 2 нет | 10–14 устарело |
| чистая волна A | 44 | да, с оговоркой TG `llm/vision` для `photo_router` и `memory/vision` | **10–14** |
| если оставить все 46 в A | 46 | нет: править `photo_pacer` и не тащить `handlers/__init__` в ядро | **13–18** |

Рекомендация: волна A = **44 файла**, `photo_pacer.py` и `handlers/__init__.py` уходят в волну C вместе с адаптером. Оценка A остаётся **10–14 ч**: снятые файлы маленькие, основная работа по-прежнему пакет, импорт-пути и контракт-тесты. `photo_router.py` и `memory/vision.py` можно оставить в A только вместе с каноном MAX/VK `llm/vision.py` либо после выноса `build_image_content` из TG-модуля с aiogram. Отдельный вынос одной функции — ещё **1–2 ч**, если волна B ещё не начата.

Сумма волн при рекомендации 44 файла: **86–126 ч**, без изменения. Если волна A всё же берёт все 46 с правкой импортов: **89–130 ч**.
