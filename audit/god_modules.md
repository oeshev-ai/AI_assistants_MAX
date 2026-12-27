# God-модули

Порог «крупный» в задании: >800 LOC. Разбиение ниже — предложение, код не менялся.

## Модули >800 LOC

| repo | path | LOC | почему god |
| --- | --- | --- | --- |
| tg | app/bot/runtime.py | 3755 | почти весь диалог, стрим, медиа, chrome, demo |
| tg | app/llm/media_api.py | 1792 | STT/TTS/video/CDN в одном mixin |
| vk | app/vk/types.py | 1437 | Bot/Message/клавиатуры/отправка VK |
| tg | app/llm/image_ops.py | 1375 | scope + sizing + tools + mixin |
| tg/max/vk | app/llm/polza_media.py | 1221 / 1203 / 1203 | poll, body, ошибки, video body |
| max/vk | app/bot/photo_flow.py | 1146 | альбом, edit, generate, video refs |
| tg | app/bot/photo_flow.py | 1136 | то же |
| tg/max/vk | app/memory/file_storage.py | 1139 | fake+postgres, файлы и чанки |
| tg/max/vk | app/storage/topic_history.py | 1079 | темы, история, миграция ключей |
| tg | app/infra/cost_tracker.py | 1054 | бюджет, usage, image cost, demo keys |
| max/vk | app/infra/cost_tracker.py | 948 | бюджет без demo |
| tg | app/infra/settings.py | 1001 | все env, включая demo и Telegram |
| vk | app/infra/settings.py | 978 | все env + VK callback |
| max | app/infra/settings.py | 943 | все env + MAX webhook |
| vk | app/media/media_tools.py | 993 | tools + recent media cache |
| max | app/media/media_tools.py | 917 | image/video/stt/tts tools |
| tg | app/media/media_tools.py | 897 | то же |
| max/vk | app/media/upload_server.py | 912 | HTTP upload page + S3 |
| tg | app/media/upload_server.py | 868 | то же |
| max/vk | app/llm/image_ops.py | 828 | mixin после частичного split |

`app/max/types.py` = 796 LOC — чуть ниже порога, но тот же класс god-транспорта, что `app/vk/types.py`.

## Топ-20 по LOC

### TG
3755 runtime, 1792 media_api, 1375 image_ops, 1221 polza_media, 1143 chat_runtime, 1139 file_storage, 1136 photo_flow, 1079 topic_history, 1054 cost_tracker, 1001 settings, 897 media_tools, 868 upload_server, 755 handlers/assistants, 726 job_queue, 722 handlers/memory_files, 715 rate_limiter, 699 media_utils, 694 memory/storage, 693 builtin_tools, 666 assistant_storage.

### MAX
1203 polza_media, 1146 photo_flow, 1139 file_storage, 1079 topic_history, 948 cost_tracker, 943 settings, 917 media_tools, 912 upload_server, 828 image_ops, 798 main, 796 max/types, 769 video_api, 730 handlers/assistants, 725 job_queue, 725 chat_runtime, 702 rate_limiter, 694 memory/storage, 693 builtin_tools, 660 assistant_storage, 652 media_utils.

### VK
1437 vk/types, 1203 polza_media, 1146 photo_flow, 1139 file_storage, 1079 topic_history, 993 media_tools, 978 settings, 948 cost_tracker, 912 upload_server, 828 image_ops, 791 handlers/assistants, 769 video_api, 764 main, 725 job_queue, 725 chat_runtime, 702 rate_limiter, 694 memory/storage, 693 builtin_tools, 691 media_utils, 669 upload_flow.

## Ответственности и предлагаемое разбиение

### app/storage/topic_history.py (1079, identical)
Ядро: каталог тем, активная тема, история OpenAI-сообщений, trim, Redis/in-memory, миграция старых ключей `chat:{id}:…` → `chat:{id}:asst:{asst}:…`.
Транспорта нет.
Предложение: `topic_keys.py`, `topic_models.py`, `topic_memory.py`, `topic_redis.py`. Не делать в волне A.

### app/llm/polza_media.py (1203 MAX)
Ядро: профили моделей, snap aspect/size, HMAC user hash, poll job, map ошибок, generate image/video.
Транспорта мессенджера нет.
Предложение: `polza_profile.py`, `polza_body.py`, `polza_poll.py`, `polza_errors.py`. Не дробить до стабилизации канона.

### app/memory/file_storage.py (1139, identical)
Ядро: модель файла/чанка, Fake + Postgres, bind store, worker open.
Предложение: `file_models.py`, `file_fake.py`, `file_postgres.py`.

### app/infra/cost_tracker.py (948 MAX / 1054 TG)
Ядро: reservation Lua, usage→USD, image token tables, daily keys `cost:day` / `cost:user:{id}:day`.
TG extra: demo keys `demo:budget` / `demo:global` и отдельный TTL до полуночи.
Предложение: `cost_prices.py`, `cost_budget.py`, `cost_usage.py`. Demo-биллинг — отдельный mixin, если demo едет в ядро.

### app/media/upload_server.py (912 MAX)
Ядро продукта: одноразовая HTTPS-страница, cookie, rate limit, S3 complete.
Платформенного Bot API нет; HTML копирайт уже нейтральный в MAX.
Предложение: `upload_http.py`, `upload_page.py`, `upload_auth.py`.

### app/llm/image_ops.py
TG: всё в одном файле. MAX/VK уже вынесли `image_scope`, `image_sizing`, `image_tool`.
Оставшийся mixin всё ещё >800.
Утечка: lazy import `app.bot.image_retry`.
Предложение: оставить mixin тонким; retry-тексты передавать колбэком.

### app/llm/chat_runtime.py
TG 1143: payload + SSE + billing. MAX/VK 725 + `chat_payload`/`chat_delta`/`chat_billing`.
Канон — MAX/VK split. Дальше не дробить в этом проекте.

### app/infra/settings.py
Один класс Settings на весь процесс: Redis, Postgres, бюджеты, модели, upload, platform token/webhook/allowlist, demo в TG.
Предложение: `settings_core.py` + `settings_platform.py` (токен, allowlist, webhook). Сейчас это главный config-leak.

### app/storage/assistant_storage.py (~660)
Профили персон, alias моделей, default system prompt, Redis/memory.
Промпт TG ещё говорит про remembered facts во всех темах — продуктовое расхождение, не размер.

### app/infra/rate_limiter.py (~700)
Скользящее окно текста/медиа/upload + token bucket картинок + demo tier в TG.
Ядро без demo; demo limits — отдельный policy object.

### app/infra/job_queue.py (~725)
arq enqueue/poll для image/tts/stt/memory. Почти ядро.
Расхождение TG vs MAX: текст ошибки очереди для memory jobs.

### app/bot/runtime.py
TG: god. MAX/VK: re-export hub (~178 LOC) после split на `chat_turn`, `history_prep`, `text_delivery`, `transcript_delivery`, `outbound_media`, `upload_flow`, `vision_turn`, `ui_chrome`, `nav_screens`.
Канон split — MAX/VK. Сами куски уже adapter, потому что держат Message/Bot.

### app/bot/photo_flow.py (~1146)
Оркестрация фото/альбома/правки/видео. Почти целиком adapter+scenario.
Предложение после выноса ядра: оставить platform send в adapter, decision/router (`photo_router` уже identical) — в core.

### app/llm/media_api.py
TG god. MAX/VK: тонкий re-export + `audio_api`/`video_api`/`media_cdn`/`media_types`/`media_call`.
Канон — MAX/VK.

### app/media/media_tools.py
Function tools картинок/видео/STT/TTS/upload. Утечки в `app.bot.*`.
VK extra: `remember_recent_media` для уточняющего хода.
Предложение: tools в core, send/retry колбэки снаружи.

### app/bot/main.py (~800 MAX)
Startup, Redis, health, polling/webhook. Чистый adapter+process wiring.

### app/max/types.py / app/vk/types.py
Фасады Bot/Message/Keyboard. Остаются в транспорте. VK types >800 — кандидат на split client/keyboard/message уже внутри VK-репо, не в ядре.

### app/llm/video_api.py (769)
Вынесено из TG media_api. Ядро video generation. Близко к порогу 800.

Не делать в проекте переноса: дробление этих god-модулей, кроме уже случившегося MAX/VK split, который надо взять как канон.
