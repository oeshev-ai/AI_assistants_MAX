# Инструменты

> Вынесено из README без изменений. Обзор и быстрый старт — в [README](../README.md).

## Инструменты

Модель вызывает их сама. Общие правила дописываются к промпту каждой персоны.

Погода (нужен `OPENWEATHER_API_KEY`): `get_weather_by_city`, `get_weather_by_coords`, `get_forecast_by_city`, `get_forecast_by_coords`, `get_air_pollution`, `compare_cities`, `format_notification`.

Валюты (нужен `EXCHANGERATE_API_KEY`): `convert_currency`.

Веб-поиск (нужен `TAVILY_API_KEY`): `web_search` через Tavily. Без ключа инструмент не регистрируется, модель о нём не знает. Если `api.tavily.com` отдаёт HTML 403 вместо JSON, это блок сети, не проблема ключа — бот отвечает «Поиск временно недоступен».

Медиа: `generate_image`, `edit_image`, `generate_video`, `transcribe_media`, `synthesize_speech`, `request_large_media_upload`.

Без ключа погоды, валют или Tavily соответствующий инструмент не регистрируется. Без `YC_*` и `UPLOAD_PUBLIC_BASE_URL` ссылка на большую загрузку не выдаётся, остальной бот работает.

Загрузка больших файлов: одноразовая страница на health-порту, токен в HttpOnly-cookie, MIME проверяется и по расширению, и по сигнатуре. Браузер сначала кладёт файл прямым PUT в Yandex Object Storage (`YC_BUCKET_NAME`, ключи, `YC_S3_ENDPOINT`). При старте бот добавляет в бакет CORS для origin `UPLOAD_PUBLIC_BASE_URL`, чужие правила не стирает. Если прямой PUT не прошёл, страница повторяет загрузку на сервер, и уже он кладёт файл в бакет. После загрузки бот стримит объект на диск и делает STT, не держа файл вторым экземпляром в памяти. Параллельно не больше `UPLOAD_MAX_CONCURRENT` (2) таких задач. Лимит тела — `UPLOAD_MAX_MB` (512). За nginx с TLS нужен `TRUST_PROXY=1` (в Compose уже стоит). Лимит upload опирается на IP из последнего hop `X-Forwarded-For` (текущая схема: один nginx). Если перед nginx появится CDN/дополнительный прокси, edge должен нормализовать XFF, иначе разные пользователи могут попасть в один bucket rate-limit.

