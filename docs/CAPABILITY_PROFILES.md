# Профили поставки

Профиль — лицензированный набор capability. Состав задают
`capability_profiles.json` ядра и overlay приложения. Пустой
`CAPABILITY_PROFILE` читается как `all_on` и strict. `CAPABILITY_LEGACY=1`
возвращает пустой ключ и пишет warning. Профиль и legacy-имена
`MEMORY_*`, `DEMO_*` в одном `.env` не держат: деплой до
`up` печатает presence ключей и конфликтующие alias и отказывается до recreate.
`ARQ_ENABLED` — инфраструктура деплоя, остаётся на хосте.

Профиль задаёт хост: compose подставляет `all_on`, значение
`CAPABILITY_PROFILE` из `.env` хоста перекрывает этот дефолт. Хардкода
профиля в образе нет. Лог `capabilities_effective` пишет provenance
каждого флага, включая override профиля и явный `CAPABILITY_*`.

`CAPABILITY_LEGACY=1` снимает strict только при пустом профиле. Явный
`CAPABILITY_PROFILE` остаётся strict даже вместе с legacy.

Свежий клон без ключей: `CAPABILITY_LEGACY=1`, `MEMORY_ENABLED=0` и без
ключей data-tools, либо `CAPABILITY_PROFILE=text_only` плюс ключи погоды
и валют.

Явный `CAPABILITY_<NAME>=0` выключает capability. Ключ провайдера включает
`web_search`, `weather` и `currency` только при `CAPABILITY_LEGACY=1` и пустом
профиле.

Capability гранулярна по семейству инструментов, не по интенту пользователя.
Выключенная возможность может быть замещена другой включённой: запрос
погоды при `weather=off` уходит в `web_search`, если поиск остаётся в реестре.
Чтобы закрыть внешние данные целиком, нужен профиль `no_external` или явный
off всех трёх семейств `web_search`, `weather` и `currency`.

## all_on

Полный продукт. Ничего не выключено профилем. При заданном профиле
`web_search`, `weather` и `currency` включены, отсутствие ключа — ошибка старта.

Tools: погода, `convert_currency`, `web_search`, `generate_image`, `edit_image`,
`generate_video`, `transcribe_media`, `synthesize_speech`,
`request_large_media_upload`, `search_memory` при живом store.

## text_only

Выключены vision, генерация и правка картинок, видео, STT, TTS, альбомы,
`web_search`, вся память, `large_upload`, `s3`. Погода и валюты остаются,
если профиль их не выключил и ключ есть.

Tools: погода и `convert_currency`.

## office

Выключены видео, `large_upload`, `web_search`. Память, картинки, STT, TTS,
погода и валюты остаются.

Tools: погода, `convert_currency`, `generate_image`, `edit_image`,
`transcribe_media`, `synthesize_speech`, `search_memory`.

## no_memory

Выключена память: store, personal, rag, extract, file facts, rerank, decay,
retention, orphan sweep, save offer. Медиа, поиск, погода и валюты остаются.

Tools: погода, `convert_currency`, `web_search`, `generate_image`, `edit_image`,
`generate_video`, `transcribe_media`, `synthesize_speech`,
`request_large_media_upload`.

## rag_only

Документы и поиск по ним. Personal, auto extract и file facts выключены.
`fact_decay` остаётся на `memory_store`. Медиа оставлено осознанно: голос,
картинка и расшифровка вокруг документов входят в этот набор.
Внешние данные остаются: `web_search`, погода и валюты. Для контура без
внешних данных этот профиль не подходит — нужен `no_external` либо
`docs_only` вместе с явным off трёх семейств.

Tools: погода, `convert_currency`, `web_search`, медиа, `search_memory`.

## docs_only

Тот же документный контур, что у `rag_only`, без медиа и без vision.
Для регулируемого заказчика, которому нельзя отдавать генерацию, правку,
видео, STT, TTS и разбор картинок. Внешние данные остаются включёнными:
запрет медиа не равен запрету поиска, погоды и курсов.

Tools: погода, `convert_currency`, `web_search`, `search_memory`.

## no_external

Полный продукт без внешних данных. Выключены вместе `web_search`,
`weather` и `currency`. Память, медиа и локальные tools остаются.
Ключи Tavily, OpenWeather и ExchangeRate не требуются.

Tools: `generate_image`, `edit_image`, `generate_video`, `transcribe_media`,
`synthesize_speech`, `request_large_media_upload`, `search_memory`.
