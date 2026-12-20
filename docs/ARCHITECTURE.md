# Архитектура

> Вынесено из README без изменений. Обзор и быстрый старт — в [README](../README.md).

## Как устроен код

```text
app/
  bot/          handlers/ по доменам, screens/ — клавиатуры и тексты, транспорт MAX
  llm/          клиент Polza и ProxyAPI, модели, картинки, аудио, видео, tools
  media/        загрузка больших файлов, ffmpeg, проверка сигнатуры файла
  storage/      персоны, темы, пресеты, сессии upload, S3
  infra/        бюджет, лимиты, breaker, метрики, health, очередь arq
bot.py          тонкая обёртка, то же что python -m app.bot
worker.py       точка входа arq: worker.WorkerSettings
```

Запрос идёт так: хендлер → активная персона и тема → `AssistAIClient` → провайдер. Картинки, TTS и STT при `ARQ_ENABLED=1` ставит в очередь процесс бота, считает их воркер. Чат остаётся в процессе бота.

Диалоги живут в `TopicHistoryStorage` (`TOPIC_TTL_DAYS`, по умолчанию 30). Обрезка ленты — `app/storage/message_trim.py`. `RedisConfig` в `app/storage/redis_config.py` задаёт только `REDIS_URL` для профилей персон. `create_topic_storage` и `create_assistant_storage` в production без живого Redis завершают процесс; вне production пустой или недоступный URL оставляет память процесса.

Снятые id моделей (`gpt-image-1.5`, `qwen3.8-max`, `eleven-multilingual-v2` и остальные из таблиц в `app/llm/models_config.py`) при чтении профиля из Redis переписываются на актуальные и сразу сохраняются обратно. Следующее чтение уже не логирует алиас. Выключить подмену: `IMAGE_LEGACY_ALIASES=0`, `TEXT_LEGACY_ALIASES=0`, `TTS_LEGACY_ALIASES=0`.

