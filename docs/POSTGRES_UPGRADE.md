# Смена образа Postgres

Контракт развёртывания — digest образа, не плавающий тег.
Версия расширения `vector` и базовая ОС — разные оси.

Рабочий прод-digest:

```text
pgvector/pgvector@sha256:e6d8e5e37ceb25639628e11ca011b90ff6f2b7beb9c2698b2575f3b0038a4c30
```

Тег `0.8.7-pg16` не использовать: Debian 12 / glibc 2.36 против
прода Debian 13 / glibc 2.41.

## До любой смены образа

1. Свежий бэкап Postgres и Redis.
2. Сверить resolved image ID целевого ref
   (`docker image inspect -f '{{.Id}}'`) с Image ID контейнера.
   Строку `Config.Image` не сравнивать: Compose v5 пересоздаёт по строке.
3. Проверить collation базы `memory`:

```sql
SELECT datcollversion,
       pg_database_collation_actual_version(oid)
FROM pg_database
WHERE datname = current_database();
```

Расхождение — стоп. Сначала `REINDEX`, затем
`ALTER DATABASE … REFRESH COLLATION VERSION`. Refresh без reindex
прячет симптом.

## После смены образа

Повторить проверку collation. Если `datcollversion` не равен
фактической версии:

1. `REINDEX DATABASE memory;`
2. `ALTER DATABASE memory REFRESH COLLATION VERSION;`
3. То же для `template1` (разрешить подключения) и `postgres`.

Для непустых клиентских БД индексы перестраивать через
`REINDEX INDEX CONCURRENTLY` / `REINDEX TABLE CONCURRENTLY`.
`REINDEX DATABASE` берёт блокировки. После `CONCURRENTLY` проверить
`pg_index.indisvalid`: при сбое индекс может остаться invalid.

Порядок: reindex раньше refresh.

После пересоздания Postgres сначала дождаться healthy у `postgres`,
затем поднимать bot и worker. Приложения не стартовать раньше базы.
