# WAVE 1 REPORT: каркас assistant-core

Пакет: `D:\assistant-core`. Приложения: MAX `D:\AI_assistants_MAX`, TG `C:\Users\Олег\audit-workspace\tg`, VK `C:\Users\Олег\audit-workspace\vk`.

Перенесены ровно 13 модулей и 5 SQL-файлов. `settings` / `metrics` / `access` не менялись. Существующие тесты не правились и не удалялись. Волна 2 не начиналась.

## Карта путей и LOC

LOC считались по LF-нормализованному git blob исходника на HEAD приложения.

| Старый путь | Новый путь | LOC |
|---|---|---|
| `app/bot/photo_routing.py` | `assistant_core/media/photo_routing.py` | 120 |
| `app/infra/db_url.py` | `assistant_core/infra/db_url.py` | 35 |
| `app/infra/logging_setup.py` | `assistant_core/infra/logging_setup.py` | 77 |
| `app/infra/redis_url.py` | `assistant_core/infra/redis_url.py` | 19 |
| `app/llm/errors.py` | `assistant_core/llm/errors.py` | 140 |
| `app/llm/retry.py` | `assistant_core/llm/retry.py` | 18 |
| `app/llm/video_settings.py` | `assistant_core/llm/video_settings.py` | 197 |
| `app/memory/chunking.py` | `assistant_core/memory/chunking.py` | 140 |
| `app/memory/file_errors.py` | `assistant_core/memory/file_errors.py` | 30 |
| `app/memory/migrate.py` | `assistant_core/memory/migrate.py` | 126 → 137 |
| `app/memory/parse.py` | `assistant_core/memory/parse.py` | 200 |
| `app/memory/turn_budget.py` | `assistant_core/memory/turn_budget.py` | 19 |
| `app/storage/redis_await.py` | `assistant_core/storage/redis_await.py` | 17 |
| `app/memory/migrations/0001_init.sql` | `assistant_core/memory/migrations/0001_init.sql` | package data |
| `app/memory/migrations/0002_files.sql` | `assistant_core/memory/migrations/0002_files.sql` | package data |
| `app/memory/migrations/0003_vision_decay.sql` | `assistant_core/memory/migrations/0003_vision_decay.sql` | package data |
| `app/memory/migrations/0004_facts_docx.sql` | `assistant_core/memory/migrations/0004_facts_docx.sql` | package data |
| `app/memory/migrations/0005_processing_stamp.sql` | `assistant_core/memory/migrations/0005_processing_stamp.sql` | package data |

Сумма LOC исходных 13 модулей: 1138.

12 модулей перенесены побайтово после нормализации CRLF→LF. `migrate.py` изменён только в загрузке SQL по умолчанию: `load_migrations(directory)` по-прежнему читает `Path`, а `load_migrations()` без аргумента берёт файлы через `importlib.resources`. Копии SQL в приложениях оставлены: существующие тесты читают `app/memory/migrations/*.sql`.

Checksum SQL в приложениях не менялись.

MAX/TG working tree (CRLF):

- `0001_init.sql` `3d290d711d2455226a12220397ecff016c9abd57b11453ce2e99a912040cbc7a`
- `0002_files.sql` `e78fee17d3b3e3ae53968cdafa1f92c51940a4a705de7b0a7d5c329723cc47a7`
- `0003_vision_decay.sql` `29688013caf69ebd12938bf67552d715fea27d188b58a5247df82c1db72e5f36`
- `0004_facts_docx.sql` `3884f0560cae58a0a130ca7cd908eec4a2ca63745d5a5244b3e6f04aefb4eff0`
- `0005_processing_stamp.sql` `611b7dec83355062f1eb59e43324a9c5568b500f42a2c65767958b2de0153bf4`

VK working tree хранит те же файлы с LF, checksum байт другой, содержимое после нормализации совпадает. В пакет скопированы байты MAX/TG.

## Shim-файлы и реэкспорт

Во всех трёх репозиториях старые пути стали shim:

`from assistant_core.<module> import *` плюс явный реэкспорт всех имён модуля, включая приватные.

### `app/bot/photo_routing.py` → `assistant_core.media.photo_routing`

`PhotoIntent`, `_ANALYZE_MARKERS`, `_EDIT_MARKERS`, `_PERSON`, `_PHOTO_REF`, `_STYLE`, `_explicit_roles`, `_mentioned_indexes`, `_photo_intent`, `resolve_roles`

### `app/infra/db_url.py` → `assistant_core.infra.db_url`

`compose_memory_db_url`, `memory_db_url_has_password`

### `app/infra/logging_setup.py` → `assistant_core.infra.logging_setup`

`bind_request_context`, `clear_request_context`, `configure_logging`

### `app/infra/redis_url.py` → `assistant_core.infra.redis_url`

`compose_redis_url`

### `app/llm/errors.py` → `assistant_core.llm.errors`

`FALLBACK_CODES`, `NO_FALLBACK_CODES`, `NO_FALLBACK_STATUSES`, `PAID_AMBIGUOUS_CODES`, `AssistAIError`, `_normalized_code`, `counts_toward_circuit`, `fallback_reason`, `is_rate_limited`

### `app/llm/retry.py` → `assistant_core.llm.retry`

`MAX_RETRY_AFTER_SECONDS`, `RATE_LIMIT_RETRIES`, `sleep`

### `app/llm/video_settings.py` → `assistant_core.llm.video_settings`

`DEFAULT_VIDEO_ASPECT_RATIO`, `DEFAULT_VIDEO_DURATION`, `DEFAULT_VIDEO_GENERATE_AUDIO`, `DEFAULT_VIDEO_RESOLUTION`, `VIDEO_ASPECT_RATIOS`, `VIDEO_DURATIONS`, `VIDEO_RESOLUTIONS`, `VideoSettings`, `VideoSettingsScope`, `_REQUEST_VIDEO`, `_VIDEO_KINDS`, `coerce_aspect_ratio`, `coerce_duration`, `coerce_generate_audio`, `coerce_resolution`, `current_video_settings`, `parse_video_callback`, `resolve_video_settings`, `split_video_persona`, `video_settings_from`, `video_settings_summary`

### `app/memory/chunking.py` → `assistant_core.memory.chunking`

`TooManyChunks`, `_PARAGRAPH`, `_SENTENCE`, `_pack`, `_split_long`, `_split_words`, `_tail`, `_units`, `chunk_pages`

### `app/memory/file_errors.py` → `assistant_core.memory.file_errors`

`_TEXT`, `failure_text`

### `app/memory/migrate.py` → `assistant_core.memory.migrate`

`MigrationConn`, `_DOLLAR_QUOTE`, `_MIGRATIONS`, `_MigrationTx`, `_NAME`, `_load_from_directory`, `_version`, `apply_migrations`, `load_migrations`, `migration_statements`

### `app/memory/parse.py` → `assistant_core.memory.parse`

`NoTextLayer`, `ParseFailed`, `_DOCX_MIME`, `_IMAGE_SUFFIXES`, `_TEXT_SUFFIXES`, `_ZIP_LOCAL`, `decode_text`, `docx_signature_matches`, `docx_text`, `is_docx_document`, `is_image_document`, `is_pdf_document`, `is_text_document`, `pdf_overview`, `pdf_pages`, `read_text_file`

### `app/memory/turn_budget.py` → `assistant_core.memory.turn_budget`

`_USED`, `note_turn_input_tokens`, `turn_input_tokens`

### `app/storage/redis_await.py` → `assistant_core.storage.redis_await`

`_T`, `await_redis`

Grep/AST по `app/`, `tests/`, `scripts/`, `bot.py`, `worker.py` во всех трёх репо: каждое используемое имя есть на shim и импортируется в runtime. Потерянных публичных или приватных имён нет.

## Совместимость установки

`assistant-core` поставлен editable в venv прогонов: `C:\Users\Олег\audit-workspace\venv`. Пакет не публиковался, git-тег не ставился, LICENSE не выбирался.

В `requirements*.in` приложений зависимость не добавлялась: пакет ещё не публикуется, а lock-файлы CI завязаны на pip-compile. Docker-образ приложения тоже пока не ставит `assistant-core`. Локальная приёмка шла через editable install.

В MAX `pyproject.toml` добавлен `extend-exclude = ["audit"]`, иначе `ruff check .` падает на артефактах аудита.

## Страховка

- import-linter: контракт forbidden `aiogram` и `app`. Подпакеты `app.max` / `app.vk` import-linter не принимает как external forbidden modules; запрет `app` их покрывает.
- Намеренное нарушение: в `assistant_core.infra.db_url` добавлен `import aiogram`. `lint-imports` стал BROKEN (`assistant_core.infra.db_url -> aiogram`). Нарушение откатили, контракт снова KEPT.
- Новые тесты ядра: `tests/test_photo_routing.py`, `tests/test_retry.py`, `tests/test_redis_await.py`, `tests/test_smoke_imports.py`, `tests/test_migrations_packaged.py`.
- Smoke: каждый модуль ядра импортируется в чистом процессе без `aiogram` и `app`.
- CI ядра: ruff check + format --check, mypy, pytest, lint-imports.
- Makefile/justfile: lint, type, test, all.

Прогон ядра:

```
ruff check: All checks passed
ruff format --check: 25 files already formatted
mypy: Success: no issues found in 19 source files
pytest: 22 passed
lint-imports: Contracts: 1 kept, 0 broken
```

## Миграции

Throwaway Postgres: `pgvector/pgvector:pg16`, контейнер `wave1-pg`. Боевой дамп не найден.

1. Пустая БД `memory`: `apply_migrations` → `[1, 2, 3, 4, 5]`, таблицы `memory_facts` и `memory_files` созданы, повторный прогон `[]`.
2. Копия существующей: БД `memory_existing` мигрирована, `pg_dump`/`pg_restore` в `memory_copy`, повторный `apply_migrations` → `[]`, версии `[1, 2, 3, 4, 5]`.
3. Checksum packaged SQL совпали с MAX/TG копиями.

## settings / metrics / access

Не тронуты. `git diff` по `app/infra/settings.py`, `app/infra/metrics.py`, `app/infra/access.py` пустой во всех трёх репо. Существующие тесты без diff.

## Что не удалось

- Боевой/стендовый дамп существующей БД не найден; вместо него использована свежемигрированная БД и её `pg_dump`/`pg_restore` копия.
- Docker-образы приложений и CI приложений ещё не ставят `assistant-core`. Это сознательно оставлено до публикации/подключения пакета: иначе пришлось бы менять hashed lock.
- import-linter не принимает `app.max` и `app.vk` как отдельные external forbidden modules. Запрещён корневой `app`.

## Приёмка

| Проверка | MAX | TG | VK | assistant-core |
|---|---|---|---|---|
| pytest | 1166 passed | 1166 passed | 1209 passed | 22 passed |
| ruff check | pass | pass | pass | pass |
| ruff format --check | pass | pass | pass | pass |
| mypy | pass | pass | pass | pass |
| lint-imports | — | — | — | pass |

## Прогоны ДО

Полный вывод лежит также в `audit/raw/wave1_before/utf8/`.

#### max ruff_check

```
F401 [*] `hashlib` imported but unused
 --> audit\audit_compare.py:6:8
  |
5 | import csv
6 | import hashlib
  |        ^^^^^^^
7 | import subprocess
8 | from collections import defaultdict
  |
help: Remove unused import: `hashlib`
  |
5 | import csv
  - import hashlib
6 | import subprocess
  |

S603 `subprocess` call: check for execution of untrusted input
  --> audit\audit_compare.py:20:9
   |
19 | def git(repo: Path, *args: str) -> str:
20 |     r = subprocess.run(
   |         ^^^^^^^^^^^^^^
21 |         ["git", "-C", str(repo), *args],
22 |         check=True,
   |

S607 Starting a process with a partial executable path
  --> audit\audit_compare.py:21:9
   |
19 | def git(repo: Path, *args: str) -> str:
20 |     r = subprocess.run(
21 |         ["git", "-C", str(repo), *args],
   |         ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
22 |         check=True,
23 |         capture_output=True,
   |

RUF059 Unpacked variable `mode` is never used
  --> audit\audit_compare.py:36:9
   |
34 |     for line in listing.splitlines():
35 |         meta, path = line.split("\t", 1)
36 |         mode, kind, sha = meta.split()
   |         ^^^^
37 |         if kind != "blob":
38 |             continue
   |
help: Prefix it with an underscore or any other dummy variable pattern
   |
35 |         meta, path = line.split("\t", 1)
   -         mode, kind, sha = meta.split()
36 +         _mode, kind, sha = meta.split()
37 |         if kind != "blob":
   |
note: This is an unsafe fix and may change runtime behavior

S603 `subprocess` call: check for execution of untrusted input
  --> audit\audit_compare.py:47:9
   |
46 | def blob_bytes(repo: Path, sha: str) -> bytes:
47 |     r = subprocess.run(
   |         ^^^^^^^^^^^^^^
48 |         ["git", "-C", str(repo), "cat-file", "blob", sha],
49 |         check=True,
   |

S607 Starting a process with a partial executable path
  --> audit\audit_compare.py:48:9
   |
46 | def blob_bytes(repo: Path, sha: str) -> bytes:
47 |     r = subprocess.run(
48 |         ["git", "-C", str(repo), "cat-file", "blob", sha],
   |         ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
49 |         check=True,
50 |         capture_output=True,
   |

F401 [*] `hashlib` imported but unused
 --> audit\raw\compare_tests.py:1:8
  |
1 | import hashlib
  |        ^^^^^^^
2 | import subprocess
3 | from collections import defaultdict
  |
help: Remove unused import: `hashlib`
  |
  - import hashlib
1 | import subprocess
  |

F401 [*] `collections.defaultdict` imported but unused
 --> audit\raw\compare_tests.py:3:25
  |
1 | import hashlib
2 | import subprocess
3 | from collections import defaultdict
  |                         ^^^^^^^^^^^
4 | from pathlib import Path
  |
help: Remove unused import: `collections.defaultdict`
  |
2 | import subprocess
  - from collections import defaultdict
3 | from pathlib import Path
  |

S603 `subprocess` call: check for execution of untrusted input
  --> audit\raw\compare_tests.py:14:15
   |
13 | def tests(repo: Path) -> dict[str, str]:
14 |     listing = subprocess.check_output(
   |               ^^^^^^^^^^^^^^^^^^^^^^^
15 |         ["git", "-C", str(repo), "ls-tree", "-r", "HEAD", "tests"],
16 |         text=True,
   |

S607 Starting a process with a partial executable path
  --> audit\raw\compare_tests.py:15:9
   |
13 | def tests(repo: Path) -> dict[str, str]:
14 |     listing = subprocess.check_output(
15 |         ["git", "-C", str(repo), "ls-tree", "-r", "HEAD", "tests"],
   |         ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
16 |         text=True,
17 |         encoding="utf-8",
   |

S603 `subprocess` call: check for execution of untrusted input
  --> audit\raw\dump_diffs.py:20:9
   |
19 | def blob(repo: Path, sha: str) -> str:
20 |     r = subprocess.run(
   |         ^^^^^^^^^^^^^^
21 |         ["git", "-C", str(repo), "cat-file", "blob", sha],
22 |         check=True,
   |

S607 Starting a process with a partial executable path
  --> audit\raw\dump_diffs.py:21:9
   |
19 | def blob(repo: Path, sha: str) -> str:
20 |     r = subprocess.run(
21 |         ["git", "-C", str(repo), "cat-file", "blob", sha],
   |         ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
22 |         check=True,
23 |         capture_output=True,
   |

RUF059 Unpacked variable `n` is never used
  --> audit\raw\dump_diffs.py:71:29
   |
69 |         rec = {"path": path, "category": cat}
70 |         for a, b in pairs:
71 |             added, removed, n = write_pair(path, a, b, blobs[a], blobs[b])
   |                             ^
72 |             rec[f"{a}_{b}_plus"] = added
73 |             rec[f"{a}_{b}_minus"] = removed
   |
help: Prefix it with an underscore or any other dummy variable pattern
   |
70 |         for a, b in pairs:
   -             added, removed, n = write_pair(path, a, b, blobs[a], blobs[b])
71 +             added, removed, _n = write_pair(path, a, b, blobs[a], blobs[b])
72 |             rec[f"{a}_{b}_plus"] = added
   |
note: This is an unsafe fix and may change runtime behavior

Found 13 errors.
[*] 3 fixable with `--fix` (2 unsafe fixes available with `--fix --unsafe-fixes`).
```

#### max ruff_format

```
unformatted: File would be reformatted
   --> audit\raw\canonical_map.py:36:16
   |
35 |
   - def reason_for(path: str, row: dict[str, str], div: dict[str, str] | None) -> tuple[str, str, str]:
36 + def reason_for(
37 +     path: str, row: dict[str, str], div: dict[str, str] | None
38 + ) -> tuple[str, str, str]:
39 |     cat = row["category"]
--------------------------------------------------------------------------------
46 |     if cat == "identical_all":
   -         return "max", sha_max, "Byte-identical in TG, MAX and VK; MAX is the working canon."
47 +         return (
48 +             "max",
49 +             sha_max,
50 +             "Byte-identical in TG, MAX and VK; MAX is the working canon.",
51 +         )
52 |     if cat == "max_vk_same_tg_diff":
   -         return "max", sha_max, "MAX and VK share the blob; TG differs, so MAX is the product canon."
53 +         return (
54 +             "max",
55 +             sha_max,
56 +             "MAX and VK share the blob; TG differs, so MAX is the product canon.",
57 +         )
58 |     if cat == "tg_max_same_vk_diff":
   -         return "vk", sha_vk, "VK diverged from identical TG/MAX and is ahead on this file."
59 +         return (
60 +             "vk",
61 +             sha_vk,
62 +             "VK diverged from identical TG/MAX and is ahead on this file.",
63 +         )
64 |     if cat == "max_vk_only":
   -         return "max", sha_max, "MAX/VK split module absent from TG; MAX blob matches VK."
65 +         return (
66 +             "max",
67 +             sha_max,
68 +             "MAX/VK split module absent from TG; MAX blob matches VK.",
69 +         )
70 |     if cat == "max_vk_only_differ":
   -         return "merge-needed", sha_max, "MAX and VK both have the file but the blobs differ by platform."
71 +         return (
72 +             "merge-needed",
73 +             sha_max,
74 +             "MAX and VK both have the file but the blobs differ by platform.",
75 +         )
76 |     if cat == "max_only":
--------------------------------------------------------------------------------
80 |     if cat == "tg_only":
   -         return "tg", sha_tg, "TG-only file, kept for demo or Telegram transport until later waves."
81 +         return (
82 +             "tg",
83 +             sha_tg,
84 +             "TG-only file, kept for demo or Telegram transport until later waves.",
85 +         )
86 |     if cat == "all_differ":
   -         if path.startswith("app/bot/") or path.startswith("app/infra/access") or path.endswith("settings.py"):
   -             return "merge-needed", sha_max, "All three platforms differ; keep per-adapter sources, do not pick one blob."
87 +         if (
88 +             path.startswith("app/bot/")
89 +             or path.startswith("app/infra/access")
90 +             or path.endswith("settings.py")
91 +         ):
92 +             return (
93 +                 "merge-needed",
94 +                 sha_max,
95 +                 "All three platforms differ; keep per-adapter sources, do not pick one blob.",
96 +             )
97 |         rationale = (div or {}).get("rationale") or "All three blobs differ."
   |

unformatted: File would be reformatted
  --> audit\raw\coverage_summary.py:22:16
   |
21 |         for layer in layers:
   -             if f"/app/{layer}/" in n or n.endswith(f"app/{layer}.py") or f"app/{layer}/" in n:
22 +             if (
23 +                 f"/app/{layer}/" in n
24 +                 or n.endswith(f"app/{layer}.py")
25 +                 or f"app/{layer}/" in n
26 +             ):
27 |                 summary = info["summary"]
--------------------------------------------------------------------------------
39 |         pct = 100.0 * covered / stmts if stmts else 0.0
   -         print(f"{layer} files={len(rows)} stmts={stmts} covered={covered} pct={pct:.2f}")
40 +         print(
41 +             f"{layer} files={len(rows)} stmts={stmts} covered={covered} pct={pct:.2f}"
42 +         )
43 |     wanted = [
--------------------------------------------------------------------------------
66 |     print("combined_pct", totals.get("percent_covered"))
   -     print("combined_stmts", totals.get("num_statements"), "covered", totals.get("covered_lines"))
67 +     print(
68 +         "combined_stmts",
69 +         totals.get("num_statements"),
70 +         "covered",
71 +         totals.get("covered_lines"),
72 +     )
73 |
   |

unformatted: File would be reformatted
  --> audit\raw\dump_diffs.py:28:16
   |
27 |
   - def write_pair(path: str, left_name: str, right_name: str, left: str, right: str) -> None:
28 + def write_pair(
29 +     path: str, left_name: str, right_name: str, left: str, right: str
30 + ) -> None:
31 |     import difflib
--------------------------------------------------------------------------------
42 |     )
   -     added = sum(1 for line in diff if line.startswith("+") and not line.startswith("+++"))
   -     removed = sum(1 for line in diff if line.startswith("-") and not line.startswith("---"))
43 +     added = sum(
44 +         1 for line in diff if line.startswith("+") and not line.startswith("+++")
45 +     )
46 +     removed = sum(
47 +         1 for line in diff if line.startswith("-") and not line.startswith("---")
48 +     )
49 |     safe = path.replace("/", "__")
   |

unformatted: File would be reformatted
   --> audit\raw\scan_constants.py:29:6
    |
28  |     (re.compile(r"\b4096\b"), "4096", "Telegram/VK edit limit or leftover TG ceiling"),
    -     (re.compile(r"UTF-16|utf-16|utf_16"), "UTF-16", "Telegram counts UTF-16 code units"),
    -     (re.compile(r"MarkdownV2|parse_mode"), "MarkdownV2/parse_mode", "Telegram formatting API"),
29  +     (
30  +         re.compile(r"UTF-16|utf-16|utf_16"),
31  +         "UTF-16",
32  +         "Telegram counts UTF-16 code units",
33  +     ),
34  +     (
35  +         re.compile(r"MarkdownV2|parse_mode"),
36  +         "MarkdownV2/parse_mode",
37  +         "Telegram formatting API",
38  +     ),
39  |     (re.compile(r"\bHTML\b"), "HTML", "markup dialect differs by platform"),
40  |     (re.compile(r"callback_data"), "callback_data", "Telegram inline keyboard field"),
    -     (re.compile(r"TELEGRAM_|telegram_"), "telegram_*", "Telegram identifier in non-transport layer"),
    -     (re.compile(r"download_telegram_file"), "download_telegram_file", "Telegram download helper name"),
    -     (re.compile(r"20\s*\*\s*1024\s*\*\s*1024|MAX_IMAGE_SIZE_MB\s*=\s*20|_TELEGRAM_GET_FILE"), "20MB", "Telegram getFile 20MB ceiling"),
    -     (re.compile(r"50\s*\*\s*1024\s*\*\s*1024|FILE_MAX_MB.*50|MEMORY_FILE_MAX_MB"), "50MB", "file size ceiling, check if platform"),
    -     (re.compile(r"TEXT_LIMIT\s*=\s*10|20 msg|msg/min"), "rate", "message rate; TG bots often 20/min, code uses 10/min"),
    -     (re.compile(r"max_album_items|MAX_ALBUM_ITEMS|альбом"), "album", "album size; TG albums are up to 10"),
    -     (re.compile(r"InlineKeyboardButton|InlineKeyboardMarkup"), "InlineKeyboard*", "Telegram keyboard types reused as facade"),
    -     (re.compile(r"from_user|message\.chat"), "from_user/chat", "aiogram-shaped message fields"),
41  +     (
42  +         re.compile(r"TELEGRAM_|telegram_"),
43  +         "telegram_*",
44  +         "Telegram identifier in non-transport layer",
45  +     ),
46  +     (
47  +         re.compile(r"download_telegram_file"),
48  +         "download_telegram_file",
49  +         "Telegram download helper name",
50  +     ),
51  +     (
52  +         re.compile(
53  +             r"20\s*\*\s*1024\s*\*\s*1024|MAX_IMAGE_SIZE_MB\s*=\s*20|_TELEGRAM_GET_FILE"
54  +         ),
55  +         "20MB",
56  +         "Telegram getFile 20MB ceiling",
57  +     ),
58  +     (
59  +         re.compile(r"50\s*\*\s*1024\s*\*\s*1024|FILE_MAX_MB.*50|MEMORY_FILE_MAX_MB"),
60  +         "50MB",
61  +         "file size ceiling, check if platform",
62  +     ),
63  +     (
64  +         re.compile(r"TEXT_LIMIT\s*=\s*10|20 msg|msg/min"),
65  +         "rate",
66  +         "message rate; TG bots often 20/min, code uses 10/min",
67  +     ),
68  +     (
69  +         re.compile(r"max_album_items|MAX_ALBUM_ITEMS|альбом"),
70  +         "album",
71  +         "album size; TG albums are up to 10",
72  +     ),
73  +     (
74  +         re.compile(r"InlineKeyboardButton|InlineKeyboardMarkup"),
75  +         "InlineKeyboard*",
76  +         "Telegram keyboard types reused as facade",
77  +     ),
78  +     (
79  +         re.compile(r"from_user|message\.chat"),
80  +         "from_user/chat",
81  +         "aiogram-shaped message fields",
82  +     ),
83  | ]
--------------------------------------------------------------------------------
92  |     for repo, root in REPOS.items():
    -         files = [root / "bot.py", root / "worker.py", *sorted((root / "app").rglob("*.py"))]
93  +         files = [
94  +             root / "bot.py",
95  +             root / "worker.py",
96  +             *sorted((root / "app").rglob("*.py")),
97  +         ]
98  |         for path in files:
--------------------------------------------------------------------------------
115 |                         if constant == "album":
    -                             proposal = "default is 5 in settings; TG API album is 10 — confirm"
116 +                             proposal = (
117 +                                 "default is 5 in settings; TG API album is 10 — confirm"
118 +                             )
119 |                         if constant == "rate":
    |

unformatted: File would be reformatted
   --> audit\raw\scan_wave_a_leaks.py:124:11
    |
123 |
    -     print("--- all imports of identical files that mention bot/platform/vision/constants ---")
124 +     print(
125 +         "--- all imports of identical files that mention bot/platform/vision/constants ---"
126 +     )
127 |     for rel in paths:
    |

unformatted: File would be reformatted
  --> audit\raw\wave1_identity.py:41:23
   |
40 |             for name, data in texts.items():
   -                 print(" ", name, hashlib.sha256(data).hexdigest(), "nl", data.count(b"\n"))
41 +                 print(
42 +                     " ", name, hashlib.sha256(data).hexdigest(), "nl", data.count(b"\n")
43 +                 )
44 |     mig = "app/memory/migrations"
   |

unformatted: File would be reformatted
   --> audit\raw\wave1_names.py:72:29
    |
71  |         mig = root / "app" / "memory" / "migrations"
    -         sql_hashes[name] = {
    -             p.name: sha256(p) for p in sorted(mig.glob("*.sql"))
    -         }
72  +         sql_hashes[name] = {p.name: sha256(p) for p in sorted(mig.glob("*.sql"))}
73  |     print("sql_same", sql_hashes["max"] == sql_hashes["tg"] == sql_hashes["vk"])
--------------------------------------------------------------------------------
100 |                             module_imports[alias.name].add(alias.asname or alias.name)
    -                             aliases[alias.asname or alias.name.split(".")[-1]] = alias.name
101 +                             aliases[alias.asname or alias.name.split(".")[-1]] = (
102 +                                 alias.name
103 +                             )
104 |                 elif isinstance(node, ast.ImportFrom) and node.module:
    |

unformatted: File would be reformatted
   --> audit\raw\wave_a_closure.py:123:34
    |
122 |                 if alias.name != "*":
    -                     found.append((node.lineno, f"{resolved}.{alias.name}" if resolved else alias.name))
123 +                     found.append(
124 +                         (
125 +                             node.lineno,
126 +                             f"{resolved}.{alias.name}" if resolved else alias.name,
127 +                         )
128 +                     )
129 |     return found
--------------------------------------------------------------------------------
169 |         return "pull-in"
    -     if target.startswith("app/bot/") or target.startswith("app/max/") or target.startswith("app/vk/"):
170 +     if (
171 +         target.startswith("app/bot/")
172 +         or target.startswith("app/max/")
173 +         or target.startswith("app/vk/")
174 +     ):
175 |         return "defer"
--------------------------------------------------------------------------------
275 |             lines = import_lines.get((path, target), [])
    -             via = "direct" if target in expanded.get(path, set()) and target in direct.get(path, set()) else "transitive"
276 +             via = (
277 +                 "direct"
278 +                 if target in expanded.get(path, set())
279 +                 and target in direct.get(path, set())
280 +                 else "transitive"
281 +             )
282 |             if target in direct.get(path, set()):
--------------------------------------------------------------------------------
289 |             if lines:
    -                 note_bits.append("lines " + ",".join(str(n) for n in sorted(set(lines))))
290 +                 note_bits.append(
291 +                     "lines " + ",".join(str(n) for n in sorted(set(lines)))
292 +                 )
293 |             if target == "app/bot/constants.py":
--------------------------------------------------------------------------------
347 |     lines.append("Источник: `audit/wave_a_closure.csv`. Импорты сняты AST-обходом MAX.")
    -     lines.append("Пакетный импорт раскрывает `__init__.py`. Импорт `app.bot.constants` раскрывает hub.")
348 +     lines.append(
349 +         "Пакетный импорт раскрывает `__init__.py`. Импорт `app.bot.constants` раскрывает hub."
350 +     )
351 |     lines.append("Ленивые импорты внутри функций учтены.")
352 |     lines.append("")
353 |     lines.append("Замкнутость: файл остаётся, только если все его внутренние импорты")
    -     lines.append("(после раскрытия re-export) лежат внутри множества. Повтор до стабилизации.")
354 +     lines.append(
355 +         "(после раскрытия re-export) лежат внутри множества. Повтор до стабилизации."
356 +     )
357 |     lines.append("")
358 |     lines.append(f"Волна A: {len(WAVE_A)} файлов, {sum(locs.values())} LOC.")
    -     lines.append(f"Замкнутое подмножество: **{len(closed_sorted)} файлов, {sum(locs[p] for p in closed_sorted)} LOC**.")
359 +     lines.append(
360 +         f"Замкнутое подмножество: **{len(closed_sorted)} файлов, {sum(locs[p] for p in closed_sorted)} LOC**."
361 +     )
362 |     lines.append("")
--------------------------------------------------------------------------------
382 |             shown = outside or edges
    -             lines.append(f"| `{path}` | {locs[path]} | {', '.join(f'`{e}`' for e in shown)} |")
383 +             lines.append(
384 +                 f"| `{path}` | {locs[path]} | {', '.join(f'`{e}`' for e in shown)} |"
385 +             )
386 |     lines.append("")
    |

unformatted: File would be reformatted
  --> audit\raw\write_baseline.py:24:10
   |
23 |         ("ruff format --check .", f"baseline_{repo}_ruff_format.txt"),
   -         ("mypy app bot.py worker.py --ignore-missing-imports", f"baseline_{repo}_mypy.txt"),
24 +         (
25 +             "mypy app bot.py worker.py --ignore-missing-imports",
26 +             f"baseline_{repo}_mypy.txt",
27 +         ),
28 |         ("pytest tests/ -q", f"baseline_{repo}_pytest.txt"),
--------------------------------------------------------------------------------
42 | parts.append("| --- | --- | --- | --- | --- | --- |")
   - parts.append("| tg | pass | 297 formatted | 125 files, 0 issues | 1166 passed, 1 warning, 129.07s | 1166 |")
   - parts.append("| max | pass | 326 formatted | 152 files, 0 issues | 1166 passed, 67.47s | 1166 |")
   - parts.append("| vk | pass | 339 formatted | 154 files, 0 issues | 1209 passed, 65.09s | 1209 |")
43 + parts.append(
44 +     "| tg | pass | 297 formatted | 125 files, 0 issues | 1166 passed, 1 warning, 129.07s | 1166 |"
45 + )
46 + parts.append(
47 +     "| max | pass | 326 formatted | 152 files, 0 issues | 1166 passed, 67.47s | 1166 |"
48 + )
49 + parts.append(
50 +     "| vk | pass | 339 formatted | 154 files, 0 issues | 1209 passed, 65.09s | 1209 |"
51 + )
52 | parts.append("")
53 | parts.append("Блокеров baseline нет.\n")
54 | parts.append("## Тесты\n")
55 | parts.append("Полный разбор: `audit/raw/compare_tests.log`.\n")
   - parts.append("- идентичны во всех трёх: 88 файлов `tests/*.py` (включая conftest/helpers) — кандидаты в общие контракт-тесты ядра;")
56 + parts.append(
57 +     "- идентичны во всех трёх: 88 файлов `tests/*.py` (включая conftest/helpers) — кандидаты в общие контракт-тесты ядра;"
58 + )
59 | parts.append("- общие, но различаются: 63 файла;")
   - parts.append("- не везде: 28 файлов (demo TG, transport MAX/VK, `tests/memory_ui.py` только TG, `test_held_av.py` только MAX).")
60 + parts.append(
61 +     "- не везде: 28 файлов (demo TG, transport MAX/VK, `tests/memory_ui.py` только TG, `test_held_av.py` только MAX)."
62 + )
63 | parts.append("")
   - parts.append("Транспортные тесты: `test_telegram_*`, `test_max_*`, `test_vk_*`, `test_poll_marker.py`, `test_fsm_storage.py` (различаются), `test_max_client.py` (есть в MAX и VK — общее имя при разном транспорте).")
64 + parts.append(
65 +     "Транспортные тесты: `test_telegram_*`, `test_max_*`, `test_vk_*`, `test_poll_marker.py`, `test_fsm_storage.py` (различаются), `test_max_client.py` (есть в MAX и VK — общее имя при разном транспорте)."
66 + )
67 | parts.append("")
   |

unformatted: File would be reformatted
   --> audit\raw\write_divergence.py:13:29
    |
12  | R = {
    -     "app/bot/__init__.py": ("max", "MAX/VK add python_version fail-fast; TG docstring still Telegram", "low"),
    -     "app/bot/__main__.py": ("max", "MAX/VK call ensure_supported_python before main", "low"),
    -     "app/bot/handlers/photo.py": ("max", "MAX accepts every image in a message as album frames; TG takes last photo size", "med"),
    -     "app/bot/screens/topics.py": ("max", "TG button text 'Готово' vs MAX/VK '🟢Готово' — UI chrome", "low"),
    -     "app/infra/circuit_breaker.py": ("max", "MAX/VK dropped unused circuit() decorator; TG still has it", "low"),
    -     "app/infra/cost_tracker.py": ("merge-needed", "TG has demo billing keys/TTL; MAX/VK always track user spend", "high"),
    -     "app/infra/health_server.py": ("max", "MAX/VK use aiohttp AppKey; TG still uses string key (pytest warning)", "low"),
    -     "app/infra/job_queue.py": ("merge-needed", "TG maps memory queue failures to 'памяти'; MAX/VK collapsed that branch", "med"),
    -     "app/infra/rate_limiter.py": ("max", "TG demo-tier limits; MAX/VK removed demo branch", "med"),
    -     "app/infra/worker.py": ("max", "MAX/VK add arq health_check_interval=30; TG still requires demo_pass config", "med"),
13  +     "app/bot/__init__.py": (
14  +         "max",
15  +         "MAX/VK add python_version fail-fast; TG docstring still Telegram",
16  +         "low",
17  +     ),
18  +     "app/bot/__main__.py": (
19  +         "max",
20  +         "MAX/VK call ensure_supported_python before main",
21  +         "low",
22  +     ),
23  +     "app/bot/handlers/photo.py": (
24  +         "max",
25  +         "MAX accepts every image in a message as album frames; TG takes last photo size",
26  +         "med",
27  +     ),
28  +     "app/bot/screens/topics.py": (
29  +         "max",
30  +         "TG button text 'Готово' vs MAX/VK '🟢Готово' — UI chrome",
31  +         "low",
32  +     ),
33  +     "app/infra/circuit_breaker.py": (
34  +         "max",
35  +         "MAX/VK dropped unused circuit() decorator; TG still has it",
36  +         "low",
37  +     ),
38  +     "app/infra/cost_tracker.py": (
39  +         "merge-needed",
40  +         "TG has demo billing keys/TTL; MAX/VK always track user spend",
41  +         "high",
42  +     ),
43  +     "app/infra/health_server.py": (
44  +         "max",
45  +         "MAX/VK use aiohttp AppKey; TG still uses string key (pytest warning)",
46  +         "low",
47  +     ),
48  +     "app/infra/job_queue.py": (
49  +         "merge-needed",
50  +         "TG maps memory queue failures to 'памяти'; MAX/VK collapsed that branch",
51  +         "med",
52  +     ),
53  +     "app/infra/rate_limiter.py": (
54  +         "max",
55  +         "TG demo-tier limits; MAX/VK removed demo branch",
56  +         "med",
57  +     ),
58  +     "app/infra/worker.py": (
59  +         "max",
60  +         "MAX/VK add arq health_check_interval=30; TG still requires demo_pass config",
61  +         "med",
62  +     ),
63  |     "app/llm/assist_ai.py": ("max", "comment only: ассистента vs персоны", "low"),
    -     "app/llm/chat_runtime.py": ("max", "MAX/VK split payload/delta/billing out of chat_runtime", "med"),
    -     "app/llm/context.py": ("tg", "TG still exports CONTEXT_SAFETY_MARGIN_PCT and RESPONSE_RESERVE_TOKENS=4096", "low"),
    -     "app/llm/image_ops.py": ("max", "MAX/VK split scope/sizing/tool; TG monolith + demo-unrelated image path", "med"),
    -     "app/llm/media_api.py": ("max", "MAX/VK split media_types/cdn/video_api/audio_api; TG 1792 LOC remains", "med"),
64  +     "app/llm/chat_runtime.py": (
65  +         "max",
66  +         "MAX/VK split payload/delta/billing out of chat_runtime",
67  +         "med",
68  +     ),
69  +     "app/llm/context.py": (
70  +         "tg",
71  +         "TG still exports CONTEXT_SAFETY_MARGIN_PCT and RESPONSE_RESERVE_TOKENS=4096",
72  +         "low",
73  +     ),
74  +     "app/llm/image_ops.py": (
75  +         "max",
76  +         "MAX/VK split scope/sizing/tool; TG monolith + demo-unrelated image path",
77  +         "med",
78  +     ),
79  +     "app/llm/media_api.py": (
80  +         "max",
81  +         "MAX/VK split media_types/cdn/video_api/audio_api; TG 1792 LOC remains",
82  +         "med",
83  +     ),
84  |     "app/llm/openweather.py": ("max", "TG keeps unused WeatherCondition model", "low"),
    -     "app/llm/polza_media.py": ("max", "MAX/VK split FLARE vs FLUX aspect catalogs; TG older combined table", "med"),
85  +     "app/llm/polza_media.py": (
86  +         "max",
87  +         "MAX/VK split FLARE vs FLUX aspect catalogs; TG older combined table",
88  +         "med",
89  +     ),
90  |     "app/llm/search_tool.py": ("max", "comment/docstring only", "low"),
    -     "app/llm/tooling.py": ("max", "TG filters tools through demo_pass; MAX/VK expose full registry", "med"),
    -     "app/llm/transport.py": ("max", "MAX/VK document httpx timeout=None pitfall; TG keeps local 429 constants", "low"),
    -     "app/media/upload_server.py": ("max", "MAX/VK XHR upload page, 1MiB chunks, CORS origin helper; TG fetch+PUT fallback", "high"),
91  +     "app/llm/tooling.py": (
92  +         "max",
93  +         "TG filters tools through demo_pass; MAX/VK expose full registry",
94  +         "med",
95  +     ),
96  +     "app/llm/transport.py": (
97  +         "max",
98  +         "MAX/VK document httpx timeout=None pitfall; TG keeps local 429 constants",
99  +         "low",
100 +     ),
101 +     "app/media/upload_server.py": (
102 +         "max",
103 +         "MAX/VK XHR upload page, 1MiB chunks, CORS origin helper; TG fetch+PUT fallback",
104 +         "high",
105 +     ),
106 |     "app/memory/extract_jobs.py": ("max", "TG skips extract for demo users", "med"),
    -     "app/memory/extractor.py": ("merge-needed", "TG has chat 'Запомни:' parser; MAX/VK renamed helpers and dropped demo guard", "high"),
    -     "app/memory/file_facts.py": ("max", "MAX/VK background file-facts when queue absent; TG waits inline", "med"),
107 +     "app/memory/extractor.py": (
108 +         "merge-needed",
109 +         "TG has chat 'Запомни:' parser; MAX/VK renamed helpers and dropped demo guard",
110 +         "high",
111 +     ),
112 +     "app/memory/file_facts.py": (
113 +         "max",
114 +         "MAX/VK background file-facts when queue absent; TG waits inline",
115 +         "med",
116 +     ),
117 |     "app/memory/ingest.py": ("max", "TG rejects ingest for demo users", "med"),
    -     "app/memory/retrieve.py": ("merge-needed", "TG pins explicit facts + min_cosine 0.35; MAX/VK min_cosine 0.0 without pin", "high"),
118 +     "app/memory/retrieve.py": (
119 +         "merge-needed",
120 +         "TG pins explicit facts + min_cosine 0.35; MAX/VK min_cosine 0.0 without pin",
121 +         "high",
122 +     ),
123 |     "app/memory/save_flow.py": ("max", "TG blocks memory save in demo", "med"),
    -     "app/memory/search_tool.py": ("merge-needed", "TG search_memory also returns remembered facts; MAX/VK files only", "high"),
    -     "app/storage/assistant_presets.py": ("max", "MAX/VK longer icon field and literal emoji presets", "low"),
    -     "app/storage/assistant_storage.py": ("merge-needed", "TG prompt still injects remembered facts across topics; MAX/VK web_search wording", "high"),
    -     "app/storage/persona_icons.py": ("max", "MAX/VK normalize ZWJ emoji and default icon", "low"),
    -     "app/storage/redis_config.py": ("max", "comment only: ассистентов vs персон", "low"),
    -     "app/storage/s3_storage.py": ("max", "MAX/VK CORS ensure/match helpers; TG simpler upload_cors_rule", "med"),
    -     "app/storage/upload_sessions.py": ("max", "prompt_message_ids allow str|int because MAX ids are strings", "low"),
124 +     "app/memory/search_tool.py": (
125 +         "merge-needed",
126 +         "TG search_memory also returns remembered facts; MAX/VK files only",
127 +         "high",
128 +     ),
129 +     "app/storage/assistant_presets.py": (
130 +         "max",
131 +         "MAX/VK longer icon field and literal emoji presets",
132 +         "low",
133 +     ),
134 +     "app/storage/assistant_storage.py": (
135 +         "merge-needed",
136 +         "TG prompt still injects remembered facts across topics; MAX/VK web_search wording",
137 +         "high",
138 +     ),
139 +     "app/storage/persona_icons.py": (
140 +         "max",
141 +         "MAX/VK normalize ZWJ emoji and default icon",
142 +         "low",
143 +     ),
144 +     "app/storage/redis_config.py": (
145 +         "max",
146 +         "comment only: ассистентов vs персон",
147 +         "low",
148 +     ),
149 +     "app/storage/s3_storage.py": (
150 +         "max",
151 +         "MAX/VK CORS ensure/match helpers; TG simpler upload_cors_rule",
152 +         "med",
153 +     ),
154 +     "app/storage/upload_sessions.py": (
155 +         "max",
156 +         "prompt_message_ids allow str|int because MAX ids are strings",
157 +         "low",
158 +     ),
159 |     "bot.py": ("max", "MAX/VK python_version gate", "low"),
160 |     "worker.py": ("max", "MAX/VK python_version gate", "low"),
    -     "app/infra/security.py": ("merge-needed", "VK additionally masks access_token= and vk1. keys", "low"),
    -     "app/memory/embeddings.py": ("vk", "VK longer 429 backoff for embeddings; TG==MAX still short retries", "med"),
    -     "app/bot/constants.py": ("adapter", "re-export hub of platform Bot/Dispatcher/types", "high"),
161 +     "app/infra/security.py": (
162 +         "merge-needed",
163 +         "VK additionally masks access_token= and vk1. keys",
164 +         "low",
165 +     ),
166 +     "app/memory/embeddings.py": (
167 +         "vk",
168 +         "VK longer 429 backoff for embeddings; TG==MAX still short retries",
169 +         "med",
170 +     ),
171 +     "app/bot/constants.py": (
172 +         "adapter",
173 +         "re-export hub of platform Bot/Dispatcher/types",
174 +         "high",
175 +     ),
176 |     "app/bot/file_retry.py": ("adapter", "imports platform RetryAfter/types", "med"),
    -     "app/bot/handlers/assistants.py": ("adapter", "platform keyboards, demo hooks in TG, VK extra screens", "high"),
    -     "app/bot/handlers/chat.py": ("adapter", "text limit copy and platform Message types", "med"),
    -     "app/bot/handlers/commands.py": ("adapter", "help text, demo leftovers, VK menu differences", "high"),
    -     "app/bot/handlers/media.py": ("adapter", "download path and attachment shapes differ", "high"),
    -     "app/bot/handlers/memory.py": ("adapter", "aiogram vs MAX/VK types; TG demo fixtures", "med"),
    -     "app/bot/handlers/memory_files.py": ("adapter", "download helper and TG demo; MAX still names telegram download", "med"),
    -     "app/bot/handlers/presets.py": ("adapter", "TG demo fixtures; small MAX/VK UI diffs", "med"),
    -     "app/bot/handlers/register.py": ("adapter", "handler registration and demo_pass in TG", "med"),
    -     "app/bot/handlers/settings.py": ("adapter", "VK extra settings UI; TG demo", "high"),
    -     "app/bot/handlers/topics.py": ("adapter", "TG demo sandbox; platform callbacks", "med"),
177 +     "app/bot/handlers/assistants.py": (
178 +         "adapter",
179 +         "platform keyboards, demo hooks in TG, VK extra screens",
180 +         "high",
181 +     ),
182 +     "app/bot/handlers/chat.py": (
183 +         "adapter",
184 +         "text limit copy and platform Message types",
185 +         "med",
186 +     ),
187 +     "app/bot/handlers/commands.py": (
188 +         "adapter",
189 +         "help text, demo leftovers, VK menu differences",
190 +         "high",
191 +     ),
192 +     "app/bot/handlers/media.py": (
193 +         "adapter",
194 +         "download path and attachment shapes differ",
195 +         "high",
196 +     ),
197 +     "app/bot/handlers/memory.py": (
198 +         "adapter",
199 +         "aiogram vs MAX/VK types; TG demo fixtures",
200 +         "med",
201 +     ),
202 +     "app/bot/handlers/memory_files.py": (
203 +         "adapter",
204 +         "download helper and TG demo; MAX still names telegram download",
205 +         "med",
206 +     ),
207 +     "app/bot/handlers/presets.py": (
208 +         "adapter",
209 +         "TG demo fixtures; small MAX/VK UI diffs",
210 +         "med",
211 +     ),
212 +     "app/bot/handlers/register.py": (
213 +         "adapter",
214 +         "handler registration and demo_pass in TG",
215 +         "med",
216 +     ),
217 +     "app/bot/handlers/settings.py": (
218 +         "adapter",
219 +         "VK extra settings UI; TG demo",
220 +         "high",
221 +     ),
222 +     "app/bot/handlers/topics.py": (
223 +         "adapter",
224 +         "TG demo sandbox; platform callbacks",
225 +         "med",
226 +     ),
227 |     "app/bot/image_retry.py": ("adapter", "platform exception types", "med"),
228 |     "app/bot/main.py": ("adapter", "polling/webhook wiring per platform", "high"),
    -     "app/bot/middleware.py": ("adapter", "TG DemoLimitMiddleware; MAX/VK allowlist only", "high"),
229 +     "app/bot/middleware.py": (
230 +         "adapter",
231 +         "TG DemoLimitMiddleware; MAX/VK allowlist only",
232 +         "high",
233 +     ),
234 |     "app/bot/models.py": ("adapter", "clip helpers and platform text limits", "med"),
    -     "app/bot/photo_flow.py": ("adapter", "RetryAfter class and leftover telegram log names", "med"),
    -     "app/bot/runtime.py": ("merge-needed", "TG 3755 LOC god-module; MAX/VK re-export hub after split", "high"),
235 +     "app/bot/photo_flow.py": (
236 +         "adapter",
237 +         "RetryAfter class and leftover telegram log names",
238 +         "med",
239 +     ),
240 +     "app/bot/runtime.py": (
241 +         "merge-needed",
242 +         "TG 3755 LOC god-module; MAX/VK re-export hub after split",
243 +         "high",
244 +     ),
245 |     "app/bot/screens/__init__.py": ("adapter", "TG still exports demo screens", "low"),
--------------------------------------------------------------------------------
249 |     "app/bot/screens/presets.py": ("adapter", "text helpers differ by platform", "low"),
    -     "app/bot/screens/settings.py": ("adapter", "VK settings layout diverged strongly", "high"),
    -     "app/bot/states.py": ("adapter", "FSM import path aiogram vs app.max/app.vk", "low"),
250 +     "app/bot/screens/settings.py": (
251 +         "adapter",
252 +         "VK settings layout diverged strongly",
253 +         "high",
254 +     ),
255 +     "app/bot/states.py": (
256 +         "adapter",
257 +         "FSM import path aiogram vs app.max/app.vk",
258 +         "low",
259 +     ),
260 |     "app/bot/video_retry.py": ("adapter", "platform exception types", "med"),
261 |     "app/infra/access.py": ("adapter", "TELEGRAM_/MAX_/VK_ALLOWED_USER_IDS", "low"),
    -     "app/infra/metrics.py": ("merge-needed", "TG demo counters; VK adds vk_flood_retries", "med"),
    -     "app/infra/settings.py": ("adapter", "platform token/webhook/allowlist properties", "high"),
    -     "app/llm/vision.py": ("merge-needed", "TG aiogram download; MAX URL download still named telegram; VK download moved to upload_flow", "high"),
    -     "app/media/media_tools.py": ("merge-needed", "MAX file_id on UserMedia; VK remember_recent_media; TG neither", "high"),
    -     "app/media/media_utils.py": ("merge-needed", "TG has fit_image_size_to_ratio and 14MiB STT chunks; MAX 15MiB; VK extra helpers", "med"),
    -     "app/memory/save_offer.py": ("adapter", "keyboard types: aiogram vs app.max vs injected factory in VK", "med"),
    -     "app/bot/chat_turn.py": ("adapter", "MAX held_av carry; VK recent media + stream interval helper", "high"),
262 +     "app/infra/metrics.py": (
263 +         "merge-needed",
264 +         "TG demo counters; VK adds vk_flood_retries",
265 +         "med",
266 +     ),
267 +     "app/infra/settings.py": (
268 +         "adapter",
269 +         "platform token/webhook/allowlist properties",
270 +         "high",
271 +     ),
272 +     "app/llm/vision.py": (
273 +         "merge-needed",
274 +         "TG aiogram download; MAX URL download still named telegram; VK download moved to upload_flow",
275 +         "high",
276 +     ),
277 +     "app/media/media_tools.py": (
278 +         "merge-needed",
279 +         "MAX file_id on UserMedia; VK remember_recent_media; TG neither",
280 +         "high",
281 +     ),
282 +     "app/media/media_utils.py": (
283 +         "merge-needed",
284 +         "TG has fit_image_size_to_ratio and 14MiB STT chunks; MAX 15MiB; VK extra helpers",
285 +         "med",
286 +     ),
287 +     "app/memory/save_offer.py": (
288 +         "adapter",
289 +         "keyboard types: aiogram vs app.max vs injected factory in VK",
290 +         "med",
291 +     ),
292 +     "app/bot/chat_turn.py": (
293 +         "adapter",
294 +         "MAX held_av carry; VK recent media + stream interval helper",
295 +         "high",
296 +     ),
297 |     "app/bot/nav_screens.py": ("adapter", "small MAX/VK UI differences", "low"),
    -     "app/bot/outbound_media.py": ("adapter", "send photo/video path per platform", "high"),
298 +     "app/bot/outbound_media.py": (
299 +         "adapter",
300 +         "send photo/video path per platform",
301 +         "high",
302 +     ),
303 |     "app/bot/persona_header.py": ("adapter", "header/menu chrome per platform", "med"),
304 |     "app/bot/selection_notice.py": ("adapter", "notice delivery per platform", "low"),
    -     "app/bot/text_delivery.py": ("adapter", "MAX leftover UTF-16/4096 comment; VK 4096 edit ceiling", "high"),
    -     "app/bot/transcript_delivery.py": ("adapter", "delivery limits per platform", "med"),
    -     "app/bot/ui_chrome.py": ("adapter", "chrome cleanup and keyboards per platform", "high"),
    -     "app/bot/upload_flow.py": ("adapter", "download_attachment lives here on VK; MAX URL download", "high"),
305 +     "app/bot/text_delivery.py": (
306 +         "adapter",
307 +         "MAX leftover UTF-16/4096 comment; VK 4096 edit ceiling",
308 +         "high",
309 +     ),
310 +     "app/bot/transcript_delivery.py": (
311 +         "adapter",
312 +         "delivery limits per platform",
313 +         "med",
314 +     ),
315 +     "app/bot/ui_chrome.py": (
316 +         "adapter",
317 +         "chrome cleanup and keyboards per platform",
318 +         "high",
319 +     ),
320 +     "app/bot/upload_flow.py": (
321 +         "adapter",
322 +         "download_attachment lives here on VK; MAX URL download",
323 +         "high",
324 +     ),
325 |     "app/bot/vision_turn.py": ("adapter", "vision turn wiring per platform", "med"),
    -     "app/bot/history_prep.py": ("max", "split from TG runtime; identical MAX/VK", "low"),
326 +     "app/bot/history_prep.py": (
327 +         "max",
328 +         "split from TG runtime; identical MAX/VK",
329 +         "low",
330 +     ),
331 |     "app/llm/audio_api.py": ("max", "split from TG media_api", "low"),
--------------------------------------------------------------------------------
336 |     "app/llm/image_sizing.py": ("max", "split from TG image_ops", "low"),
    -     "app/llm/image_tool.py": ("max", "split from TG image_ops; still imports app.bot.image_retry", "med"),
337 +     "app/llm/image_tool.py": (
338 +         "max",
339 +         "split from TG image_ops; still imports app.bot.image_retry",
340 +         "med",
341 +     ),
342 |     "app/llm/media_call.py": ("max", "split from TG media_api", "low"),
--------------------------------------------------------------------------------
383 |             missing.append(path)
    -         if rationale.startswith("platform") or "transport" in rationale or canonical == "adapter":
384 +         if (
385 +             rationale.startswith("platform")
386 +             or "transport" in rationale
387 +             or canonical == "adapter"
388 +         ):
389 |             if canonical != "adapter" and (
    -                 path.startswith("app/bot/") or path.startswith("app/max/") or path.startswith("app/vk/")
390 +                 path.startswith("app/bot/")
391 +                 or path.startswith("app/max/")
392 +                 or path.startswith("app/vk/")
393 |             ):
    |

unformatted: File would be reformatted
  --> audit\raw\write_inventory.py:39:8
   |
38 |         return "orchestration" if path == "bot.py" else "infra"
   -     if path.startswith("app/max/") or path.startswith("app/vk/") or path in TRANSPORT_BOT:
39 +     if (
40 +         path.startswith("app/max/")
41 +         or path.startswith("app/vk/")
42 +         or path in TRANSPORT_BOT
43 +     ):
44 |         return "transport"
--------------------------------------------------------------------------------
56 |         return "infra"
   -     if path.startswith("app/bot/handlers/") or path.startswith("app/bot/screens/") or path in BOT_UI:
57 +     if (
58 +         path.startswith("app/bot/handlers/")
59 +         or path.startswith("app/bot/screens/")
60 +         or path in BOT_UI
61 +     ):
62 |         return "bot-ui"
   |

11 files would be reformatted, 345 files already formatted
```

#### max mypy

```
Success: no issues found in 152 source files
```

#### max pytest

```
........................................................................ [  6%]
........................................................................ [ 12%]
........................................................................ [ 18%]
........................................................................ [ 24%]
........................................................................ [ 30%]
........................................................................ [ 37%]
........................................................................ [ 43%]
........................................................................ [ 49%]
........................................................................ [ 55%]
........................................................................ [ 61%]
........................................................................ [ 67%]
........................................................................ [ 74%]
........................................................................ [ 80%]
........................................................................ [ 86%]
........................................................................ [ 92%]
........................................................................ [ 98%]
..............                                                           [100%]
1166 passed in 68.13s (0:01:08)
```

#### tg ruff_check

```
All checks passed!
```

#### tg ruff_format

```
297 files already formatted
```

#### tg mypy

```
Success: no issues found in 125 source files
```

#### tg pytest

```
........................................................................ [  6%]
........................................................................ [ 12%]
........................................................................ [ 18%]
........................................................................ [ 24%]
........................................................................ [ 30%]
........................................................................ [ 37%]
........................................................................ [ 43%]
........................................................................ [ 49%]
........................................................................ [ 55%]
........................................................................ [ 61%]
........................................................................ [ 67%]
........................................................................ [ 74%]
........................................................................ [ 80%]
........................................................................ [ 86%]
........................................................................ [ 92%]
........................................................................ [ 98%]
..............                                                           [100%]
============================== warnings summary ===============================
tests/test_health_server.py::test_ready_reuses_provider_probe_within_ttl
  C:\Users\Олег\audit-workspace\tg\app\infra\health_server.py:135: NotAppKeyWarning: It is recommended to use web.AppKey instances for keys.
  https://docs.aiohttp.org/en/stable/web_advanced.html#application-s-config
    app["upload_enabled"] = False

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
1166 passed, 1 warning in 65.29s (0:01:05)
```

#### vk ruff_check

```
All checks passed!
```

#### vk ruff_format

```
339 files already formatted
```

#### vk mypy

```
Success: no issues found in 154 source files
```

#### vk pytest

```
........................................................................ [  5%]
........................................................................ [ 11%]
........................................................................ [ 17%]
........................................................................ [ 23%]
........................................................................ [ 29%]
........................................................................ [ 35%]
........................................................................ [ 41%]
........................................................................ [ 47%]
........................................................................ [ 53%]
........................................................................ [ 59%]
........................................................................ [ 65%]
........................................................................ [ 71%]
........................................................................ [ 77%]
........................................................................ [ 83%]
........................................................................ [ 89%]
........................................................................ [ 95%]
.........................................................                [100%]
1209 passed in 57.86s
```


## Прогоны ПОСЛЕ

Полный вывод лежит также в `audit/raw/wave1_after/utf8/`.

#### max ruff_check

```
All checks passed!
```

#### max ruff_format

```
326 files already formatted
```

#### max mypy

```
Success: no issues found in 152 source files
```

#### max pytest

```
........................................................................ [  6%]
........................................................................ [ 12%]
........................................................................ [ 18%]
........................................................................ [ 24%]
........................................................................ [ 30%]
........................................................................ [ 37%]
........................................................................ [ 43%]
........................................................................ [ 49%]
........................................................................ [ 55%]
........................................................................ [ 61%]
........................................................................ [ 67%]
........................................................................ [ 74%]
........................................................................ [ 80%]
........................................................................ [ 86%]
........................................................................ [ 92%]
........................................................................ [ 98%]
..............                                                           [100%]
1166 passed in 64.81s (0:01:04)
```

#### tg ruff_check

```
All checks passed!
```

#### tg ruff_format

```
297 files already formatted
```

#### tg mypy

```
Success: no issues found in 125 source files
```

#### tg pytest

```
........................................................................ [  6%]
........................................................................ [ 12%]
........................................................................ [ 18%]
........................................................................ [ 24%]
........................................................................ [ 30%]
........................................................................ [ 37%]
........................................................................ [ 43%]
........................................................................ [ 49%]
........................................................................ [ 55%]
........................................................................ [ 61%]
........................................................................ [ 67%]
........................................................................ [ 74%]
........................................................................ [ 80%]
........................................................................ [ 86%]
........................................................................ [ 92%]
........................................................................ [ 98%]
..............                                                           [100%]
============================== warnings summary ===============================
tests/test_health_server.py::test_ready_reuses_provider_probe_within_ttl
  C:\Users\Олег\audit-workspace\tg\app\infra\health_server.py:135: NotAppKeyWarning: It is recommended to use web.AppKey instances for keys.
  https://docs.aiohttp.org/en/stable/web_advanced.html#application-s-config
    app["upload_enabled"] = False

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
1166 passed, 1 warning in 56.31s
```

#### vk ruff_check

```
All checks passed!
```

#### vk ruff_format

```
339 files already formatted
```

#### vk mypy

```
Success: no issues found in 154 source files
```

#### vk pytest

```
........................................................................ [  5%]
........................................................................ [ 11%]
........................................................................ [ 17%]
........................................................................ [ 23%]
........................................................................ [ 29%]
........................................................................ [ 35%]
........................................................................ [ 41%]
........................................................................ [ 47%]
........................................................................ [ 53%]
........................................................................ [ 59%]
........................................................................ [ 65%]
........................................................................ [ 71%]
........................................................................ [ 77%]
........................................................................ [ 83%]
........................................................................ [ 89%]
........................................................................ [ 95%]
.........................................................                [100%]
1209 passed in 58.50s
```

