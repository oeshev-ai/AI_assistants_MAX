# WAVE 1.1 REPORT: закрыть блокеры волны 1

Новые модули не переносились. `settings` / `metrics` / `access` не менялись. Волна 2 не начиналась.

## Пакет

| | |
|---|---|
| Репозиторий | `oeshev-ai/assistant-core` |
| Видимость | private |
| LICENSE | нет |
| Теги | нет |
| SHA | `3cd604574086f49134ef133dc51caeebc690926b` |
| Pin | `assistant-core @ git+ssh://git@github.com/oeshev-ai/assistant-core.git@3cd604574086f49134ef133dc51caeebc690926b` |

Приложения:

| Приложение | Ветка | HEAD | PR |
|---|---|---|---|
| MAX `D:\AI_assistants_MAX` | `audit/core-extraction` | `5456659ae2ec71242198d66e83b2e387bfcbb85b` | https://github.com/oeshev-ai/AI_assistants_MAX/pull/2 |
| TG `C:\Users\Олег\audit-workspace\tg` | `wave1.1` | `5ac6847bb91fb0c66484d8a1e9dcaa89062ff479` | https://github.com/oeshev-ai/AI_assistants/pull/25 |
| VK `C:\Users\Олег\audit-workspace\vk` | `wave1.1` | `79daeb3d5645134c6f1a638f4555bf1a6d659162` | https://github.com/oeshev-ai/AI_assistants_VK/pull/1 |

В `main` TG/VK не пушили: push в `main` запускает Deploy.

## 1. Зависимость, lock, Docker

Во всех трёх приложениях pin стоит в `requirements.in` и `requirements-prod.in`. Lock пересобран `pip-compile`. В hashed lock git URL без хешей: pip в режиме хешей такие URL не проверяет. Поэтому `scripts/install_locked.py` ставит hashed lock без `assistant-core`, затем сам pin SHA через `--no-deps`.

Доступ к приватному репо: read-only deploy key `assistant-core`. В GitHub Actions секрет `ASSISTANT_CORE_DEPLOY_KEY`. Docker-сборка берёт BuildKit secret `assistant_core_deploy_key`. Ключ в слой образа не копируется. Локально путь задаёт `ASSISTANT_CORE_DEPLOY_KEY_FILE`. Описание: `docs/DEPLOY.md`.

Фрагмент `requirements-prod.in` (одинаковый pin во всех трёх):

```text
assistant-core @ git+ssh://git@github.com/oeshev-ai/assistant-core.git@3cd604574086f49134ef133dc51caeebc690926b
```

`requirements.in` дополнительно содержит `import-linter>=2.0`.

Фрагмент `Dockerfile` builder:

```text
COPY scripts/install_locked.py .
RUN --mount=type=secret,id=assistant_core_deploy_key \
    ... ssh deploy key ...
    python install_locked.py requirements-prod.txt
```

CI приложений: checkout, ssh-agent, `install_locked.py`, `pip-compile --check`, ruff, mypy, pytest, leak ratchet, prod install smoke, `docker build --secret`, entrypoint smoke.

## 2. Миграции

Канон SQL — пакет. В каждом приложении `tests/test_migrations_parity.py` сравнивает байты `assistant_core.memory/migrations/*.sql` и `app/memory/migrations/*.sql` и отвергает CR.

`migrate.py` пишет в `schema_migrations` только `version`. Checksum файла не хранится, поэтому отдельный тест LF/CRLF-инвариантности checksum не нужен.

`.gitattributes`:

- пакет, MAX: `*.sql text eol=lf`, `*.py text eol=lf`
- VK: то же плюс уже бывший `*.sh text eol=lf`
- TG: после boot-smoke добавлен `*.sh text eol=lf`. Без этого Windows checkout клал CRLF в `docker-entrypoint.sh`, контейнер падал с `set: Illegal option`.

SQL пакета приведены к LF. Parity-тест после этого зелёный.

## 3. Тесты ядра

В `assistant-core/tests` скопированы 36 platform-free файлов. Assertions не менялись. Разрешённые правки: пути импорта на `assistant_core.*`; тесты миграций читают packaged SQL.

В приложениях исходные 36 файлов оставлены: они проверяют shim.

CI ядра не может импортировать 30 из 36 копий: они всё ещё тянут неперенесённые модули приложения (`settings`, `metrics`, `cost_tracker` и соседние). Эти 30 файлов лежат в `tests/`, перечислены в `tests/conftest.py` `collect_ignore` и в ruff `extend-exclude`. Собираются и гоняются:

- `test_db_url.py`
- `test_logging_setup.py`
- `test_memory_chunking.py`
- `test_memory_migrate.py`
- `test_memory_migration_0003.py`
- `test_memory_migration_0004.py`

Плюс целевые тесты покрытия: `test_parse.py`, `test_errors.py`, `test_video_settings_core.py`, `test_migrations_packaged.py`, `test_smoke_imports.py` и соседние уже лежавшие в ядре.

Прогон CI ядра: **56 passed**. Coverage `assistant_core` **87%**. Gate:

```text
OK assistant_core/memory/parse.py 91.5%
OK assistant_core/memory/chunking.py 81.4%
OK assistant_core/llm/errors.py 100.0%
OK assistant_core/llm/video_settings.py 98.2%
```

term-missing по целевым модулям:

```text
src/assistant_core/llm/errors.py               50      0   100%
src/assistant_core/llm/video_settings.py      111      2    98%   158, 163
src/assistant_core/memory/chunking.py          97     18    81%   32, 34, 50, 54, 68, 71-72, 75-81, 83, 92, 119-120, 135
src/assistant_core/memory/parse.py            118     10    92%   107-108, 120-121, 148-149, 160-161, 184-185
TOTAL                                         588     75    87%
```

Модули с нулевым покрытием в том же отчёте: `redis_url.py`, `file_errors.py`, `turn_budget.py`. Их нет в gate волны 1.1.

## 4. Ratchet протечек

В каждом приложении: `lint-imports` + `scripts/check_leak_ratchet.py`. Верхняя граница AST-рёбер product→platform: TG 8, MAX 6, VK 4. Больше — exit 1.

Проверка на MAX: в `app/infra/redis_url.py` временно добавлен `from app.bot.models import _fit_screen`. `lint-imports` стал BROKEN, счётчик 7 > 6. Правка откатена, снова KEPT и 6.

На CI TG первая зелёная попытка упала на unmatched ignore `aiogram.types`: import-linter пишет внешний импорт как `aiogram`. Ignore поправлены на `app.llm.vision -> aiogram` и `app.memory.save_offer -> aiogram`. Счётчик AST по-прежнему 8.

## 5. Boot-smoke

Команда MAX:

```text
ASSISTANT_CORE_DEPLOY_KEY_FILE=C:/Users/Олег/audit-workspace/keys/assistant_core_deploy
ARQ_ENABLED=1
docker compose --profile memory --profile arq up -d --build
```

Образ собрался, стек поднялся: bot, worker, redis, redis-queue, postgres.

### MAX

`GET /live` → 200 `{"status":"alive",...}`. Бот healthy, лог `assistant_ready`.

На момент волны 1.1 `GET /ready` был 503: ProxyAPI тогда не отвечал. Повтор GATE: ProxyAPI доступен, `GET /ready` → 200:

```text
{"status":"healthy","components":{"redis":"ok","proxy_api":"ok","providers":{"proxyapi":"ok","polza":"ok"},"large_upload":"ok"}}
```

`https://api.proxyapi.ru/v1/models` с хоста отвечает 200.

Текстовый ход: входящее MAX-сообщение с пользовательского клиента в этом прогоне не приходило. Ход прогнан внутри контейнера бота: handlers, allowlist, память, Polza `deepseek/deepseek-v4.1-flash-1017`, ответ ушёл в диалог через `POST /messages?user_id=…`. Модель ответила `ок`, лог `message_answered`, `finish_reason=stop`, 2 символа. Пользовательский и chat id в отчёт не пишутся.

arq на волне 1.1: `transcribe_audio_task` воркер взял дважды. Polza STT вернул HTTP 503, fallback на ProxyAPI оборвался сетью. Повтор GATE: тот же 503, `fallback_reason=http_5xx`, ProxyAPI расшифровал 27 символов. Лог: `audit/gate_transcribe.log`. Затем `ingest_file_task`:

```text
ingest_enqueued 66682594438b4d3f8d46c0d0757493e4
memory_ingest_ready  chunks=1
ingest_file_task ● {'status': 'ready'}
ingest_status ready
ingest_chunks 1
ingest_task_ok
```

Worker process: `worker_started`. Compose health воркера unhealthy: `arq worker.WorkerSettings --check` обходит `docker-entrypoint.sh`, `MEMORY_DB_URL` не собирается. Сам процесс воркера задачи исполняет.

Фрагмент стартового лога бота:

```text
health_server_started  port=8085
assistant_ready  tools=16  metrics_port=8084  health_port=8085
```

На волне 1.1 в логе было `health_proxy_failed`. На повторе GATE ProxyAPI доступен.

### TG

Доступ к `.env` был: файл скопирован в клон, в git не попал. Образ `ai-assistans-tg:wave11` собрался. Первый старт упал на CRLF в `docker-entrypoint.sh`; после LF контейнер дошёл до `assistant_ready` и `/live` 200, `/ready` 503 с той же ошибкой ProxyAPI.

Дальше Telegram ответил `Unauthorized`, polling остановился, контейнер бота ушёл в restart. Токен из `D:\COURSE\AI_assistans\.env` этот прогон не принял. Текстовый ход и отдельный arq-прогон в TG не делались.

Повтор GATE: токен из `D:\AI_assistants\.env` принят (`getMe` 200), бот polling, `GET /ready` → 200, proxy_api=ok, polza=ok. Клиентский текстовый ход в GATE не пришёл.

### VK

Доступ к `.env` был: файл скопирован в клон, в git не попал. Образ `ai-assistans-vk:wave11` собрался. Бот healthy. `GET /live` → 200. На волне 1.1 `GET /ready` был 503 из-за ProxyAPI. Повтор GATE: `GET /ready` → 200, proxy_api=ok, polza=ok. Лог: `assistant_ready`, процесс `python -m app.bot`. Текстовый ход VK в этом кратком прогоне не гонялся.

## 6. Причёсывание

Каталог `audit/` из репозитория MAX не выносился. Exclude явный:

- `pyproject.toml`: `extend-exclude = ["audit"]`
- `.dockerignore`: `audit`

`audit/baseline.md` поправлен: прогон в клоне без `audit/` был зелёным; в `D:\AI_assistants_MAX` тот же «до» `ruff check .` был красным из-за `audit/*.py`.

## CI

| Репо | Run | Итог |
|---|---|---|
| assistant-core | https://github.com/oeshev-ai/assistant-core/actions/runs/52091609152 | success, 30s |
| MAX | https://github.com/oeshev-ai/AI_assistants_MAX/actions/runs/52093668931 | success |
| TG | https://github.com/oeshev-ai/AI_assistants/actions/runs/52096048916 | success |
| VK | https://github.com/oeshev-ai/AI_assistants_VK/actions/runs/52093682765 | success |

Локальный pytest приёмкой не считался.

## Приёмка

| Критерий | Факт |
|---|---|
| CI зелёный в трёх приложениях и в ядре | да |
| Docker-образ собирается и стартует | MAX да; VK да; TG стартует после LF entrypoint, затем Unauthorized на токене |
| Boot-smoke MAX | `/live` 200; текстовый ход с ответом модели; ingest ready. На волне 1.1 `/ready` был 503; повтор GATE при живом ProxyAPI: `/ready` 200 |
| parity-тест миграций | есть в трёх приложениях |
| Ratchet | граница зафиксирована; намеренная протечка на MAX дала BROKEN, откат вернул KEPT |

## Долг

1. 30 из 36 скопированных тестов ядра не собираются, пока волна не перенесёт модули, которые они импортируют. Файлы лежат в `assistant-core/tests`, CI их не гоняет.
2. На волне 1.1 `/ready` был 503, потому что ProxyAPI тогда не отвечал. На GATE ProxyAPI доступен, MAX, VK и TG `/ready` 200.
3. Healthcheck воркера на волне 1.1 вызывал `arq --check` без entrypoint. На GATE compose вызывает healthcheck через `docker-entrypoint.sh`.
4. TG boot-smoke на волне 1.1 оборвался на `TelegramUnauthorizedError` с токеном `D:\COURSE\AI_assistans\.env`. На GATE токен из `D:\AI_assistants\.env` принят.
5. `audit/` остаётся в репозитории MAX; ruff и Docker его исключают, git хранит 153 tracked файла.
6. Протечки product→platform не расшиты: TG 8, MAX 6, VK 4. Ratchet только запрещает рост.
7. Shim-копии модулей и SQL в приложениях остаются рядом с пакетом.
8. `pip` не хеширует git pin; установка идёт через `install_locked.py`.

Стоп. Волна 2 не начата.
