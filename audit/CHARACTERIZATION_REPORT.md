# CHARACTERIZATION REPORT: wave 2b phase 0

Код трёх модулей не менялся. Существующие тесты не менялись.
Память-мерж, demo, cost_tracker не трогались. Фаза 1 не начиналась.

Локальный pytest — разработка, не приёмка переноса.

Этот файл дополнен после ревью фазы 0. Вход в фазу 1 закрыт, пока ревью
не примет четыре пункта ниже.

## Покрытие

Полный набор MAX, `pytest tests/ --cov=...`. Statements.

| Модуль | До | После | Цель |
|---|---|---|---|
| `app/memory/file_storage.py` | 59.6% (328/550) | **100%** (550/550) | ≥85% |
| `app/memory/storage.py` | 75.3% (271/360) | **100%** (360/360) | ≥90% |
| `app/storage/pending_media.py` | 65.7% (184/280) | **93.6%** (262/280) | ≥85% |

Сырьё: `audit/raw/wave2b_cov_before_full.json`, `audit/raw/wave2b_cov_after.json`.

До фазы 0 у `file_storage` был покрыт Fake (~91%), `PostgresFileStorage` — 0%.
У `storage` Fake был ~98%, SQL-класс — 40%. У `pending_media` Redis-класс — 22%.

Оставшиеся missing у `pending_media`: 381–387, 400–401, 415–421, 500–501.
Сентинел — ниже, раздел «Coverage». Даже с этой дырой измерения порог 85% выполнен.

## Что покрыто по коду модулей

**file_storage.** Fake и Postgres: insert, duplicate sha, guards kind/size/fields,
нулевой размер, статусы queued/processing/ready/failed, `MissingFile`,
`fail_chunks`, chunk guards, facts claim/processing/finish, поиск vector/text,
пустые токены, cosine edges, stale/requeue, `s3_keys_among` пустой и батч 500,
`publish_counts` и ошибка gauge, `close`/`owns_pool`, `file_store_for`,
`open_ingest_store` / `open_worker_memory` (выкл, пустой URL, успех на фейковом пуле,
development `None`, production `SystemExit`, `SystemExit` проброшен).
Двойник asyncpg: `tests/wave2b_pg.py`. Живой Postgres — отдельный opt-in набор.

Mime, сигнатуры, clamp `memory_file_max_mb`, S3 upload и `failure_text` в этих
трёх файлах не реализованы. Их текущие точки входа названы в observations.

**storage.** Fake: guards длины/source/model/confidence/limit, replace miss,
`min_cosine` отсекает слабый hit, close. SQL на двойнике: replace + overflow,
list/nearest/touch/delete/delete_all/summary/оба decay, битый uuid, `parse_vector`,
`open_fact_store`. Живой SQL — `tests/test_memory_pg_live.py`.

**pending_media.** TTL из settings (900), `from_json` края, порядок двух вложений,
in-memory identity и истечение pop/mutate, close, ABC default pop, Redis clear /
clear_user / bytes / corrupt JSON / RedisError / WatchError x5 / factory success
и ping fail в development и production. Альбомный debounce в этот модуль не входит.

Сети, S3 и прод-БД ботов не использовались. Живые SQL-проверки шли в одноразовый
контейнер `pgvector/pgvector:pg16`, не в postgres ботов.

## Новые тесты фазы 0

Существующие файлы не правились.

- `tests/wave2b_pg.py` — скриптованный asyncpg-двойник
- `tests/test_file_storage_characterization.py` — 10 тестов
- `tests/test_storage_characterization.py` — 4 теста
- `tests/test_pending_media_characterization.py` — 7 тестов

Полный набор после добавления: 1188 passed.

## Вход в фазу 1

### 1. Чистота репозиториев и mutation

Правило: mutation только в одноразовом `git worktree` или копии в temp.
Рабочее дерево приложения не пишется. Скрипт
`audit/raw/wave2b_file_storage_mutation.py` создаёт detached worktree от HEAD,
копирует туда незакоммиченные characterization-тесты, мутирует только копию,
снимает worktree в `finally`. Если sha256 исходника приложения изменился — выход 3.

Повтор 8/8 в scratch-worktree: **8/8 = 100%**. Лог:
`audit/raw/wave2b_file_storage_mutation.txt`. После прогона
`git hash-object app/memory/file_storage.py` совпадает с `HEAD`.

Доказательство по репо: `audit/raw/wave2b_cleanliness.txt`.

| Репо | `git diff HEAD` | Три модуля vs HEAD | `git status --porcelain` |
|---|---|---|---|
| MAX `D:\AI_assistants_MAX` | пустой | совпадают | не пустой: незакоммиченные тесты фазы 0 и `audit/` |
| core `D:\assistant-core` | пустой | модулей нет | пустой |
| VK `C:\Users\Олег\audit-workspace\vk` | пустой | совпадают | пустой |
| TG audit `C:\Users\Олег\audit-workspace\tg` | пустой | совпадают | после `git checkout` скриптов porcelain пустой |

`.mutmut-cache` и бэкапы `file_storage.py` в MAX нет. Worktree после прогона снят.

Tracked production в четырёх репо совпадает с HEAD. Porcelain MAX не пустой,
потому что артефакты фазы 0 ещё не коммитились.

### 2. Живой Postgres

`tests/test_memory_pg_live.py` — 6 тестов. Без `WAVE2B_PG_DSN` набор skip
(6 skipped), основной pytest не ходит в базу.
Opt-in CI: `.github/workflows/ci-memory-pg.yml`, только `workflow_dispatch`,
service `pgvector/pgvector:pg16`.

Локальный прогон на одноразовом контейнере: **6 passed**.

Что увидели на живом SQL, чего двойник не мог показать:

- constructed cosine 0.35: Fake `nearest(..., min_cosine=0.35)` берёт факт,
  pgvector считает `0.3499999940395355` и SQL `>= 0.35` факт отбрасывает.
  Чуть ниже 0.349 оба отбрасывают, чуть выше 0.351 оба берут.
- `MemoryFactStorage.replace` на живой схеме падает
  `ForeignKeyViolationError`: `_SUPERSEDE_ONE` пишет `superseded_by` на ещё
  не вставленный id. Транзакция откатывается. Overflow проверен через `add`.
- оба decay удаляют нужные ряды и оставляют explicit / свежий диалог.
- битый uuid: `replace` → `MemoryFactMissing`; `mark_processing` /
  `mark_failed` → `ValueError`; `get` / `delete` / `claim_facts` глотают.
- `parse_vector("[nan]")` читает NaN в Python; `vector_literal` отвергает;
  `INSERT ... '[nan,...]'::vector` Postgres отвергает (`NaN not allowed in vector`).
- `PostgresFileStorage.mark_failed` на `ready` — no-op, как у Fake.

### 3. `delete_failed_before`

Call sites в MAX, TG и VK: только `app/memory/cleanup.py` → `run_cleanup` →
`memory_cleanup_task`. Регистрация — cron воркера, не per-user handler.
Тесты дергают `run_cleanup` / Fake напрямую.

Вердикт: **намеренный глобальный cron**. Метод чистит failed-файлы всех
пользователей по возрасту. Per-user вызова нет. В ядро можно переносить
как есть, с этой семантикой в описании. Баг межпользовательского удаления
из пользовательского пути не подтверждён.

### 4. Coverage и missing-строки `pending_media`

Конфиг: coverage.py **7.18.1**, pytest-cov **7.1.0**.
`concurrency=[]`, `branch=False`, `source=None`, `parallel=False`.
`.coveragerc` нет. В `pyproject.toml` нет `[tool.coverage]`.
`pytest.ini`: `asyncio_mode=auto`. Фаза 0 мерила через
`pytest --cov=app.storage.pending_media`.

Сырьё: `audit/raw/wave2b_coverage_sentinel.txt`. Считать хиты нужно по
`coverage.Coverage.get_data().lines()`. У `analysis2` в 7.18 индекс 1 —
список statements, не executed.

Сентинел на живом Redis `get` / `pop` / `clear_user`:

- tracer видит 378 (`await get`), 381 (`if not raw`), 382 (`return None` на
  пустом ключе), 383, 385 (`from_json`), 400–401, 412 (`await getdel`), 415–419.
- существующий `test_redis_key_has_file_id_only` проверяет `file-1` после
  `get`: без строк 381–385 тест не проходит.
- coverage после того же пути записывает 378 и 412 и **не** записывает
  381–387, 400–401, 415–421.

Контроль Fake: `await self.find_sha(...)` в `FakeFileStorage.insert_queued`
coverage записывает и 238, и продолжение 239–240, 256.

Контроль живого asyncpg: `audit/raw/wave2b_live_pg_coverage.py`.
После успешных `await conn.fetch/execute/fetchrow` coverage записал
продолжения `storage.add` 412–413, `nearest` 469, `list_active` 437,
`file_storage.find_sha` 589, `mark_processing` 632, `get` 794.
Сырьё: `audit/raw/wave2b_live_pg_coverage.txt`.

Вывод: coverage.py умеет продолжения после `await` корутины и после
успешного `await` asyncpg. Дыра остаётся на продолжении после
`await` клиента Redis/fakeredis в `pending_media`. 93.6% — нижняя оценка
этих Redis-путей. Чинить coverage на 3.11 не требуется. Существующие
тесты уже проверяют результат `get`/`pop`.

## Mutation spot-check

Решающие функции: `_check_file` и `_check_chunk`. 8 мутантов, все убиты.
**8/8 = 100%**, повтор в scratch-worktree.

## Наблюдения

`audit/characterization_observations.md`.

Новые пункты после живого SQL, не исправлялись:

- Fake и pgvector расходятся на constructed cosine 0.35.
- Живой `replace` ломается о FK `superseded_by`.
- pgvector не хранит NaN; `parse_vector` строку `[nan]` всё ещё читает.

## Бэклог, не блокеры фазы 1

- storage #2: `parse_vector` не проверяет конечность.
- pending_media #3: in-memory `get` отдаёт тот же объект, Redis — новый.

## Диагноз replace

FK не deferrable. Схема прода совпадает с миграциями. Путь extractor
достижим и глотает ошибку. Подробности: `audit/raw/wave2b_replace_diagnosis.md`.
Баг открыт, в 2b не чинится.

## Стоп

Фаза 0 принята. Фаза 1 разрешена после коммита артефактов.
