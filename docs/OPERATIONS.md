# Эксплуатация

> Бэкапы, восстановление и разбор инцидентов. Обзор — в [README](../README.md), деплой — в [DEPLOY.md](DEPLOY.md), метрики — в [OBSERVABILITY.md](OBSERVABILITY.md).

## Отличия по площадкам

| Параметр | Telegram | MAX | VK |
| --- | --- | --- | --- |
| Health / метрики | 8082 / 8083 | 8082 локально, 8085 на VPS / 8083 | 8086 / 8087 |
| Webhook | — | `POST /max/webhook`, секрет в `X-Max-Bot-Api-Secret` | `POST /vk/webhook`, `secret` и `group_id` в теле |
| Access-лог nginx | — | `/var/log/nginx/max-webhook.access.log` | `/var/log/nginx/vk-webhook.access.log` |
| Каталог на VPS | `/home/deploy/AI_assistans` | `/home/deploy/AI_assistants_MAX` | ⟨каталог⟩ |
| Образ | `ghcr.io/oeshev-ai/ai_assistans` | `ghcr.io/oeshev-ai/ai_assistants_max` | ⟨имя образа⟩ |

## Бэкапы

Профиль `backup`, срок хранения — 7 дней.

```bash
# Redis (состояние: темы, персоны, FSM, бюджеты, лимиты)
docker compose --profile backup run --rm redis-backup      # ./backups/redis

# Postgres (память: факты и файлы)
docker compose --profile memory --profile backup run --rm pg-backup   # ./backups/postgres/memory-*.dump
```

Бэкап Postgres имеет смысл только при поднятом профиле `memory`. Порт Postgres наружу не публикуется.

## Восстановление памяти

Контейнер `postgres` должен быть запущен. Флаг `--clean --if-exists` удаляет текущие объекты — сначала снимите свежий дамп.

```bash
docker compose --profile memory exec -T postgres \
  pg_restore -U postgres -d memory --clean --if-exists \
  < ./backups/postgres/memory-STAMP.dump
```

Redis состояния восстанавливается из AOF. Очередь Redis по умолчанию
не восстанавливать: AOF может воскресить задачи с неистёкшим TTL.
Если очередь всё же поднимают из снимка — сначала `FLUSHDB` на
`redis-queue`.

Суточный бэкап хоста: timer 02:15 UTC, cleanup памяти в 03:00 UTC.
`pg_dump` шифруется открытым ключом в потоке, без plaintext на диске.
Закрытый ключ на VPS не хранится. Копия вне хоста кладётся в бакет
`aiassistants-backups`, не в прикладной бакет и не в `memory/<platform>/`.
Учётные данные выгрузки — write-only: запись есть, чтения и удаления нет.
Срок ежедневной офф-хостовой копии — 90 дней. Месячный снимок кладётся
отдельно под префикс `monthly/YYYY-MM/` и живёт 365 дней. Сбой timer
пишет `status.json` и шлёт уведомление оператору. Диагностика читает
`status.json` и считает успех бэкапа устаревшим после 36 часов, а
офф-хост drill — после 35 дней без `last_offsite_drill_at`. Объект в
бакете живёт 90 дней, алерт stale бэкапа срабатывает через 36 часов,
алерт drill — через 35 дней. `status.json` хранит stamp, ключи
загруженных объектов, их sha256 и `last_offsite_drill_at`.

Закрытый ключ бэкапа на VPS и в git не кладётся. Две копии на одном
физическом диске не считаются запасом: нужна третья копия вне помещения.
Рабочие копии лежат в `C:\Users\Олег\audit-workspace\keys\` и
`D:\assistants-backup-keys-offline\` — это разделы одного NVMe.
Копия вне помещения: USB `USB DISK 2.0`, каталог `assistants-backup-key`.
Доступ: вставить USB, открыть каталог, импортировать
`assistants-backup.sec.asc` в отдельный `GNUPGHOME`, ввести passphrase,
сверить отпечаток, расшифровать пробный `.gpg` до `PGDMP`, удалить
временный keyring, снять USB и вернуть носитель offline.
Ключ защищён passphrase: gpg-экспорт секретного ключа закрыт сам,
отдельный контейнер не обязателен. Контейнер на D: лежит на том же
диске, что и рабочие копии, и от отказа этого диска не защищает.
Passphrase хранится отдельно от файла ключа. Сами `.gpg` объекты после
смены passphrase не перешифровываются.
Восстановление ключа: взять offline-копию, импортировать секретный ключ
в отдельный `GNUPGHOME`, ввести passphrase, сверить отпечаток,
расшифровать пробный `.gpg` до `PGDMP`. После проверки временный
keyring удалить.

Ротация S3-credentials выгрузки не меняет gpg-ключ. Если ротируется сам
gpg, старый закрытый ключ хранить до истечения retention 90 дней: иначе
свежие объекты старого ключа нельзя расшифровать. Для поставки ключ
генерирует клиент, закрытый ключ остаётся только у него, на хост
уходит открытый ключ.

Drill офф-хоста идёт отдельными read-only credentials, не ключом
выгрузки и не backup-скриптом: скачать объекты из `aiassistants-backups`
по `status.json`, сверить sha256, расшифровать, `pg_restore --list`,
restore на disposable, сверить counts. После успеха записать
`last_offsite_drill_at` в `status.json`. Расписание — ежемесячное
напоминание оператору, не автоматический job. Перед drill проверить:
машина включена, Docker Desktop запущен, USB с ключом вставлен,
drill-credentials на месте.

Порядок подъёма после работ с Postgres: сначала `postgres`, затем
приложения. Проверка collation и смена образа: [POSTGRES_UPGRADE.md](POSTGRES_UPGRADE.md).

## Инциденты

| Симптом | Проверка | Действие |
| --- | --- | --- |
| Процесс не стартует (`SystemExit`) | allowlist пуст; оба дневных бюджета 0; Redis не отвечает; `MEMORY_ENABLED=1` без пароля в `MEMORY_DB_URL`; `ARQ_ENABLED=1` без пула очереди | Это fail-fast, а не баг. Заполнить `.env` и поднять зависимости |
| Файл висит в `processing` | Запущен ли воркер; `ARQ_JOB_TIMEOUT` ≥ `180 + POLZA_TOTAL_WAIT + 30` | Часовой `memory_stale_task` помечает такой файл `interrupted` и возвращает просроченный `queued` в очередь. Без воркера задача не идёт — поднять `--profile arq` |
| Потерялась уже оплаченная картинка | `redis_memory_bytes{role="queue"} / redis_maxmemory_bytes{role="queue"}` | На очереди `noeviction`; результат задачи живёт 60 с (картинки — 180 с). Поднять потолок памяти очереди, а не менять политику |
| Выселяются ключи состояния | `delta(redis_evicted_keys{role="state"}[5m]) > 0`, лог `redis_keys_evicted` | Потолок режет лимиты и темы. Поднять `REDIS_MAXMEMORY` или сократить `TOPIC_TTL_DAYS` |
| Задача не принята в очередь | `increase(arq_enqueue_failed_total[5m]) > 0` | Память очереди заполнена; enqueue отклоняется **до** платного вызова — деньги не потрачены. Разгрузить воркер |
| Webhook отдаёт 503 | `awk '$9==503 \|\| /limit=REJECTED/' /var/log/nginx/⟨max\|vk⟩-webhook.access.log` | Отсев `limit_req` (50 r/s, burst 100) идёт **до** приложения, метрики бота его не видят. Рост 503 → риск ретраев площадки и снятия подписки |
| Дрейф оценок стоимости | доля `source="table\|flat"` против `cost_rub` > 0.35 при объёме > 5 USD/ч | Калибровка расхода устарела: проверить `RUB_PER_USD` и `POLZA_COST_MULTIPLIER` |
| Нужно откатить релиз | текущий `APP_IMAGE` в `.env` | Поставить SHA предыдущего зелёного деплоя и `docker compose up -d`. Оборванный pull прежний `APP_IMAGE` не меняет |

## Плановые работы

- **Ежедневно (cron, автоматически):** `memory_cleanup_task` в `MEMORY_CLEANUP_CRON_HOUR` (UTC) — протухшие и замещённые факты, failed-файлы, сироты в бакете старше суток. При `MEMORY_DECAY_ENABLED=0` задача пустая. Явные факты и готовые файлы не удаляются никогда, кроме «Забудь всё».
- **Ежечасно (cron):** `memory_stale_task`.
- **Еженедельно:** убедиться, что в `./backups/` появились свежие дампы обоих хранилищ.
- **Ежемесячно:** тестовое восстановление дампа в отдельную базу.
  Напоминание оператору: офф-хост drill вручную. Предусловия: машина,
  Docker, USB с ключом, drill-credentials. Скачать свежие объекты из
  `aiassistants-backups` read-only credentials, расшифровать offline-ключом,
  restore на disposable, записать `last_offsite_drill_at`.
- **При смене ключей:** перевыпустить ключ у провайдера, обновить `.env`, перезапустить стек. Пароль Redis в URL — в percent-encoding; пустой пароль ломает AUTH у arq.

## Ресурсы хоста

Потолки контейнеров: Redis состояния 768 МБ, Redis очереди 1280 МБ, бот 1536 МБ, воркер 1024 МБ, Postgres 512 МБ. Сумма 5120 МБ, своп отключён (`memswap_limit` = `mem_limit`). Хосту нужно **не меньше 6 ГБ RAM**: потолки могут заполниться одновременно, плюс ОС и nginx. Postgres учитывается только с профилем `memory`.

## Чего нет в git

`.env` в `.gitignore`. Поведение, от которого зависит запуск, описано в этой документации и в комментариях `.env.example`.