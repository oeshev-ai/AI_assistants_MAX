# Провайдеры и модели

> Вынесено из README без изменений. Обзор и быстрый старт — в [README](../README.md).

## Провайдеры

Нужны оба ключа: `POLZA_API_KEY` и `PROXYAPI_API_KEY`. По умолчанию текст, картинки, аудио и видео идут на Polza. ProxyAPI — один запасной вызов, если основной недоступен: таймаут, 5xx, открытый circuit breaker, 429, нет баланса. Коды 400, 401, 403, 404, 413 и внутренние `guard_*` не повторяются и на fallback не уходят. Исчерпание `POLZA_TOTAL_WAIT` тоже не уходит на запасной провайдер: задача уже принята, бот забирает тот же результат позже.

Вернуть канал на ProxyAPI: соответствующий `*_PROVIDER=proxyapi`.

| Канал | Куда по умолчанию | Запасной |
|---|---|---|
| `TEXT_PROVIDER` | Polza `POST /api/v1/chat/completions` | ProxyAPI |
| `IMAGE_PROVIDER` | Polza `POST /v1/media` | ProxyAPI `/images/*` |
| `AUDIO_PROVIDER` | Polza `/api/v1/audio/*` (STT и каталожный TTS) | ProxyAPI |
| `VIDEO_PROVIDER` | Polza `/v1/media`, модель Seedance | ProxyAPI |
| `TTS_PROVIDER` | `polza`, `proxyapi` или `speechkit` | маршрут audio, если это не SpeechKit |

SpeechKit (`TTS_PROVIDER=speechkit`) ходит в Yandex TTS v3 и в эту схему fallback не входит. Нужны `YC_SPEECHKIT_API_KEY` и `YC_FOLDER_ID`.

Картинки на Polza:

- `openai/gpt-image-2.6-flare` — `aspect_ratio` и пиксельный `size`. Поле `image_resolution` этот id не принимает (HTTP 400). Точная сетка нестандартной пропорции может отличаться от запрошенной. Прежнее поведение ProxyAPI: `IMAGE_PROVIDER=proxyapi`.
- FLUX, Qwen и Nano Banana — `aspect_ratio` и `image_resolution`, без `quality`.
- `qwen/qwen-image-2.1-pro` на Polza уходит как `qwen/image-2.1`.
- Референсы — base64. Create всегда с `async: true`, статус — только `GET /v1/media/{id}` (иначе обрыв sync-POST теряет оплаченный файл без id).
- Апстрим картинок пиннится `POLZA_UPSTREAM_ONLY` (по умолчанию `OpenAI`). Потолок цены — `POLZA_MAX_PRICE_IMAGE_RUB` (0 снимает потолок). Для token pricing поле `max_price.image` не отправляется: Polza отвечает 400.
- Бот скачивает результат и отдаёт в MAX байтами. Ссылка провайдера в чат не уходит.

Ожидание картинки — `POLZA_TOTAL_WAIT` секунд (240), опрос раз в `POLZA_POLL_INTERVAL` (4). Видео ждёт не меньше `max(POLZA_TOTAL_WAIT, 600)`.


## Каталог моделей

Кнопки бота берут списки из `app/llm/models_config.py`, каталог провайдера на каждое нажатие не запрашивается. Пустой выбор в профиле — модель из окружения.

Текст: `deepseek/deepseek-v4.1-flash-1017` (дефолт `TEXT_MODEL`), `google/gemini-3.8-flash`, `google/gemini-4-argon`, `anthropic/claude-sonnet-5-5` (на Polza id `anthropic/claude-sonnet-5.5`), `openai/gpt-6-luna`, `openai/gpt-6.1-terra`, `openai/gpt-6-sol`, `qwen/qwen4-max`.

Картинки: `openai/gpt-image-2.6-flare` (дефолт генерации и правки), `black-forest-labs/flux-3-image-klein`, `black-forest-labs/flux-3-image`, `qwen/qwen-image-2.1-pro`, `google/gemini-nano-banana-2.1`.

Озвучка: `openai/gpt-4o-mini-tts` (голоса alloy, verse, nova, shimmer) и `yandex/speechkit`. STT по умолчанию — `openai/whisper-large-v3`. Видео — `bytedance/seedance-2.0`, на Polza это `bytedance/seedance-2`.

Роутер фото по умолчанию — `PHOTO_ROUTER_MODEL=deepseek/deepseek-v4.1-flash-1017` с выключенным рассуждением (`effort=none`). Он возвращает JSON: правка, новая картинка, разбор или вопрос. Порог уверенности `PHOTO_ROUTER_CONFIDENCE=0.55`. Уточнений не больше `PHOTO_MAX_CLARIFY_ROUNDS` (2). После правки или генерации персона коротко подтверждает результат (`PHOTO_CONFIRM_MODE=A`); `C` отвечает шаблоном и модель не вызывает. `PHOTO_ROUTER_FAST_PATH=1` пропускает роутер и сразу правит фото — в production бот пишет предупреждение, для обычной работы оставьте 0.

Альбом собирается в процессе бота (`ALBUM_DEBOUNCE_SECONDS=1.2`), не больше `MAX_ALBUM_ITEMS` (5) и `MAX_ALBUM_TOTAL_MB` (20). Метаданные фото дублируются в Redis, чтобы второй процесс мог дописать тот же `media_group_id`. Ожидание подписи к фото живёт `PHOTO_PENDING_TTL_SECONDS` (900).

