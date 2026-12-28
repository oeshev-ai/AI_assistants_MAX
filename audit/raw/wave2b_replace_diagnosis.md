# replace diagnosis (before wave 2b phase 1)

Код не менялся. Фикс не делался.

## 1. FK deferrable?

Миграция `0001_init.sql`:

```sql
superseded_by uuid REFERENCES memory_facts(id),
```

`DEFERRABLE` нет. На живых базах MAX, TG и VK:

```
condeferrable = f
condeferred = f
```

Порядок внутри транзакции важен. `_SUPERSEDE_ONE` пишет `superseded_by`
на ещё не вставленный id. Это ломается по построению, не из-за отличия
одноразового контейнера.

## 2. Дрейф схемы

`pg_dump --schema-only --no-owner --no-privileges` с трёх прод-баз
и дамп свежемигрированной `pgvector/pgvector:pg16` после версий 1–5.

Нормализованный diff пустой во всех трёх случаях.
Сырьё: `audit/raw/wave2b_schema/`.

Прод-схема совпадает с миграциями. Новый деплой получит тот же FK
и тот же сломанный `replace`.

## 3. Достижимость

`extractor.write_fact_op` зовёт `store.replace`, когда модель вернула
`op=replace` и `replaces_id` есть среди active id. Промпт: replace только
если новый факт противоречит существующему. Тот же путь у `file_facts`.

`write_fact_op` ловит только `MemoryFactMissing`.
`ForeignKeyViolationError` уходит выше. `extract_jobs._run` глотает любое
`Exception` и пишет `memory_extract_failed` с именем типа. Ответ пользователю
уже ушёл.

На текущих локальных базах нет ни одного `superseded` ряда:
MAX 6 active, VK 1 active, TG 0 facts. Живого успешного replace в этих
данных нет. Частота пути зависит от модели; код пути достижим.

Вердикт: открытый баг, не «намеренно». В 2b переносится как есть.
Фикс — отдельный коммит после 2b, до мержа памяти.
