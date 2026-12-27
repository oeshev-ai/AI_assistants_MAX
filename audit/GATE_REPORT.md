# GATE REPORT: перед волной 2

Новые модули не переносились. Волна 2 не начиналась.

## Пакет и main

| | |
|---|---|
| assistant-core | `9670b12b636b70789cc4549200495d06b750cacf` |
| MAX `main` | `32d4488f91ba4ab0e6cff0720543b2cf1116ec8d` |
| TG `main` | `6a3d8dc5fc7578f9bc7e62397018276e86777ddf` |
| VK `main` | `33b078cb53968967b5cb2af21f05c2805fe034a9` |

Pin во всех трёх приложениях:

```text
assistant-core @ git+ssh://git@github.com/oeshev-ai/assistant-core.git@9670b12b636b70789cc4549200495d06b750cacf
```

## Чеклист

| Пункт | Доказательство |
|---|---|
| 30 несобираемых тестов лежат в `assistant_core/tests/pending/` вне testpaths | В ядре 30 файлов `tests/pending/test_*.py`. `pyproject.toml`: `testpaths = ["tests"]`, `norecursedirs = ["pending"]`. `collect_ignore` нет. |
| `collect_ignore` и ruff `extend-exclude` для этих файлов сняты; pending линтятся и типизируются | `tests/conftest.py` без `collect_ignore`. ruff `src` включает `tests/pending`. Локально: `ruff check tests/pending` — All checks passed; `mypy tests/pending` — Success, 30 files. CI ядра гоняет оба шага. |
| Манифест `audit/core_tests_pending.csv` | 30 строк: `test`, `blocking_modules`, `wave`. |
| CI promotion: успешный импорт pending → FAIL | `scripts/check_pending_promotion.py` в CI ядра. Текущий прогон: `pending blocked: 30; ready to promote: 0`. |
| Promotion проверен намеренным нарушением и откатом | Временно добавлен `tests/pending/test_gate_promotion_probe.py` (импорт `assistant_core.infra.db_url`). `check_pending_promotion.py` → `PROMOTE`, exit 1. Файл удалён, повтор → exit 0. |
| Покрытие `redis_url.py`, `file_errors.py`, `turn_budget.py` ≥ 90% | CI ядра: `redis_url` 100%, `file_errors` 100%, `turn_budget` 100%. |
| `chunking.py` ≥ 90%, закрыты 75–81, 83, 92 | CI ядра: `chunking.py` 100.0%. |
| Coverage-gate на все 13 перенесённых модулей | `scripts/check_coverage.py`, порог 90%. CI: photo_routing 96.8, db_url 100, logging_setup 100, redis_url 100, errors 100, retry 100, video_settings 98.2, chunking 100, file_errors 100, migrate 98.6, parse 91.5, turn_budget 100, redis_await 100. Pytest ядра: 80 passed. |
| Transcribe / fallback повторён в MAX при живом ProxyAPI | Лог: `audit/gate_transcribe.log`. Polza HTTP 503, `in FALLBACK_CODES: false`, `fallback_reason=http_5xx`, `counts_toward_circuit: true`, breaker closed→closed failures=1, fallback ProxyAPI ok, text_len=27. arq job `e9c787f0a8b6409e9ace8df1a7aeda7c` тот же путь. |
| Сравнение с поведением до волны 1 | `FALLBACK_CODES`, `fallback_reason`, `counts_toward_circuit` совпадают с `main:app/llm/errors.py` до переноса. 503 → `http_5xx` через `status>=500`. Расхождения нет. |
| `/ready` TG и VK при живом ProxyAPI | MAX `:8085/ready` 200, VK `:8086/ready` 200, TG `:8082/ready` 200; `proxy_api=ok`, `polza=ok`. |
| WAVE1_1_REPORT больше не пишет, что ProxyAPI недоступен | `audit/WAVE1_1_REPORT.md`: на волне 1.1 ProxyAPI тогда не отвечал; повтор GATE — доступен, `/ready` 200. |
| TG smoke | Токен из `D:\AI_assistants\.env`: `getMe` 200, бот polling. Клиентский текстовый ход не пришёл (`updates 0`). Итог: **не пройден**. Токен `D:\COURSE\AI_assistans\.env` не использовался; `getMe` 401. Ротация через BotFather не выполнялась. |
| Deploy не на push в `main` | В `main` трёх приложений `deploy.yml`: `workflow_dispatch` и теги `v*`. После merge в `main` workflow Deploy не стартовал. Последние прогоны Deploy — 2026-12-21, `workflow_run`. |
| PR #2 MAX разделён | Extraction: https://github.com/oeshev-ai/AI_assistants_MAX/pull/3 (без `audit/`). Артефакты: https://github.com/oeshev-ai/AI_assistants_MAX/pull/4 (только `audit/`). PR #2 закрыт. |
| Волна 1+1.1 смержена в `main` трёх приложений | MAX #3, TG #26, VK #2. Ветки: `core/wave1-extraction`. |
| assistant-core объявляет runtime deps | `pyproject.toml`: `structlog`, `PyMuPDF`, `python-docx`. |
| CI приложений: deps ядра ⊆ lock | `scripts/check_core_deps.py`. MAX CI: `OK requirements-prod.txt`, `OK requirements.txt`. |
| Leak ratchet: меньше baseline → FAIL | Скрипт падает и при `count < BOUND`. MAX факт 6 = bound 6. |
| Leak ratchet проверен намеренным нарушением | Временно `BOUND = 7` при 6 протечках → `BROKEN: leak count dropped below the frozen bound`, exit 1. `BOUND = 6` возвращён, exit 0. |
| Healthcheck воркера | Отдельные коммиты, в сообщении `Pre-existing, not a transfer regression`. Compose: `docker-entrypoint.sh arq worker.WorkerSettings --check`. После recreate: MAX/TG/VK worker healthy. |
| CI зелёный в 4 репо | core https://github.com/oeshev-ai/assistant-core/actions/runs/52106627778 ; MAX main https://github.com/oeshev-ai/AI_assistants_MAX/actions/runs/52112063940 ; TG main https://github.com/oeshev-ai/AI_assistants/actions/runs/52112070559 ; VK main https://github.com/oeshev-ai/AI_assistants_VK/actions/runs/52112072840 |

## Transcribe

Полный лог решения: `audit/gate_transcribe.log`.

## Приёмка

| Критерий | Факт |
|---|---|
| CI зелёный в 4 репо | да, после merge в `main` |
| Promotion-ratchet и leak-ratchet проверены намеренным нарушением | да, оба откатаены |
| Coverage-gate на все 13 модулей | да |
| Transcribe-лог приложен | `audit/gate_transcribe.log` |
| `main` смержен, Deploy не триггерится push | да |
| TG клиентский текстовый ход | не пройден |

Стоп. Волна 2 не начата.
