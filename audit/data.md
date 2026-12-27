# Данные и состояние

## Postgres

Раннер: `app/memory/migrate.py`. Alembic нет. Файлы `app/memory/migrations/0001_init.sql` … `0005_processing_stamp.sql`.

Blob SHA миграций и раннера **побайтово совпадают** во всех трёх репо:

| file | blob sha |
| --- | --- |
| app/memory/migrate.py | 8581eacc0318a150f0e58405c23673f74297c57e |
| 0001_init.sql | 645d4a141923e65dd296761af1987fe327ccb9ca |
| 0002_files.sql | b16612cedaf8972bbb04040063199689b2953d91 |
| 0003_vision_decay.sql | 3dc1d7d4ef354517f47227173268b9a833858f72 |
| 0004_facts_docx.sql | b08ee09d70a0d40d46377dc45de980b2ad3a1e2f |
| 0005_processing_stamp.sql | b0f14e6c91c217108a98292e190280a7062f34b2 |

Расхождений в раннере нет.

### Схема

`schema_migrations` создаёт раннер (версия + имя). Прикладные таблицы:

**memory_facts** (`0001`, правки `0003`/`0004`)
- `id uuid PK`
- `user_id bigint NOT NULL` — сейчас это platform user id как есть
- `fact text` 1..300
- `embedding vector(1024)`, `embedding_model`
- `source_kind`: `explicit` \| `dialogue` \| `file`
- `source_ref`, `confidence`, `status` `active`\|`superseded`, `superseded_by`
- `created_at`, `last_used_at`
- индексы: `(user_id, created_at) WHERE active`, HNSW cosine, decay/superseded

**memory_files** (`0002`…`0005`)
- `id uuid PK`, `user_id bigint NOT NULL`
- `filename`, `mime`, `size_bytes`, `sha256`, `s3_key`
- `kind`: pdf/text/transcript/vision/scan/docx
- `status`: queued/processing/ready/failed
- `facts_status`, `facts_count`, `processing_at`, `facts_processing_at`
- unique `(user_id, sha256)`

**memory_chunks**
- `file_id` FK cascade, `user_id`, `ord`, `page`, `content`
- `embedding vector(1024)`, `tsv` russian
- HNSW + GIN

Миграции режутся по `;` в конце строки; dollar-quoting запрещён.

## Redis

Два логических URL в проде: обычный `REDIS_URL` (`volatile-ttl`) и очередь `QUEUE_REDIS_URL` / fallback на Redis (`noeviction`) — см. settings/job_queue. Ключи ниже собраны по коду MAX; TG/VK используют те же шаблоны, кроме platform FSM.

| ключ | назначение | TTL |
| --- | --- | --- |
| `chat:{chat_id}:asst:{assistant_id}:topics` | каталог тем | topic_ttl_days (default 30) |
| `chat:{chat_id}:asst:{assistant_id}:active` | активная тема | тот же |
| `chat:{chat_id}:asst:{assistant_id}:topic:{topic_id}:history` | история | тот же |
| legacy `chat:{chat_id}:topics\|active\|topic:{id}:history` | миграция на лету | как выше |
| `chat:{chat_id}:assistants` | профили персон | вместе с topic ttl |
| `chat:{chat_id}:active_assistant` | активная персона | |
| `chat:{chat_id}:user:{user_id}:asst:{assistant_id}:pending_photo` | отложенные фото | PHOTO_PENDING_TTL_SECONDS, default 900 |
| `fsm:{chat}:{user}:state\|data` | FSM MAX/VK | 30 суток в main.py |
| aiogram RedisStorage | FSM TG | state_ttl/data_ttl 30 суток |
| `cost:day:{day}` | глобальный spend | 3 суток |
| `cost:user:{user_id}:day:{day}` | spend пользователя | 3 суток |
| TG demo: `demo:budget:{user}:{day}`, `demo:global:{day}` | demo billing | до UTC midnight |
| `rl:{operation}:{user_id}` | rate limit | окно операции |
| `album:buf:{chat}:{user}:{assistant}` / `album:lock:…` | альбом | debounce settings |
| `image_delivery:{chat}:{user}` + `image_delivery:index` | недоставленные картинки | 7 суток |
| `video_delivery:{chat}:{user}` + index | недоставленное видео | |
| `file_delivery:{chat}:{user}` + index | недоставленные файлы | |
| `upload:session:{upload_id}` | сессия большой загрузки | 1 час |
| `arq:edit:{uuid}` / `arq:stt:{uuid}` | staged payload очереди | job TTL |
| demo pass keys | только TG `app/infra/demo_pass.py` | DEMO_PASS_TTL_SECONDS |

`chat_id` в ключах — platform chat id. Для лички MAX/VK/TG он часто совпадает с user id, но схема ключа этого не гарантирует.

## S3

Yandex Object Storage, `app/storage/s3_storage.py`.

- `uploads/{upload_id}/{ts}-{safe_name}` — большие аудио/видео
- `memory/{user_id}/{file_id}/{safe_name}` — файлы памяти
- `transcripts/` — расшифровки, lifecycle prefix `TRANSCRIPT_PREFIX`
- CORS: MAX/VK умеют ensure/match правила; TG проще
- default max upload 512 MB (`S3Config.max_upload_mb`)

Байты вложений мессенджера в S3 не кладутся, кроме upload-flow и памяти.

## Где идентификатор берётся из platform id

Почти везде `user_id` / `chat_id` — целые id площадки без префикса:

- allowlist: `TELEGRAM_ALLOWED_USER_IDS` / `MAX_ALLOWED_USER_IDS` / `VK_ALLOWED_USER_IDS`
- `set_billing_user(user_id)` и ключи `cost:user:{user_id}:…`
- `memory_facts.user_id`, `memory_files.user_id`, S3 `memory/{user_id}/…`
- Redis history keyed by `chat_id` (не user_id)
- FSM `fsm:{chat}:{user}`
- rate limit `rl:{op}:{user_id}`
- Polza HMAC alias: `hash_user_id` в `polza_media.py` (секрет `POLZA_USER_HASH_SECRET`)
- upload session хранит `chat_id` + `user_id`

Отдельной колонки/префикса `platform` нет ни в Postgres, ни в Redis.

## Если в одном инстансе появятся пользователи трёх платформ

Сломается изоляция:

1. Одинаковый числовой id на TG и MAX/VK — общая память, общий бюджет, общий allowlist-смысл.
2. История keyed by `chat_id`: коллизия id чатов смешает темы.
3. S3 `memory/{user_id}/` смешает файлы.
4. FSM/pending/delivery ключи столкнутся.
5. Demo-ключи TG не существуют в MAX/VK — не коллизия, а разный billing.

**Колонка `platform` нужна**, если планируется один процесс/одна БД на три мессенджера. Минимальный ключ: `(platform, user_id)` для памяти/бюджета/S3 и `(platform, chat_id)` для истории. Если три приложения остаются тремя деплоями со своими БД/Redis — колонку можно не вводить, достаточно не смешивать инстансы.

Это открытый вопрос, не решение.

## Совместимость схем

Схемы трёх репо совместимы: миграции и раннер идентичны. Данные одного инстанса theoretically читаются другим кодом памяти. Расхождение только в том, какой `user_id` туда пишется.
