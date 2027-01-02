# Запуск и деплой

Профиль поставки — лицензированный набор. Состав профилей и tools:
[CAPABILITY_PROFILES.md](CAPABILITY_PROFILES.md). Деплой до `up` проверяет
тот же список `collect_capability_problems`, что и старт: рёбра графа,
секреты, alias и demo×профиль, плюс паритет `ARQ_ENABLED` bot/worker,
затем отказывается до recreate.

> Вынесено из README без изменений. Обзор и быстрый старт — в [README](../README.md).

## Что обязательно в production

Compose сам выставляет `ENVIRONMENT=production`, `REDIS_URL` на сервис `redis`, `REDIS_QUEUE_URL` на `redis-queue` (пароль в percent-encoding), `TRUST_PROXY=1`, health и metrics на `0.0.0.0` внутри контейнера. Наружу порты публикуются только на `127.0.0.1`. Healthcheck бота ходит в `GET /live`. Память контейнеров: Redis состояния 768 МБ, Redis очереди 1280 МБ, бот 1536 МБ, воркер 1024 МБ, Postgres памяти 512 МБ. Сумма потолков 5120 МБ, у каждого `memswap_limit` равен `mem_limit`, свопа нет. Хосту нужно не меньше 6 ГБ RAM: потолки могут заполниться одновременно, плюс ОС и nginx. Postgres входит в сумму, только когда поднят профиль `memory`.

Бот завершается с `SystemExit`, если в production:

- пустой `MAX_ALLOWED_USER_IDS`;
- оба дневных бюджета равны 0;
- нет `REDIS_URL` или Redis не отвечает (FSM, общий клиент бюджетов и лимитов, темы, персоны);
- `MEMORY_ENABLED=1`, а `MEMORY_DB_URL` пустой или без пароля, либо Postgres не открылся;
- `ARQ_ENABLED=1`, а пул очереди не поднялся — в процесс бота задачи не переносятся.


## Запуск

Минимум в `.env` (скопируйте `.env.example`):

```text
MAX_BOT_TOKEN
POLZA_API_KEY
PROXYAPI_API_KEY
```

Для Compose дополнительно:

```text
MAX_ALLOWED_USER_IDS=<id из лога bot_started>
LLM_USER_DAILY_BUDGET_USD=1.5
```

Поднять Redis и бота:

```bash
docker compose up -d --build
```

Проверка: `GET http://127.0.0.1:${HEALTH_PORT:-8082}/live` отвечает, что процесс жив (на VPS обычно `8085`). `GET /ready` и `GET /health` пингуют Redis и провайдеров и отдают 503, если зависимость недоступна. Метрики Prometheus — `http://127.0.0.1:8083/metrics`. Порты меняются через `HEALTH_PORT` и `METRICS_PORT`.

Очередь картинок, TTS и STT (в `.env` ещё `ARQ_ENABLED=1`):

```bash
docker compose --profile arq up -d --build
```

Воркер — `arq worker.WorkerSettings`. Он выполняет `generate_image_task`, `edit_image_task`, `synthesize_speech_task`, `transcribe_audio_task`, `ingest_file_task`, `extract_file_facts_task`. При `MEMORY_ENABLED=1` два cron: раз в час `memory_stale_task` (застрявшие `processing` → interrupted или повторный enqueue) и раз в сутки в `MEMORY_CLEANUP_CRON_HOUR` (UTC) `memory_cleanup_task` (decay/cleanup). Без воркера эти задачи не идут. `MEMORY_DECAY_ENABLED=0` оставляет суточную задачу пустой: явные факты и готовые файлы она не удаляет в любом случае. `ARQ_JOB_TIMEOUT` не может быть меньше `180 + POLZA_TOTAL_WAIT + 30` (создание и опрос картинки), иначе воркер не стартует. По умолчанию таймаут задачи 450 с, одна попытка на задачу, одновременно до `ARQ_MAX_JOBS` (10). Healthcheck compose: `arq worker.WorkerSettings --check` (sentinel в Redis, `health_check_interval=30`).

Снимок Redis (профиль `backup`, файлы в `./backups/redis`, хранятся 7 дней):

```bash
docker compose --profile backup run --rm redis-backup
```


## Деплой

CI на push и pull request в `main`: сверка lock с `.in`, ruff, format, mypy, pytest, установка `requirements-prod.txt`, сборка Docker-образа.

### Общий ресурс: сначала все писатели, потом миграция

Бакет `aiassistantsupload` пишут MAX, TG и VK. Фикс общего состояния
нельзя мигрировать, пока хоть один писатель ещё на старом коде: старый
процесс на старте запишет прежнее состояние обратно.

Порядок обязателен:

1. Выложить новый код на все стеки, которые пишут этот ресурс.
2. Убедиться, что bot и worker каждого стека уже на новом образе.
3. Один раз выполнить миграцию состояния.
4. Перечитать состояние и проверить, что оно держится.

Так закрывали префикс `memory/<platform>/` и CORS ID правил загрузки.
Обратный порядок даёт откат чужой рукой: старый VK снова перепишет
`assist-max-upload`, старый sweep снова увидит чужие ключи `memory/`.

После ручного запуска или пуша тега `v*` workflow Deploy публикует `ghcr.io/oeshev-ai/ai_assistants_max:latest` и тег по SHA проверенного коммита (имя = lower-case `github.repository`). На VPS `docker compose --profile arq pull` сначала скачивает этот SHA (тег только в окружении команды). После успешного pull тот же тег записывается в уже существующий `.env`. Если файла нет, деплой останавливается: пустой `.env` поднял бы стек без токенов и бюджетов. Так на хосте оказывается образ, который прошёл CI, а не плавающий `latest`. Оборванный pull оставляет прежний `APP_IMAGE`. Откат — поставить в `APP_IMAGE` SHA предыдущего зелёного деплоя и снова `compose up`. Второй деплой ждёт, пока первый закончит SSH. `up -d` идёт с профилем `arq`, только если контейнер `worker` уже `running` или `restarting`; иначе поднимаются бот и Redis, а очередь не стартует. Без `APP_IMAGE` Compose собирает локальный тег `ai-assistans:local`.

Без секретов `SSH_HOST`, `SSH_USER` и `SSH_PRIVATE_KEY` этот шаг роняет job уже после публикации образа.

### Чеклист Deploy over SSH

VPS: пользователь `deploy`, каталог `/home/deploy/AI_assistants_MAX` (не `/opt/vpd06`).

1. На `main` есть актуальный `docker-compose.yml` с `image: ${APP_IMAGE:-…}` (не только `build: .`). На сервере: `git pull` до этого коммита.
2. В `/home/deploy/AI_assistants_MAX/.env`:
   ```text
   APP_IMAGE=ghcr.io/oeshev-ai/ai_assistants_max:<sha зелёного CI>
   ```
3. Под `deploy`: `docker login ghcr.io` (PAT с `read:packages`), если пакет private.
4. Первый раз вручную: `cd /home/deploy/AI_assistants_MAX && docker compose --profile arq pull && docker compose up -d`. Если воркер уже запущен, `up` тоже с `--profile arq`. Контейнер бота должен перейти на образ `ghcr.io/oeshev-ai/…`, не `ai-assistans-bot`.
5. Секреты репозитория: `SSH_HOST`, `SSH_USER` (`deploy`), `SSH_PRIVATE_KEY` (отдельный ключ для Actions, pubkey в `authorized_keys` у `deploy`).
6. Шаг `Deploy over SSH` в `.github/workflows/deploy.yml` включён и сам выбирает профиль: образ воркера подтягивается всегда, контейнер пересоздаётся только пока он `running` или `restarting`.

Два Redis, оба с AOF. У состояния политика `volatile-ttl`, у очереди — `noeviction`. Пароль один — `REDIS_PASSWORD`; в URL он percent-encoding, пустой пароль не подставляется, иначе клиент arq ломает AUTH.

`redis` (`REDIS_MAXMEMORY`, по умолчанию 512mb) хранит темы, персоны, FSM (состояние и data, 30 суток с последней записи), бюджет и лимиты. При упоре в потолок уходит ключ с самым коротким остатком TTL: сначала окна лимитов, потом давно не открытые темы. Активный чат продлевает TTL и освобождается последним. Запись истории при этом не останавливается целиком.

`redis-queue` (`REDIS_QUEUE_MAXMEMORY`, по умолчанию 768mb) хранит только очередь. Альбом до 20 МБ уходит в Redis как base64, это около 27 МБ; STT — сырые байты до 20 МБ. При `ARQ_MAX_JOBS=10` одна волна — примерно 270 МБ правок или 200 МБ распознавания, вместе до ~470 МБ. Прежний общий потолок 256mb эту волну не вмещал и начинал выселять лимиты, бюджет, FSM и темы. Результат задачи arq хранится 60 секунд (`keep_result`; дефолт библиотеки — час), у генерации и правки картинки — 180 секунд. Бот читает результат сразу по завершении. Если к этому моменту задача ещё идёт, в ошибку кладётся её id: цикл доставки забирает URL, пока ключ жив, и дальше качает файл с CDN. Политика очереди — `noeviction`: при `volatile-ttl` этот ключ на 60 секунд выселялся раньше payload, и бот терял уже оплаченную картинку. Полная память отвергает `enqueue` до платного вызова. Заполнение очереди: `redis_memory_bytes{role="queue"} / redis_maxmemory_bytes{role="queue"} > 0.8` (и `redis_maxmemory_bytes > 0`). Отказ записи считает `increase(arq_enqueue_failed_total[5m]) > 0`.

Рост `redis_evicted_keys{role="state"}` пишется в лог как `redis_keys_evicted`. Для состояния алерт: `delta(redis_evicted_keys{role="state"}[5m]) > 0`.


## Чего нет в git

`.env` не коммитится. Поведение, от которого зависит запуск, описано здесь и в комментариях `.env.example`.

## assistant-core (приватный git)

Пакет `assistant-core` ставится из приватного репозитория
`oeshev-ai/assistant-core` по commit SHA `0b99e0764c4e3d01381b7be67211a7bb30b6f2db`.
В `requirements.in` и `requirements-prod.in`:

```text
assistant-core @ git+ssh://git@github.com/oeshev-ai/assistant-core.git@0b99e0764c4e3d01381b7be67211a7bb30b6f2db
```

Lock пересобирается `pip-compile` как обычно. Для clone нужен read-only
deploy key репозитория `assistant-core`.

Локальная установка и `pip-compile`:

```bash
eval "$(ssh-agent -s)"
ssh-add /path/to/assistant_core_deploy
python scripts/install_locked.py requirements.txt
```

Lock хеширует PyPI-пакеты. `pip` в режиме хешей не умеет хешировать git URL,
поэтому `scripts/install_locked.py` ставит hashed lock без `assistant-core`,
затем сам pin SHA без `--require-hashes`.

Docker-сборка не кладёт ключ в слой образа: ключ передаётся BuildKit secret
`assistant_core_deploy_key`. Файл ключа не коммитится.

```bash
# ключ лежит вне git, путь можно задать явно
set ASSISTANT_CORE_DEPLOY_KEY_FILE=.assistant_core_deploy_key
docker compose up -d --build
```

В GitHub Actions секрет репозитория — `ASSISTANT_CORE_DEPLOY_KEY`
(приватная половина того же read-only deploy key). CI поднимает ssh-agent
для `pip install` / `pip-compile` и передаёт ключ в `docker build --secret`.
Deploy workflow передаёт тот же secret в `docker/build-push-action`.

Альтернатива без SSH: `GIT_CONFIG` `url.https://x-access-token:<token>@github.com/.insteadOf`
`https://github.com/` и зависимость `git+https://github.com/oeshev-ai/assistant-core.git@0b99e0764c4e3d01381b7be67211a7bb30b6f2db`.
Токен в lock и в слои образа не записывается. Сейчас канон — deploy key и `git+ssh`.
