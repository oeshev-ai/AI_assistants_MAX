# Память

> Вынесено из README без изменений. Обзор и быстрый старт — в [README](../README.md).

## Память

Долговременные факты о пользователе: короткие предпочтения, роль, проекты, ограничения. Правило «один факт = один атрибут» и разобранные примеры — в [гайде разметки](ATTRIBUTE_RUBRIC.md). Они общие для всех персон этого пользователя и не пишутся в историю темы. В пассивный блок попадают pin-факты: явные и из диалога. Диалог вне pin в этот блок не попадает; путь к нему — `search_memory`. При сбое базы или эмбеддинга ответ всё равно уходит, просто без блока.

Файлы (PDF с текстовым слоем, DOCX, текст, готовая расшифровка, фото и скан без текстового слоя) попадают в память только по кнопке под ответом бота. Фото сохраняется как описание, скан — постранично, не больше `MEMORY_VISION_MAX_PAGES`. Поиск по ним — инструмент `search_memory`, который модель вызывает сама; куски файлов в промпт сами не подмешиваются. На карточке готового файла кнопка «Выделить факты» (`MEMORY_FILE_FACTS_ENABLED`) один раз читает содержимое и пишет знания документа, не атрибуты владельца; при ингесте это само не происходит. Пассивный document-блок держит около пяти фактов при бюджете 200 токенов. Полное знание документа — через `search_memory`. Удаление файла снимает его факты. «Забудь всё» удаляет и факты, и файлы, и объекты в бакете. Сбой разбора помечает файл как failed и не останавливает чат. Экран «Память» показывает вкладку «Сводка»: только счётчики, без текстов. Автоочистка снимает протухшие факты из диалога и из файлов, старые замещённые факты диалога и файлов, failed-файлы и сироты в бакете старше суток. Явные факты, в том числе уже заменённые через `/remember`, и готовые файлы остаются до «Забудь всё». Фраза «Запомни:» в чате пишет явный факт.

Выключить: `MEMORY_ENABLED=0`. Тогда бот не открывает Postgres, команды `/memory` и `/remember` не попадают в меню, кнопки «Память» нет. Профиль `memory` в этом режиме не нужен.

Включить на Compose: в `.env` задать `MEMORY_ENABLED=1` и `POSTGRES_PASSWORD`, затем

```bash
docker compose --profile memory up -d --build
```

`MEMORY_DB_URL` собирает entrypoint из хоста `postgres` и пароля (символы пароля кодируются). Пустой пароль при `ENVIRONMENT=production` и включённой памяти останавливает процесс. Порт Postgres наружу не публикуется.

Снимок (профиль `backup`, каталог `./backups/postgres`, файлы `memory-*.dump`, 7 дней):

```bash
docker compose --profile memory --profile backup run --rm pg-backup
```

Восстановление в ту же базу `memory` (контейнер postgres должен быть запущен):

```bash
docker compose --profile memory exec -T postgres \
  pg_restore -U postgres -d memory --clean --if-exists \
  < ./backups/postgres/memory-STAMP.dump
```

Без Docker:

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
docker compose up -d redis
python -m app.bot
```

`python bot.py` делает то же самое. Локальный Redis без пароля: `REDIS_URL=redis://127.0.0.1:6379/0`. Пустой `REDIS_URL` вне production оставляет персоны и темы в памяти процесса.

Тесты и статика (так же, как CI на `main`):

```bash
ruff check .
ruff format --check .
mypy app bot.py worker.py --ignore-missing-imports
pytest tests/ -v
```

`mypy` смотрит `app`, `bot.py` и `worker.py` — тот же набор, что в CI. Каталог `tests/` не входит: тестовые двойники не сходятся со стабами redis-py 5.

`requirements.in` и `requirements-prod.in` задают диапазоны. `requirements.txt` и `requirements-prod.txt` — lock pip-compile: у каждого пакета версия `==` и хеши, общие пакеты совпадают. CI и образ ставят lock, не диапазоны. Образ берёт `requirements-prod.txt` (без pytest, ruff и mypy) и ffmpeg, процесс внутри контейнера идёт не от root. Пересборка lock на Linux (так же считает CI):

```bash
pip-compile --no-strip-extras --generate-hashes --output-file=requirements-prod.txt requirements-prod.in
pip-compile --constraint=requirements-prod.txt --no-strip-extras --generate-hashes --output-file=requirements.txt requirements.in
```

Нужен пакет `pip-tools` 7.7.0. Сначала прод, потом полный файл с `--constraint`, чтобы общие пакеты не разъехались. У этой версии нет флага `--check`: CI ставит `pip-tools==7.7.0`, гоняет те же две команды и сравнивает результат с файлами в репозитории.

