# Сводка дособора перед волной A

READ-ONLY. Перенос не начинался. Решения: `audit/DECISIONS.md`.

## Замкнутое подмножество волны A

Исходная волна A: 44 файла, 10179 LOC. После транзитивного обхода с раскрытием `__init__.py` и `constants.py` максимальное замкнутое подмножество: **19 файлов, 1144 LOC**.

`app/__init__.py`, `app/bot/photo_routing.py`, `app/infra/__init__.py`, `app/infra/db_url.py`, `app/infra/logging_setup.py`, `app/infra/redis_url.py`, `app/llm/__init__.py`, `app/llm/errors.py`, `app/llm/retry.py`, `app/llm/video_settings.py`, `app/media/__init__.py`, `app/memory/__init__.py`, `app/memory/chunking.py`, `app/memory/file_errors.py`, `app/memory/migrate.py`, `app/memory/parse.py`, `app/memory/turn_budget.py`, `app/storage/__init__.py`, `app/storage/redis_await.py`.

Выпало **25** файлов. Топ рёбер: `settings.py` (14), `metrics.py` (6), `access.py` (5), `file_storage.py` (4), `media_api.py` (3), `cost_tracker.py` (3), `llm/vision.py` (2), `envparse.py` (2), `memory/storage.py` (2), `image_delivery.py` (2). Крупные `file_storage`, `topic_history`, `storage`, `builtin_tools` в каркас не входят: им нужны модули вне 44. Подробности: `audit/wave_a_closure.csv`, `audit/wave_a_closed_subset.md`.

## Покрытие MAX

Слои: memory **71.7%**, storage **66.5%**, llm **78.8%**. Файлы: `file_storage.py` **59.6%**, `topic_history.py` **66.2%**, `storage.py` **75.3%**, `builtin_tools.py` **39.6%**.

Замкнутое подмножество затрагивают **52** тестовых файла MAX; из них platform_free **36**, с импортом `app.bot` / `app.max` / `app.vk` **16**. Все покрывающие тесты platform_free не являются. `photo_routing` проверяется только platform-тестами; у `retry.py` и `redis_await.py` нет прямого тестового импорта.

## Ответы

`remember_recent_media` чинит потерю медиа-контекста: follow-up «речь в текст» без повторной присылки файла. В MAX/TG этот ход теряет байты.

Ветка `job_queue` с текстом «памяти» в MAX/VK удалена, не перенесена. TG по-прежнему отличает очередь памяти от очереди изображений.

## Оценка часов

Каркас на замкнутом подмножестве (19 файлов, пакет, импорт-пути, узкие тесты): **6–9 ч**. Это меньше прежних 10–14 ч волны A, потому что 25 файлов без замыкания в каркас не входят.

Вертикаль памяти целиком (memory wave A+B, `file_storage`/`storage`, settings/metrics, TG test-first merge «Запомни:» / pinned facts): **22–32 ч**.

Дальше по решению: вертикаль llm/infra, затем порты. Demo отдельно после B. Волна C в этот проект не входит.

Стоп. Жду ревью.
