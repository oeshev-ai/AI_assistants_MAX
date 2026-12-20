# AI Assistants MAX — ассистент для мессенджера MAX

> Тот же продуктовый ассистент, что и в Telegram-версии, но на самописном транспорте к Bot API MAX: long polling для разработки, webhook для прода.

[![CI](https://github.com/oeshev-ai/AI_assistants_MAX/actions/workflows/ci.yml/badge.svg)](https://github.com/oeshev-ai/AI_assistants_MAX/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11-blue)
![License](https://img.shields.io/badge/license-MIT-green)

**Демо:** ⟨ссылка на бота в MAX⟩ · **Telegram-версия:** [AI_assistants](https://github.com/oeshev-ai/AI_assistants) · **VK-версия:** [AI_assistants_VK](https://github.com/oeshev-ai/AI_assistants_VK)

![демо](docs/screenshots/demo.gif)  ![память](docs/screenshots/memory.gif)

## Задача

Аудитория уходит в MAX, а бот там не работает: готовые библиотеки сырые, у площадки свои требования к webhook, подписи секретов и лимитам тела запроса. Форкать всю продуктовую логику под каждый мессенджер — значит утроить стоимость поддержки.

## Решение

- **Свой транспорт MAX** (`platform-api2.max.ru`): long polling и webhook, приём апдейтов, отправка текста и медиа байтами.
- **Продуктовая часть общая с Telegram-версией**: персоны и темы, стриминг, function calling, погода/курсы/веб-поиск, картинки и видео, голос, долговременная память на pgvector.
- **Меню площадки**: `/start`, `/help`, `/menu`, `/cancel`, кнопки «Персоны», «Темы», «Настройки».
- **Большие файлы** — одноразовая HTTPS-страница загрузки в Object Storage, дальше STT.

## Результат

- Перенос ассистента на новую площадку стоил слоя транспорта, а не переписывания продукта.
- Обновления логики выкатываются сразу на все площадки, поддержка не дорожает кратно числу каналов.
- Webhook отвечает `200` сразу и обрабатывает апдейт в фоне — площадка не получает таймаут и не снимает подписку.

## Чем отличается инженерно

- **Безопасный webhook.** Секрет в заголовке `X-Max-Bot-Api-Secret` сверяется в constant-time, чужой секрет → `404`; тело ограничено 2 МиБ и на nginx, и в приложении.
- **Режимы не дерутся.** При старте в polling бот снимает webhook-подписки.
- **Осознанные лимиты nginx.** `limit_req` 50 r/s с burst 100 на IP; отказы nginx видны в access-логе, а не в метриках приложения — это описано в runbook.
- **Общая инфраструктура с Telegram-версией.** Бюджеты с резервированием, circuit breaker и один fallback, два Redis (`volatile-ttl` / `noeviction`), arq-воркер, Prometheus, Sentry.
- **Fail-fast в production.** Пустой allowlist, нулевые бюджеты, недоступный Redis/Postgres или не поднявшаяся очередь — процесс не стартует.

## Быстрый старт

```bash
cp .env.example .env      # MAX_BOT_TOKEN, POLZA_API_KEY, PROXYAPI_API_KEY
docker compose up -d --build
```

Для Compose: `MAX_ALLOWED_USER_IDS`, `LLM_USER_DAILY_BUDGET_USD`. Очередь — `--profile arq`, память — `--profile memory`.

Прод-режим:

```
MAX_UPDATE_MODE=webhook
MAX_WEBHOOK_SECRET=<5–256 символов A-Za-z0-9_->
MAX_WEBHOOK_URL=https://⟨домен⟩/max/webhook
```

## Как устроен

```
app/bot/      handlers, screens и транспорт MAX
app/llm/      провайдеры, модели, медиа, tools
app/storage/  персоны, темы, история, upload-сессии
app/infra/    бюджет, лимиты, breaker, метрики, health, очередь
```

Транспорт изолирован от продуктовой логики: сценарии не знают, из какого мессенджера пришёл апдейт.

## Документация

| Файл | Содержание |
| --- | --- |
| [docs/TRANSPORT.md](docs/TRANSPORT.md) | Bot API MAX, polling и webhook, секрет, лимиты тела, nginx |
| [docs/PROVIDERS.md](docs/PROVIDERS.md) | Провайдеры, fallback, каталог моделей |
| [docs/LIMITS.md](docs/LIMITS.md) | Бюджеты, лимиты, учёт стоимости |
| [docs/MEMORY.md](docs/MEMORY.md) | Факты и файлы, cron очистки |
| [docs/DEPLOY.md](docs/DEPLOY.md) | CI, образ по SHA, деплой по SSH, откат, бэкапы |
| [docs/OBSERVABILITY.md](docs/OBSERVABILITY.md) | Метрики и алерты |

## Тесты и CI

```bash
ruff check . && ruff format --check .
mypy app bot.py worker.py --ignore-missing-imports
pytest tests/ -v
```

## Ограничения

- Возможности медиа у MAX отличаются от Telegram: часть файлов уходит документом.
- Один процесс бота; масштабирование — через вынос состояния альбомов.
- Транспорт написан под текущую версию API площадки и требует сопровождения при её изменениях.

## Контакт

Telegram: [@OEShevchenko](https://t.me/OEShevchenko) · Email: oeshevip@yandex.ru