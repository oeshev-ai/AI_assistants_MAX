# Метрики и наблюдаемость

> Вынесено из README без изменений. Обзор и быстрый старт — в [README](../README.md).

## Метрики

Счётчики, которые имеет смысл смотреть:

- `llm_spend_usd_total{kind}` — расход по виду вызова (chat, image, stt, tts, video).
- `llm_cost_usd_total{kind,provider,model,source}` — тот же расход с разрезом. `source`: `cost_rub`, `usage`, `table`, `flat`.
  Алерт на дрейф калибровки денег: доля оценок `table|flat` против факта `cost_rub` по окну 1ч — `(sum(increase(llm_cost_usd_total{source=~"table|flat"}[1h])) / sum(increase(llm_cost_usd_total{source=~"cost_rub|table|flat"}[1h]))) > 0.35` при объёме `> 5 USD` за час (см. `deploy/prometheus/alerts.yml`).
- `llm_daily_budget_remaining_usd` — остаток глобального дневного потолка, если он задан.
- `provider_fallback_total{from,to,reason}` — уход на запасной провайдер.
- `api_calls_total`, `api_latency_seconds`, `errors_total` — внешние вызовы, метка `service` равна id провайдера (`polza` или `proxyapi`).
- `message_processing_seconds`, `active_users`.
- `redis_memory_bytes{role}` — `used_memory`. `state` — чаты и лимиты, `queue` — медиа очереди.
- `redis_maxmemory_bytes{role}` — потолок из `INFO memory`. Алерт заполнения: `redis_memory_bytes / redis_maxmemory_bytes > 0.8` при `redis_maxmemory_bytes > 0`.
- `arq_enqueue_failed_total{task}` — очередь не приняла задачу до платного вызова. `increase(...[5m]) > 0`.
- `redis_evicted_keys{role="state"}` — сколько ключей выселил инстанс состояния. `delta(...[5m]) > 0` значит потолок режет чаты и лимиты. На очереди с `noeviction` этот счётчик стоит на нуле.

Логи — JSON structlog. Секреты и пароль в Redis URL в них не пишутся.

