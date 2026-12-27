# Import graph and leaks

Граф построен AST-обходом без импорта проектов. Слои: transport = `app.max`/`app.vk`/`aiogram` + text helpers; product = llm/memory/storage/infra/media/config; orchestration/bot-ui = `app.bot`.

## Repo `tg`

- modules: 125
- cycles: 3
- verdict counts:
  - cycle: 3
  - leak-product-to-transport-or-bot: 8
  - leak-transport-to-bot-ui: 1
  - scenario-to-transport: 48

### Product-layer leaks

- `app/llm/image_ops.py` (llm): `app.bot.image_retry`@310
- `app/llm/vision.py` (llm): `aiogram`@11, `aiogram.types`@12
- `app/media/media_tools.py` (media): `app.bot.models`@822, `app.bot.image_retry`@245, `app.bot.video_retry`@510
- `app/memory/save_offer.py` (memory): `aiogram.types`@113, `aiogram.types`@169

### Transport → bot-ui / orchestration

- `app/bot/telegram_format.py:12` imports `app.bot.telegram_text`

### Transport → product (expected, recorded)

0 import sites.


### Scenario (bot-ui/orchestration) → platform transport

48 import sites.

- `app/bot/constants.py`: `aiogram`@22, `aiogram.client.session.aiohttp`@23, `aiogram.dispatcher.middlewares.base`@24, `aiogram.exceptions`@25, `aiogram.filters`@26, `aiogram.fsm.context`@27, `aiogram.fsm.state`@28, `aiogram.fsm.storage.base`@29, `aiogram.fsm.storage.memory`@30, `aiogram.methods`@31, `aiogram.methods.base`@32, `aiogram.types`@33
- `app/bot/file_retry.py`: `aiogram`@9, `aiogram.exceptions`@10, `aiogram.types`@11
- `app/bot/handlers/demo_pass.py`: `aiogram.types`@9
- `app/bot/handlers/memory.py`: `aiogram.types`@7
- `app/bot/handlers/photo.py`: `aiogram.types`@7
- `app/bot/handlers/register.py`: `aiogram`@5, `aiogram.filters`@6
- `app/bot/image_retry.py`: `aiogram`@10, `aiogram.exceptions`@11, `aiogram.types`@12
- `app/bot/main.py`: `aiogram.fsm.storage.redis`@162
- `app/bot/middleware.py`: `aiogram`@9, `aiogram.types`@10
- `app/bot/photo_flow.py`: `aiogram.exceptions`@241
- `app/bot/runtime.py`: `aiogram.exceptions`@9, `aiogram.types`@10, `aiogram.exceptions`@896, `aiogram.exceptions`@913, `aiogram.methods`@978, `aiogram.exceptions`@1355, `aiogram.exceptions`@1434, `aiogram.exceptions`@1617, `aiogram.exceptions`@1736, `aiogram.exceptions`@3245, `aiogram.exceptions`@2491, `aiogram.exceptions`@3316, `aiogram.exceptions`@1483, `aiogram.exceptions`@1527, `aiogram.exceptions`@1553, `aiogram.exceptions`@1573
- `app/bot/screens/memory.py`: `aiogram.types`@7
- `app/bot/states.py`: `aiogram.fsm.state`@5
- `app/bot/video_retry.py`: `aiogram`@11, `aiogram.exceptions`@12, `aiogram.types`@13

### Cycles

- size 3: app.infra.access, app.infra.envparse, app.infra.settings
- size 2: app.storage.s3_endpoint, app.storage.s3_storage
- size 76: app.bot, app.bot.constants, app.bot.demo_policy, app.bot.file_retry, app.bot.handlers, app.bot.handlers.assistants, app.bot.handlers.chat, app.bot.handlers.commands, app.bot.handlers.demo_pass, app.bot.handlers.media, app.bot.handlers.memory, app.bot.handlers.memory_files … +64

### Internal adjacency

```
app.bot -> app.bot.main
app.bot.__main__ -> app.bot.main
app.bot.album -> app.infra.settings
app.bot.constants -> app.bot.states, app.bot.telegram_text, app.infra.cost_tracker, app.infra.health_server, app.infra.job_queue, app.infra.logging_setup, app.infra.metrics, app.infra.rate_limiter, app.infra.security, app.infra.settings, app.llm.assist_ai, app.llm.errors, app.llm.image_ops, app.llm.models_config, app.llm.speechkit_tts, app.llm.vision, app.media.media_tools, app.media.media_utils, app.media.upload_server, app.storage.assistant_presets, app.storage.assistant_storage, app.storage.persona_icons, app.storage.redis_config, app.storage.s3_storage, app.storage.topic_history, app.storage.upload_sessions
app.bot.demo_policy -> app.bot.constants, app.infra.demo_pass
app.bot.file_retry -> app.bot.runtime, app.storage.file_delivery, app.storage.s3_storage
app.bot.handlers -> app.bot.handlers.register
app.bot.handlers.assistants -> app.bot, app.bot.constants, app.bot.screens, app.bot.states, app.infra.demo_pass, app.infra.security
app.bot.handlers.chat -> app.bot, app.bot.album, app.bot.constants, app.bot.handlers.photo, app.bot.middleware, app.bot.photo_flow, app.infra.cost_tracker, app.memory.save_offer, app.storage.pending_media
app.bot.handlers.commands -> app.bot, app.bot.album, app.bot.constants, app.bot.handlers.memory, app.bot.handlers.memory_files, app.bot.screens.demo_fixtures, app.bot.states, app.infra.demo_pass, app.infra.settings, app.storage.pending_media
app.bot.handlers.demo_pass -> app.bot, app.bot.constants, app.bot.screens.demo_fixtures, app.bot.screens.demo_pass, app.infra.access, app.infra.demo_pass, app.infra.metrics, app.infra.settings
app.bot.handlers.media -> app.bot, app.bot.album, app.bot.constants, app.bot.handlers.memory_files, app.bot.handlers.photo, app.bot.middleware, app.bot.photo_routing, app.bot.states, app.infra.settings, app.memory.parse, app.memory.save_offer, app.storage.pending_media
app.bot.handlers.memory -> app.bot, app.bot.constants, app.bot.handlers.memory_files, app.bot.models, app.bot.screens, app.bot.screens.demo_fixtures, app.bot.states, app.infra.demo_pass, app.infra.metrics, app.infra.settings, app.llm.assist_ai, app.memory.embeddings, app.memory.extractor, app.memory.storage
app.bot.handlers.memory_files -> app.bot, app.bot.constants, app.bot.handlers.memory, app.bot.handlers.photo, app.bot.models, app.bot.screens, app.bot.screens.demo_fixtures, app.bot.screens.memory, app.bot.states, app.infra.demo_pass, app.infra.metrics, app.infra.settings, app.llm.assist_ai, app.memory.cleanup, app.memory.extract_jobs, app.memory.file_facts, app.memory.file_storage, app.memory.parse, app.memory.save_flow, app.memory.save_offer, app.memory.storage, app.storage.s3_storage
app.bot.handlers.photo -> app.bot, app.bot.album, app.bot.constants, app.bot.photo_flow, app.storage.pending_media
app.bot.handlers.presets -> app.bot, app.bot.constants, app.bot.screens, app.bot.screens.demo_fixtures, app.bot.states, app.infra.demo_pass, app.storage.assistant_presets, app.storage.assistant_storage
app.bot.handlers.register -> app.bot, app.bot.constants, app.bot.handlers.assistants, app.bot.handlers.chat, app.bot.handlers.commands, app.bot.handlers.demo_pass, app.bot.handlers.media, app.bot.handlers.memory, app.bot.handlers.memory_files, app.bot.handlers.presets, app.bot.handlers.settings, app.bot.handlers.topics
app.bot.handlers.settings -> app.bot, app.bot.constants, app.bot.screens, app.llm.video_settings
app.bot.handlers.topics -> app.bot, app.bot.constants, app.bot.screens, app.bot.screens.demo_fixtures, app.bot.states, app.infra.demo_pass, app.infra.demo_sandbox, app.infra.metrics
app.bot.image_retry -> app.bot.file_retry, app.bot.photo_pacer, app.bot.runtime, app.infra.job_queue, app.llm.errors, app.storage.image_delivery
app.bot.main -> app.bot, app.bot.album, app.bot.constants, app.bot.file_retry, app.bot.handlers, app.bot.handlers.demo_pass, app.bot.image_retry, app.bot.middleware, app.bot.video_retry, app.infra.access, app.infra.demo_pass, app.infra.logging_setup, app.infra.security, app.infra.settings, app.media.upload_server, app.memory.extract_jobs, app.memory.file_storage, app.memory.notices, app.memory.retrieve, app.memory.search_tool, app.memory.storage, app.storage.file_delivery, app.storage.image_delivery, app.storage.pending_media, app.storage.video_delivery
app.bot.middleware -> app.bot.demo_policy, app.bot.screens.demo_fixtures, app.bot.screens.demo_pass, app.infra.access, app.infra.demo_pass, app.infra.metrics, app.infra.settings
app.bot.models -> app.bot.constants, app.bot.telegram_text, app.infra.demo_pass, app.infra.settings, app.llm.models_config
app.bot.photo_flow -> app.bot, app.bot.handlers.photo, app.bot.image_retry, app.bot.photo_router, app.bot.photo_routing, app.bot.video_retry, app.infra.cost_tracker, app.infra.image_gate, app.infra.job_queue, app.infra.rate_limiter, app.infra.security, app.infra.settings, app.llm.errors, app.llm.image_ops, app.llm.media_api, app.llm.video_settings, app.llm.vision, app.media.media_tools, app.storage.assistant_storage, app.storage.pending_media
app.bot.photo_pacer -> app.bot.runtime
app.bot.photo_router -> app.llm.assist_ai, app.llm.errors, app.llm.vision
app.bot.runtime -> app.bot, app.bot.constants, app.bot.file_retry, app.bot.image_retry, app.bot.middleware, app.bot.models, app.bot.photo_pacer, app.bot.screens, app.bot.screens.demo_fixtures, app.bot.screens.demo_pass, app.bot.states, app.bot.telegram_format, app.bot.telegram_text, app.bot.video_retry, app.infra.cost_tracker, app.infra.demo_pass, app.infra.demo_sandbox, app.infra.metrics, app.infra.rate_limiter, app.infra.settings, app.llm.context, app.llm.media_api, app.llm.video_settings, app.media.file_magic, app.media.media_utils, app.memory.embeddings, app.memory.extract_jobs, app.memory.extractor, app.storage.assistant_presets, app.storage.message_trim, app.storage.s3_storage
app.bot.screens -> app.bot.screens.assistants, app.bot.screens.demo_pass, app.bot.screens.draft, app.bot.screens.memory, app.bot.screens.presets, app.bot.screens.settings, app.bot.screens.topics
app.bot.screens.assistants -> app.bot, app.bot.constants
app.bot.screens.demo_fixtures -> app.bot, app.bot.constants, app.bot.screens.assistants, app.bot.screens.demo_pass, app.infra.demo_pass, app.infra.demo_sandbox, app.storage.assistant_presets, app.storage.assistant_storage
app.bot.screens.demo_pass -> app.bot.constants, app.infra.demo_pass, app.infra.settings
app.bot.screens.draft -> app.bot, app.bot.constants
app.bot.screens.memory -> app.bot.models, app.bot.telegram_text, app.infra.settings, app.memory.file_errors, app.memory.storage
app.bot.screens.presets -> app.bot, app.bot.constants, app.bot.telegram_text, app.llm.models_config
app.bot.screens.settings -> app.bot, app.bot.constants, app.infra.settings, app.llm.video_settings
app.bot.screens.topics -> app.bot, app.bot.constants
app.bot.telegram_format -> app.bot.telegram_text
app.bot.video_retry -> app.bot.runtime, app.llm.errors, app.llm.media_api, app.storage.video_delivery
app.infra.access -> app.infra.settings
app.infra.cost_tracker -> app.infra.access, app.infra.demo_pass, app.infra.metrics, app.infra.settings, app.llm.providers
app.infra.demo_pass -> app.infra.demo_sandbox, app.infra.settings, app.storage.assistant_presets
app.infra.demo_sandbox -> app.infra.demo_pass, app.infra.settings
app.infra.envparse -> app.infra.access, app.infra.settings
app.infra.health_server -> app.infra.metrics, app.infra.settings
app.infra.image_gate -> app.infra.rate_limiter
app.infra.job_queue -> app.infra.cost_tracker, app.infra.metrics, app.infra.settings, app.llm.errors, app.llm.media_api
app.infra.metrics -> app.infra.job_queue, app.infra.settings
app.infra.rate_limiter -> app.infra.access, app.infra.demo_pass, app.infra.metrics, app.infra.settings
app.infra.settings -> app.infra.access, app.infra.db_url, app.infra.envparse
app.infra.worker -> app.infra.access, app.infra.cost_tracker, app.infra.demo_pass, app.infra.job_queue, app.infra.logging_setup, app.infra.settings, app.llm.assist_ai, app.memory.cleanup, app.memory.file_facts, app.memory.file_storage, app.memory.ingest, app.storage.s3_storage
app.llm.assist_ai -> app.llm.builtin_tools, app.llm.chat_runtime, app.llm.config, app.llm.errors, app.llm.image_ops, app.llm.media_api, app.llm.openweather, app.llm.providers, app.llm.search_tool, app.llm.tooling, app.media.media_tools
app.llm.builtin_tools -> app.llm.exchangerate, app.llm.openweather, app.llm.tooling
app.llm.chat_runtime -> app.infra.cost_tracker, app.infra.demo_pass, app.infra.metrics, app.infra.settings, app.llm.context, app.llm.errors, app.llm.models_config, app.llm.providers, app.llm.tooling, app.llm.transport, app.memory.retrieve, app.storage.message_trim
app.llm.config -> app.infra.envparse, app.infra.settings, app.llm.media_api, app.llm.models_config, app.llm.providers, app.llm.speechkit_tts
app.llm.context -> app.infra.settings
app.llm.exchangerate -> app.infra.circuit_breaker, app.infra.metrics
app.llm.image_ops -> app.bot.image_retry, app.infra.circuit_breaker, app.infra.cost_tracker, app.infra.image_gate, app.infra.job_queue, app.infra.metrics, app.infra.rate_limiter, app.infra.security, app.llm, app.llm.assist_ai, app.llm.errors, app.llm.providers, app.llm.tooling, app.llm.transport, app.media.media_tools, app.media.media_utils, app.storage.upload_sessions
app.llm.media_api -> app.infra.circuit_breaker, app.infra.cost_tracker, app.infra.metrics, app.infra.security, app.llm, app.llm.errors, app.llm.models_config, app.llm.providers, app.llm.speechkit_tts, app.llm.transport
app.llm.models_config -> app.infra.settings
app.llm.openweather -> app.infra.circuit_breaker, app.infra.metrics, app.infra.settings
app.llm.polza_media -> app.infra.cost_tracker, app.infra.settings, app.llm.errors, app.llm.providers, app.media.media_utils
app.llm.providers -> app.infra.access, app.infra.settings
app.llm.search_tool -> app.llm.tooling
app.llm.speechkit_tts -> app.infra.envparse, app.infra.settings
app.llm.tooling -> app.infra.demo_pass
app.llm.transport -> app.infra.circuit_breaker, app.infra.metrics, app.llm.config, app.llm.errors, app.llm.openweather, app.llm.providers
app.media.file_magic -> app.media.media_utils
app.media.media_tools -> app.bot.image_retry, app.bot.models, app.bot.video_retry, app.infra.cost_tracker, app.infra.image_gate, app.infra.job_queue, app.infra.rate_limiter, app.infra.security, app.llm.assist_ai, app.llm.errors, app.llm.image_ops, app.llm.media_api, app.llm.tooling, app.llm.video_settings, app.media.media_utils, app.media.upload_server, app.storage.upload_sessions
app.media.upload_server -> app.infra.rate_limiter, app.infra.settings, app.media.file_magic, app.storage.s3_storage, app.storage.upload_sessions
app.memory.cleanup -> app.infra.cost_tracker, app.infra.metrics, app.infra.settings, app.memory.file_storage, app.memory.storage
app.memory.embeddings -> app.infra.cost_tracker, app.infra.metrics, app.infra.settings, app.llm, app.llm.assist_ai, app.llm.errors, app.llm.providers
app.memory.extract_jobs -> app.infra.demo_pass, app.infra.metrics, app.infra.settings, app.llm.assist_ai, app.memory.extractor, app.memory.storage
app.memory.extractor -> app.infra.cost_tracker, app.infra.demo_pass, app.infra.metrics, app.infra.rate_limiter, app.infra.settings, app.llm.assist_ai, app.llm.errors, app.memory.embeddings, app.memory.storage
app.memory.file_facts -> app.infra.cost_tracker, app.infra.job_queue, app.infra.metrics, app.infra.rate_limiter, app.infra.settings, app.llm.assist_ai, app.llm.errors, app.memory.embeddings, app.memory.extract_jobs, app.memory.extractor, app.memory.file_storage, app.memory.notices, app.memory.storage
app.memory.file_storage -> app.infra.metrics, app.infra.settings, app.memory.storage
app.memory.ingest -> app.infra.cost_tracker, app.infra.demo_pass, app.infra.metrics, app.infra.settings, app.llm.vision, app.memory.chunking, app.memory.embeddings, app.memory.file_storage, app.memory.parse, app.memory.vision
app.memory.notices -> app.memory.cleanup, app.memory.file_errors, app.memory.file_facts, app.memory.file_storage
app.memory.rerank -> app.infra.cost_tracker, app.infra.metrics, app.infra.settings, app.memory.file_storage
app.memory.retrieve -> app.infra.cost_tracker, app.infra.demo_pass, app.infra.metrics, app.infra.settings, app.llm.assist_ai, app.llm.errors, app.memory.embeddings, app.memory.extract_jobs, app.memory.extractor, app.memory.storage
app.memory.save_flow -> app.infra.cost_tracker, app.infra.demo_pass, app.infra.job_queue, app.infra.metrics, app.infra.rate_limiter, app.infra.settings, app.llm.assist_ai, app.memory.embeddings, app.memory.file_errors, app.memory.file_storage, app.memory.ingest, app.memory.notices, app.memory.parse, app.memory.save_offer
app.memory.save_offer -> app.infra.settings, app.memory.file_storage, app.memory.parse
app.memory.search -> app.infra.metrics, app.infra.settings, app.memory.file_storage, app.memory.rerank, app.memory.turn_budget
app.memory.search_tool -> app.infra.cost_tracker, app.infra.settings, app.llm.assist_ai, app.llm.tooling, app.memory.embeddings, app.memory.extract_jobs, app.memory.file_storage, app.memory.retrieve, app.memory.search
app.memory.storage -> app.infra.metrics, app.infra.settings, app.memory.migrate
app.memory.vision -> app.infra.cost_tracker, app.infra.settings, app.llm.errors, app.llm.vision, app.memory.extractor
app.storage.assistant_presets -> app.llm.image_ops, app.llm.models_config, app.llm.speechkit_tts, app.storage.assistant_storage, app.storage.persona_icons
app.storage.assistant_storage -> app.infra.access, app.llm.models_config, app.llm.video_settings, app.storage.persona_icons, app.storage.redis_config
app.storage.file_delivery -> app.storage.image_delivery, app.storage.redis_await
app.storage.image_delivery -> app.llm.media_api, app.storage.redis_await
app.storage.message_trim -> app.llm.context
app.storage.pending_media -> app.infra.access, app.infra.settings
app.storage.redis_config -> app.infra.settings
app.storage.s3_endpoint -> app.infra.access, app.storage.s3_storage
app.storage.s3_storage -> app.infra.settings, app.storage.s3_endpoint
app.storage.topic_history -> app.infra.access, app.infra.settings, app.storage.message_trim
app.storage.video_delivery -> app.llm.media_api, app.storage.image_delivery, app.storage.redis_await
bot -> app.bot.main
worker -> app.infra.worker
```

## Repo `max`

- modules: 152
- cycles: 4
- verdict counts:
  - cycle: 4
  - leak-product-to-transport-or-bot: 6
  - scenario-to-transport: 50
  - transport-internal: 8

### Product-layer leaks

- `app/llm/image_tool.py` (llm): `app.bot.image_retry`@150
- `app/media/media_tools.py` (media): `app.bot.models`@842, `app.bot.image_retry`@248, `app.bot.video_retry`@513
- `app/memory/save_offer.py` (memory): `app.max.types`@114, `app.max.types`@169

### Transport → bot-ui / orchestration

None.

### Transport → product (expected, recorded)

0 import sites.


### Scenario (bot-ui/orchestration) → platform transport

50 import sites.

- `app/bot/constants.py`: `app.max.dispatcher`@66, `app.max.errors`@67, `app.max.filters`@68, `app.max.fsm`@69, `app.max.types`@70
- `app/bot/file_retry.py`: `app.max.errors`@10, `app.max.types`@11
- `app/bot/handlers/media.py`: `app.max.types`@38
- `app/bot/handlers/memory.py`: `app.max.types`@21
- `app/bot/handlers/register.py`: `app.max.dispatcher`@132, `app.max.filters`@133
- `app/bot/image_retry.py`: `app.max.errors`@12, `app.max.types`@13
- `app/bot/main.py`: `app.max.client`@56, `app.max.errors`@57, `app.max.fsm`@58, `app.max.types`@59, `app.max.webhook`@692, `app.max.webhook`@414, `app.max.webhook`@499
- `app/bot/middleware.py`: `app.max.dispatcher`@11, `app.max.types`@12
- `app/bot/nav_screens.py`: `app.max.types`@67
- `app/bot/outbound_media.py`: `app.max.errors`@57, `app.max.errors`@172, `app.max.errors`@248, `app.max.errors`@466, `app.max.errors`@591, `app.max.errors`@302, `app.max.errors`@364, `app.max.errors`@389, `app.max.errors`@419
- `app/bot/photo_flow.py`: `app.max.errors`@241
- `app/bot/screens/memory.py`: `app.max.types`@9
- `app/bot/selection_notice.py`: `app.max.types`@13
- `app/bot/states.py`: `app.max.fsm`@5
- `app/bot/text_delivery.py`: `app.max.errors`@59, `app.max.errors`@136
- `app/bot/transcript_delivery.py`: `app.max.errors`@46, `app.max.errors`@145, `app.max.errors`@162
- `app/bot/ui_chrome.py`: `app.max.types`@55, `app.max.errors`@110, `app.max.errors`@332, `app.max.errors`@207
- `app/bot/upload_flow.py`: `app.max.errors`@85, `app.max.types`@86, `app.max.errors`@419
- `app/bot/video_retry.py`: `app.max.errors`@14, `app.max.types`@15

### Cycles

- size 3: app.infra.access, app.infra.envparse, app.infra.settings
- size 10: app.infra.job_queue, app.infra.metrics, app.llm.audio_api, app.llm.config, app.llm.media_api, app.llm.media_call, app.llm.media_cdn, app.llm.openweather, app.llm.transport, app.llm.video_api
- size 2: app.storage.s3_endpoint, app.storage.s3_storage
- size 59: app.bot, app.bot.chat_turn, app.bot.constants, app.bot.file_retry, app.bot.handlers, app.bot.handlers.assistants, app.bot.handlers.chat, app.bot.handlers.commands, app.bot.handlers.media, app.bot.handlers.memory, app.bot.handlers.memory_files, app.bot.handlers.photo … +47

### Internal adjacency

```
app.bot -> app.bot.main, app.python_version
app.bot.__main__ -> app.bot.main, app.python_version
app.bot.album -> app.infra.settings
app.bot.chat_turn -> app.bot, app.bot.constants, app.bot.held_av, app.bot.history_prep, app.bot.max_text, app.bot.models, app.bot.outbound_media, app.bot.text_delivery, app.bot.ui_chrome, app.llm.video_settings, app.memory.extract_jobs
app.bot.constants -> app.bot.max_text, app.bot.states, app.infra.cost_tracker, app.infra.health_server, app.infra.job_queue, app.infra.logging_setup, app.infra.metrics, app.infra.rate_limiter, app.infra.security, app.infra.settings, app.llm.assist_ai, app.llm.errors, app.llm.image_ops, app.llm.models_config, app.llm.speechkit_tts, app.llm.vision, app.media.media_tools, app.media.media_utils, app.media.upload_server, app.storage.assistant_presets, app.storage.assistant_storage, app.storage.persona_icons, app.storage.redis_config, app.storage.s3_storage, app.storage.topic_history, app.storage.upload_sessions
app.bot.file_retry -> app.bot.runtime, app.storage.file_delivery, app.storage.s3_storage
app.bot.handlers -> app.bot.handlers.register
app.bot.handlers.assistants -> app.bot, app.bot.constants, app.bot.screens, app.bot.selection_notice, app.bot.states, app.infra.security
app.bot.handlers.chat -> app.bot, app.bot.album, app.bot.constants, app.bot.handlers.photo, app.bot.photo_flow, app.infra.cost_tracker, app.memory.save_offer, app.storage.pending_media
app.bot.handlers.commands -> app.bot, app.bot.album, app.bot.constants, app.bot.handlers.memory, app.bot.handlers.memory_files, app.bot.held_av, app.bot.states, app.infra.settings, app.memory.file_storage, app.memory.storage, app.storage.pending_media
app.bot.handlers.media -> app.bot, app.bot.album, app.bot.constants, app.bot.handlers.memory_files, app.bot.handlers.photo, app.bot.photo_routing, app.bot.states, app.infra.settings, app.memory.parse, app.memory.save_offer, app.storage.pending_media
app.bot.handlers.memory -> app.bot, app.bot.constants, app.bot.handlers.memory_files, app.bot.models, app.bot.screens, app.bot.states, app.infra.settings, app.llm.assist_ai, app.memory.embeddings, app.memory.extractor, app.memory.storage
app.bot.handlers.memory_files -> app.bot, app.bot.constants, app.bot.handlers.memory, app.bot.handlers.photo, app.bot.models, app.bot.screens, app.bot.screens.memory, app.bot.states, app.infra.settings, app.llm.assist_ai, app.memory.cleanup, app.memory.extract_jobs, app.memory.file_facts, app.memory.file_storage, app.memory.parse, app.memory.save_flow, app.memory.save_offer, app.memory.storage, app.storage.s3_storage
app.bot.handlers.photo -> app.bot, app.bot.album, app.bot.constants, app.bot.photo_flow, app.storage.pending_media
app.bot.handlers.presets -> app.bot, app.bot.constants, app.bot.screens, app.storage.assistant_presets, app.storage.assistant_storage
app.bot.handlers.register -> app.bot, app.bot.constants, app.bot.handlers.assistants, app.bot.handlers.chat, app.bot.handlers.commands, app.bot.handlers.media, app.bot.handlers.memory, app.bot.handlers.memory_files, app.bot.handlers.presets, app.bot.handlers.settings, app.bot.handlers.topics
app.bot.handlers.settings -> app.bot, app.bot.constants, app.bot.screens, app.llm.video_settings
app.bot.handlers.topics -> app.bot, app.bot.constants, app.bot.screens, app.bot.selection_notice, app.bot.states
app.bot.held_av -> app.infra.settings, app.llm.vision, app.media.media_tools, app.storage.pending_media
app.bot.history_prep -> app.bot, app.bot.constants, app.bot.models, app.infra.metrics, app.infra.settings, app.llm.context, app.memory.retrieve, app.storage.message_trim
app.bot.image_retry -> app.bot.file_retry, app.bot.photo_pacer, app.bot.runtime, app.infra.job_queue, app.llm.errors, app.storage.image_delivery
app.bot.main -> app.bot, app.bot.album, app.bot.constants, app.bot.file_retry, app.bot.handlers, app.bot.handlers.memory, app.bot.image_retry, app.bot.middleware, app.bot.persona_header, app.bot.video_retry, app.infra.access, app.infra.health_server, app.infra.logging_setup, app.infra.security, app.infra.settings, app.media.upload_server, app.memory.extract_jobs, app.memory.file_facts, app.memory.file_storage, app.memory.notices, app.memory.retrieve, app.memory.search_tool, app.memory.storage, app.storage.file_delivery, app.storage.image_delivery, app.storage.pending_media, app.storage.video_delivery
app.bot.middleware -> app.infra.access
app.bot.models -> app.bot.constants, app.bot.max_text, app.infra.settings, app.llm.models_config
app.bot.nav_screens -> app.bot, app.bot.constants, app.bot.history_prep, app.bot.models, app.bot.screens, app.bot.ui_chrome
app.bot.outbound_media -> app.bot, app.bot.constants, app.bot.file_retry, app.bot.image_retry, app.bot.models, app.bot.photo_pacer, app.bot.text_delivery, app.bot.video_retry, app.infra.cost_tracker, app.llm.media_api
app.bot.persona_header -> app.bot.max_text, app.bot.models, app.storage.assistant_storage, app.storage.persona_icons, app.storage.topic_history
app.bot.photo_flow -> app.bot, app.bot.file_retry, app.bot.handlers.photo, app.bot.image_retry, app.bot.photo_router, app.bot.photo_routing, app.bot.video_retry, app.infra.cost_tracker, app.infra.image_gate, app.infra.job_queue, app.infra.rate_limiter, app.infra.security, app.infra.settings, app.llm.errors, app.llm.image_ops, app.llm.media_api, app.llm.video_settings, app.llm.vision, app.media.media_tools, app.storage.assistant_storage, app.storage.pending_media
app.bot.photo_pacer -> app.bot.runtime
app.bot.photo_router -> app.llm.assist_ai, app.llm.errors, app.llm.vision
app.bot.runtime -> app.bot.chat_turn, app.bot.constants, app.bot.history_prep, app.bot.models, app.bot.nav_screens, app.bot.outbound_media, app.bot.text_delivery, app.bot.transcript_delivery, app.bot.ui_chrome, app.bot.upload_flow, app.bot.vision_turn, app.media.media_utils
app.bot.screens -> app.bot.screens.assistants, app.bot.screens.draft, app.bot.screens.memory, app.bot.screens.presets, app.bot.screens.settings, app.bot.screens.topics
app.bot.screens.assistants -> app.bot, app.bot.constants
app.bot.screens.draft -> app.bot, app.bot.constants
app.bot.screens.memory -> app.bot.max_text, app.bot.models, app.infra.settings, app.memory.file_errors, app.memory.storage
app.bot.screens.presets -> app.bot, app.bot.constants, app.bot.max_text, app.llm.models_config
app.bot.screens.settings -> app.bot, app.bot.constants, app.infra.settings, app.llm.video_settings
app.bot.screens.topics -> app.bot, app.bot.constants
app.bot.selection_notice -> app.bot.constants, app.bot.models, app.storage.assistant_storage, app.storage.persona_icons, app.storage.topic_history
app.bot.text_delivery -> app.bot.constants, app.bot.max_text, app.bot.models
app.bot.transcript_delivery -> app.bot.constants, app.bot.max_text, app.bot.models, app.bot.text_delivery, app.storage.s3_storage
app.bot.ui_chrome -> app.bot.constants, app.bot.models, app.bot.states
app.bot.upload_flow -> app.bot, app.bot.chat_turn, app.bot.constants, app.bot.file_retry, app.bot.history_prep, app.bot.max_text, app.bot.models, app.bot.text_delivery, app.bot.transcript_delivery, app.bot.ui_chrome, app.infra.cost_tracker, app.infra.rate_limiter, app.infra.settings, app.media.file_magic, app.media.media_utils, app.memory.save_offer
app.bot.video_retry -> app.bot.runtime, app.llm.errors, app.llm.media_api, app.storage.video_delivery
app.bot.vision_turn -> app.bot, app.bot.chat_turn, app.bot.constants, app.bot.history_prep, app.bot.max_text, app.bot.models, app.bot.outbound_media, app.bot.text_delivery, app.bot.ui_chrome, app.llm.video_settings
app.infra.access -> app.infra.settings
app.infra.cost_tracker -> app.infra.access, app.infra.settings, app.llm.providers
app.infra.envparse -> app.infra.access, app.infra.settings
app.infra.health_server -> app.infra.metrics, app.infra.settings
app.infra.image_gate -> app.infra.rate_limiter
app.infra.job_queue -> app.infra.cost_tracker, app.infra.metrics, app.infra.settings, app.llm.errors, app.llm.media_api
app.infra.metrics -> app.infra.job_queue, app.infra.settings
app.infra.rate_limiter -> app.infra.access, app.infra.metrics, app.infra.settings
app.infra.settings -> app.infra.access, app.infra.db_url, app.infra.envparse
app.infra.worker -> app.infra.access, app.infra.cost_tracker, app.infra.job_queue, app.infra.logging_setup, app.infra.settings, app.llm.assist_ai, app.memory.cleanup, app.memory.file_facts, app.memory.file_storage, app.memory.ingest, app.storage.s3_storage
app.llm.assist_ai -> app.llm.builtin_tools, app.llm.chat_runtime, app.llm.config, app.llm.errors, app.llm.image_ops, app.llm.media_api, app.llm.openweather, app.llm.providers, app.llm.search_tool, app.llm.tooling, app.media.media_tools
app.llm.audio_api -> app.llm.errors, app.llm.media_call, app.llm.media_types, app.llm.models_config, app.llm.providers, app.llm.speechkit_tts, app.llm.transport
app.llm.builtin_tools -> app.llm.exchangerate, app.llm.openweather, app.llm.tooling
app.llm.chat_billing -> app.infra.cost_tracker, app.llm.chat_payload, app.llm.context, app.llm.providers, app.llm.transport
app.llm.chat_payload -> app.infra.cost_tracker, app.llm.errors, app.llm.models_config, app.llm.tooling
app.llm.chat_runtime -> app.infra.metrics, app.infra.settings, app.llm.chat_billing, app.llm.chat_delta, app.llm.chat_payload, app.llm.context, app.llm.errors, app.llm.models_config, app.llm.providers, app.llm.tooling, app.llm.transport, app.memory.turn_budget, app.storage.message_trim
app.llm.config -> app.infra.envparse, app.infra.settings, app.llm.media_api, app.llm.models_config, app.llm.providers, app.llm.speechkit_tts
app.llm.context -> app.infra.settings
app.llm.exchangerate -> app.infra.circuit_breaker, app.infra.metrics
app.llm.image_ops -> app.infra.circuit_breaker, app.infra.cost_tracker, app.infra.metrics, app.infra.security, app.llm, app.llm.errors, app.llm.image_scope, app.llm.image_sizing, app.llm.image_tool, app.llm.providers, app.llm.retry, app.llm.transport, app.media.media_utils
app.llm.image_scope -> app.media.media_tools
app.llm.image_sizing -> app.llm.errors, app.llm.image_scope
app.llm.image_tool -> app.bot.image_retry, app.infra.cost_tracker, app.infra.image_gate, app.infra.job_queue, app.infra.rate_limiter, app.llm.assist_ai, app.llm.errors, app.llm.image_scope, app.llm.image_sizing, app.llm.tooling, app.storage.upload_sessions
app.llm.media_api -> app.llm.audio_api, app.llm.media_cdn, app.llm.media_types, app.llm.video_api
app.llm.media_call -> app.infra.circuit_breaker, app.infra.metrics, app.llm.errors, app.llm.providers, app.llm.transport
app.llm.media_cdn -> app.llm.errors, app.llm.media_types, app.llm.transport
app.llm.media_types -> app.infra.cost_tracker
app.llm.models_config -> app.infra.settings
app.llm.openweather -> app.infra.circuit_breaker, app.infra.metrics, app.infra.settings
app.llm.polza_media -> app.infra.cost_tracker, app.infra.settings, app.llm.errors, app.llm.providers
app.llm.providers -> app.infra.access, app.infra.settings
app.llm.search_tool -> app.llm.tooling
app.llm.speechkit_tts -> app.infra.envparse, app.infra.settings
app.llm.transport -> app.infra.circuit_breaker, app.infra.metrics, app.llm.config, app.llm.errors, app.llm.openweather, app.llm.providers
app.llm.video_api -> app.infra.cost_tracker, app.infra.metrics, app.infra.security, app.llm, app.llm.errors, app.llm.media_call, app.llm.media_cdn, app.llm.media_types, app.llm.models_config, app.llm.providers, app.llm.transport
app.media.file_magic -> app.media.media_utils
app.media.media_tools -> app.bot.image_retry, app.bot.models, app.bot.video_retry, app.infra.cost_tracker, app.infra.image_gate, app.infra.job_queue, app.infra.rate_limiter, app.infra.security, app.llm.assist_ai, app.llm.errors, app.llm.image_ops, app.llm.media_api, app.llm.tooling, app.llm.video_settings, app.media.media_utils, app.media.upload_server, app.storage.upload_sessions
app.media.upload_server -> app.infra.rate_limiter, app.infra.settings, app.media.file_magic, app.storage.s3_storage, app.storage.upload_sessions
app.memory.cleanup -> app.infra.cost_tracker, app.infra.metrics, app.infra.settings, app.memory.file_storage, app.memory.storage
app.memory.embeddings -> app.infra.cost_tracker, app.infra.metrics, app.infra.settings, app.llm, app.llm.assist_ai, app.llm.errors, app.llm.providers
app.memory.extract_jobs -> app.infra.metrics, app.infra.settings, app.llm.assist_ai, app.memory.extractor, app.memory.storage
app.memory.extractor -> app.infra.cost_tracker, app.infra.metrics, app.infra.rate_limiter, app.infra.settings, app.llm.assist_ai, app.llm.errors, app.memory.embeddings, app.memory.storage
app.memory.file_facts -> app.infra.cost_tracker, app.infra.job_queue, app.infra.metrics, app.infra.rate_limiter, app.infra.settings, app.llm.assist_ai, app.llm.errors, app.memory.embeddings, app.memory.extract_jobs, app.memory.extractor, app.memory.file_storage, app.memory.notices, app.memory.storage
app.memory.file_storage -> app.infra.metrics, app.infra.settings, app.memory.storage
app.memory.ingest -> app.infra.cost_tracker, app.infra.metrics, app.infra.settings, app.llm.vision, app.memory.chunking, app.memory.embeddings, app.memory.file_storage, app.memory.parse, app.memory.vision
app.memory.notices -> app.memory.cleanup, app.memory.file_errors, app.memory.file_facts, app.memory.file_storage
app.memory.rerank -> app.infra.cost_tracker, app.infra.metrics, app.infra.settings, app.memory.file_storage
app.memory.retrieve -> app.infra.cost_tracker, app.infra.metrics, app.infra.settings, app.llm.assist_ai, app.llm.errors, app.memory.embeddings, app.memory.extract_jobs, app.memory.extractor, app.memory.storage
app.memory.save_flow -> app.infra.cost_tracker, app.infra.job_queue, app.infra.metrics, app.infra.rate_limiter, app.infra.settings, app.llm.assist_ai, app.memory.embeddings, app.memory.file_errors, app.memory.file_storage, app.memory.ingest, app.memory.notices, app.memory.parse, app.memory.save_offer
app.memory.save_offer -> app.infra.settings, app.memory.file_storage, app.memory.parse
app.memory.search -> app.infra.metrics, app.infra.settings, app.memory.file_storage, app.memory.rerank, app.memory.turn_budget
app.memory.search_tool -> app.infra.cost_tracker, app.infra.settings, app.llm.assist_ai, app.llm.tooling, app.memory.embeddings, app.memory.file_storage, app.memory.search
app.memory.storage -> app.infra.metrics, app.infra.settings, app.memory.migrate
app.memory.vision -> app.infra.cost_tracker, app.infra.settings, app.llm.errors, app.llm.vision, app.memory.extractor
app.storage.assistant_presets -> app.llm.image_ops, app.llm.models_config, app.llm.speechkit_tts, app.storage.assistant_storage, app.storage.persona_icons
app.storage.assistant_storage -> app.infra.access, app.llm.models_config, app.llm.video_settings, app.storage.persona_icons, app.storage.redis_config
app.storage.file_delivery -> app.storage.image_delivery, app.storage.redis_await
app.storage.image_delivery -> app.llm.media_api, app.storage.redis_await
app.storage.message_trim -> app.llm.context
app.storage.pending_media -> app.infra.access, app.infra.settings
app.storage.redis_config -> app.infra.settings
app.storage.s3_endpoint -> app.infra.access, app.storage.s3_storage
app.storage.s3_storage -> app.infra.settings, app.storage.s3_endpoint
app.storage.topic_history -> app.infra.access, app.infra.settings, app.storage.message_trim
app.storage.video_delivery -> app.llm.media_api, app.storage.image_delivery, app.storage.redis_await
bot -> app.bot.main, app.python_version
worker -> app.infra.worker, app.python_version
```

## Repo `vk`

- modules: 154
- cycles: 4
- verdict counts:
  - cycle: 4
  - leak-product-to-transport-or-bot: 4
  - scenario-to-transport: 59
  - transport-internal: 18
  - transport-to-product: 3

### Product-layer leaks

- `app/llm/image_tool.py` (llm): `app.bot.image_retry`@150
- `app/media/media_tools.py` (media): `app.bot.models`@918, `app.bot.image_retry`@309, `app.bot.video_retry`@574

### Transport → bot-ui / orchestration

None.

### Transport → product (expected, recorded)

3 import sites.

- `app/vk/client.py:18` → `app.infra.metrics`
- `app/vk/types.py:719` → `app.infra.settings`
- `app/vk/types.py:744` → `app.media.media_utils`

### Scenario (bot-ui/orchestration) → platform transport

59 import sites.

- `app/bot/constants.py`: `app.vk.dispatcher`@115, `app.vk.errors`@116, `app.vk.filters`@117, `app.vk.fsm`@118, `app.vk.types`@119
- `app/bot/file_retry.py`: `app.vk.errors`@20, `app.vk.types`@21
- `app/bot/handlers/commands.py`: `app.vk.types`@43
- `app/bot/handlers/media.py`: `app.vk.types`@39
- `app/bot/handlers/memory.py`: `app.vk.types`@24
- `app/bot/handlers/register.py`: `app.vk.dispatcher`@139, `app.vk.filters`@140
- `app/bot/handlers/topics.py`: `app.vk.types`@27
- `app/bot/image_retry.py`: `app.vk.errors`@19, `app.vk.types`@20
- `app/bot/main.py`: `app.vk.client`@58, `app.vk.fsm`@59, `app.vk.types`@60, `app.vk.plain`@639, `app.vk.types`@640, `app.vk.polling`@652, `app.vk.webhook`@659, `app.vk.webhook`@416, `app.vk.webhook`@504, `app.vk.plain`@600
- `app/bot/middleware.py`: `app.vk.dispatcher`@11, `app.vk.types`@12
- `app/bot/nav_screens.py`: `app.vk.types`@67
- `app/bot/outbound_media.py`: `app.vk.errors`@57, `app.vk.errors`@172, `app.vk.errors`@248, `app.vk.errors`@466, `app.vk.errors`@591, `app.vk.errors`@302, `app.vk.errors`@364, `app.vk.errors`@389, `app.vk.errors`@419
- `app/bot/persona_header.py`: `app.vk.types`@11
- `app/bot/photo_flow.py`: `app.vk.errors`@241
- `app/bot/screens/memory.py`: `app.vk.types`@10
- `app/bot/selection_notice.py`: `app.vk.fsm`@15, `app.vk.types`@16
- `app/bot/states.py`: `app.vk.fsm`@5
- `app/bot/text_delivery.py`: `app.vk.errors`@60, `app.vk.formatting`@61, `app.vk.errors`@155
- `app/bot/transcript_delivery.py`: `app.vk.errors`@51, `app.vk.errors`@145, `app.vk.errors`@162
- `app/bot/ui_chrome.py`: `app.vk.errors`@58, `app.vk.types`@64, `app.vk.errors`@122, `app.vk.errors`@470, `app.vk.errors`@336
- `app/bot/upload_flow.py`: `app.vk.errors`@87, `app.vk.types`@88, `app.vk.errors`@459
- `app/bot/video_retry.py`: `app.vk.errors`@21, `app.vk.types`@22

### Cycles

- size 3: app.infra.access, app.infra.envparse, app.infra.settings
- size 10: app.infra.job_queue, app.infra.metrics, app.llm.audio_api, app.llm.config, app.llm.media_api, app.llm.media_call, app.llm.media_cdn, app.llm.openweather, app.llm.transport, app.llm.video_api
- size 2: app.storage.s3_endpoint, app.storage.s3_storage
- size 58: app.bot, app.bot.chat_turn, app.bot.constants, app.bot.file_retry, app.bot.handlers, app.bot.handlers.assistants, app.bot.handlers.chat, app.bot.handlers.commands, app.bot.handlers.media, app.bot.handlers.memory, app.bot.handlers.memory_files, app.bot.handlers.photo … +46

### Internal adjacency

```
app.bot -> app.bot.main, app.python_version
app.bot.__main__ -> app.bot.main, app.python_version
app.bot.album -> app.infra.settings
app.bot.chat_turn -> app.bot, app.bot.constants, app.bot.history_prep, app.bot.models, app.bot.outbound_media, app.bot.text_delivery, app.bot.ui_chrome, app.bot.vk_text, app.llm.video_settings, app.media.media_tools, app.memory.extract_jobs
app.bot.constants -> app.bot.states, app.bot.vk_text, app.infra.cost_tracker, app.infra.health_server, app.infra.job_queue, app.infra.logging_setup, app.infra.metrics, app.infra.rate_limiter, app.infra.security, app.infra.settings, app.llm.assist_ai, app.llm.errors, app.llm.image_ops, app.llm.models_config, app.llm.speechkit_tts, app.llm.vision, app.media.media_tools, app.media.media_utils, app.media.upload_server, app.storage.assistant_presets, app.storage.assistant_storage, app.storage.persona_icons, app.storage.redis_config, app.storage.s3_storage, app.storage.topic_history, app.storage.upload_sessions
app.bot.file_retry -> app.bot.runtime, app.storage.file_delivery, app.storage.s3_storage
app.bot.handlers -> app.bot.handlers.register
app.bot.handlers.assistants -> app.bot, app.bot.constants, app.bot.screens, app.bot.selection_notice, app.bot.states, app.infra.security
app.bot.handlers.chat -> app.bot, app.bot.album, app.bot.constants, app.bot.handlers.photo, app.bot.photo_flow, app.infra.cost_tracker, app.storage.pending_media
app.bot.handlers.commands -> app.bot, app.bot.album, app.bot.constants, app.bot.handlers.assistants, app.bot.handlers.memory, app.bot.handlers.memory_files, app.bot.handlers.settings, app.bot.handlers.topics, app.bot.states, app.infra.settings, app.memory.file_storage, app.memory.storage, app.storage.pending_media
app.bot.handlers.media -> app.bot, app.bot.album, app.bot.constants, app.bot.handlers.memory_files, app.bot.handlers.photo, app.bot.photo_routing, app.bot.screens.memory, app.bot.states, app.bot.upload_flow, app.infra.settings, app.memory.parse, app.memory.save_offer, app.storage.pending_media
app.bot.handlers.memory -> app.bot, app.bot.constants, app.bot.handlers.memory_files, app.bot.models, app.bot.screens, app.bot.states, app.infra.settings, app.llm.assist_ai, app.memory.embeddings, app.memory.extractor, app.memory.storage
app.bot.handlers.memory_files -> app.bot, app.bot.constants, app.bot.handlers.memory, app.bot.handlers.photo, app.bot.models, app.bot.screens, app.bot.screens.memory, app.bot.states, app.bot.upload_flow, app.infra.settings, app.llm.assist_ai, app.memory.cleanup, app.memory.extract_jobs, app.memory.file_facts, app.memory.file_storage, app.memory.parse, app.memory.save_flow, app.memory.save_offer, app.memory.storage, app.storage.s3_storage
app.bot.handlers.photo -> app.bot, app.bot.album, app.bot.constants, app.bot.photo_flow, app.storage.pending_media
app.bot.handlers.presets -> app.bot, app.bot.constants, app.bot.screens, app.bot.selection_notice, app.storage.assistant_presets, app.storage.assistant_storage
app.bot.handlers.register -> app.bot, app.bot.constants, app.bot.handlers.assistants, app.bot.handlers.chat, app.bot.handlers.commands, app.bot.handlers.media, app.bot.handlers.memory, app.bot.handlers.memory_files, app.bot.handlers.presets, app.bot.handlers.settings, app.bot.handlers.topics
app.bot.handlers.settings -> app.bot, app.bot.constants, app.bot.screens, app.llm.video_settings
app.bot.handlers.topics -> app.bot, app.bot.constants, app.bot.screens, app.bot.selection_notice, app.bot.states
app.bot.history_prep -> app.bot, app.bot.constants, app.bot.models, app.infra.metrics, app.infra.settings, app.llm.context, app.memory.retrieve, app.storage.message_trim
app.bot.image_retry -> app.bot.file_retry, app.bot.photo_pacer, app.bot.runtime, app.infra.job_queue, app.llm.errors, app.storage.image_delivery
app.bot.main -> app.bot, app.bot.album, app.bot.constants, app.bot.file_retry, app.bot.handlers, app.bot.handlers.memory, app.bot.image_retry, app.bot.middleware, app.bot.persona_header, app.bot.video_retry, app.infra.access, app.infra.health_server, app.infra.logging_setup, app.infra.security, app.infra.settings, app.media.upload_server, app.memory.extract_jobs, app.memory.file_facts, app.memory.file_storage, app.memory.notices, app.memory.retrieve, app.memory.search_tool, app.memory.storage, app.storage.file_delivery, app.storage.image_delivery, app.storage.pending_media, app.storage.video_delivery
app.bot.middleware -> app.infra.access
app.bot.models -> app.bot.constants, app.bot.vk_text, app.infra.settings, app.llm.models_config
app.bot.nav_screens -> app.bot, app.bot.constants, app.bot.history_prep, app.bot.models, app.bot.screens, app.bot.ui_chrome
app.bot.outbound_media -> app.bot, app.bot.constants, app.bot.file_retry, app.bot.image_retry, app.bot.models, app.bot.photo_pacer, app.bot.text_delivery, app.bot.video_retry, app.infra.cost_tracker, app.llm.media_api
app.bot.persona_header -> app.bot.models, app.storage.assistant_storage, app.storage.persona_icons, app.storage.topic_history
app.bot.photo_flow -> app.bot, app.bot.file_retry, app.bot.handlers.photo, app.bot.image_retry, app.bot.photo_router, app.bot.photo_routing, app.bot.upload_flow, app.bot.video_retry, app.infra.cost_tracker, app.infra.image_gate, app.infra.job_queue, app.infra.rate_limiter, app.infra.security, app.infra.settings, app.llm.errors, app.llm.image_ops, app.llm.media_api, app.llm.video_settings, app.llm.vision, app.media.media_tools, app.storage.assistant_storage, app.storage.pending_media
app.bot.photo_pacer -> app.bot.runtime
app.bot.photo_router -> app.llm.assist_ai, app.llm.errors, app.llm.vision
app.bot.runtime -> app.bot.chat_turn, app.bot.constants, app.bot.history_prep, app.bot.models, app.bot.nav_screens, app.bot.outbound_media, app.bot.text_delivery, app.bot.transcript_delivery, app.bot.ui_chrome, app.bot.upload_flow, app.bot.vision_turn, app.media.media_utils
app.bot.screens -> app.bot.screens.assistants, app.bot.screens.draft, app.bot.screens.memory, app.bot.screens.presets, app.bot.screens.settings, app.bot.screens.topics
app.bot.screens.assistants -> app.bot, app.bot.constants
app.bot.screens.draft -> app.bot, app.bot.constants
app.bot.screens.memory -> app.bot.models, app.bot.vk_text, app.infra.settings, app.memory.file_errors, app.memory.storage
app.bot.screens.presets -> app.bot, app.bot.constants, app.bot.vk_text, app.llm.models_config
app.bot.screens.settings -> app.bot, app.bot.constants, app.infra.settings, app.llm.video_settings
app.bot.screens.topics -> app.bot, app.bot.constants
app.bot.selection_notice -> app.bot.models, app.bot.ui_chrome, app.storage.assistant_storage, app.storage.persona_icons, app.storage.topic_history
app.bot.text_delivery -> app.bot.constants, app.bot.models, app.bot.vk_text
app.bot.transcript_delivery -> app.bot.constants, app.bot.models, app.bot.text_delivery, app.bot.vk_text, app.storage.s3_storage
app.bot.ui_chrome -> app.bot.constants, app.bot.models, app.bot.states
app.bot.upload_flow -> app.bot, app.bot.chat_turn, app.bot.constants, app.bot.file_retry, app.bot.history_prep, app.bot.models, app.bot.screens.memory, app.bot.text_delivery, app.bot.transcript_delivery, app.bot.ui_chrome, app.bot.vk_text, app.infra.cost_tracker, app.infra.rate_limiter, app.infra.settings, app.llm.vision, app.media.file_magic, app.media.media_utils, app.memory.save_offer
app.bot.video_retry -> app.bot.runtime, app.llm.errors, app.llm.media_api, app.storage.video_delivery
app.bot.vision_turn -> app.bot, app.bot.chat_turn, app.bot.constants, app.bot.history_prep, app.bot.models, app.bot.outbound_media, app.bot.text_delivery, app.bot.ui_chrome, app.bot.vk_text, app.llm.video_settings
app.infra.access -> app.infra.settings
app.infra.cost_tracker -> app.infra.access, app.infra.settings, app.llm.providers
app.infra.envparse -> app.infra.access, app.infra.settings
app.infra.health_server -> app.infra.metrics, app.infra.settings
app.infra.image_gate -> app.infra.rate_limiter
app.infra.job_queue -> app.infra.cost_tracker, app.infra.metrics, app.infra.settings, app.llm.errors, app.llm.media_api
app.infra.metrics -> app.infra.job_queue, app.infra.settings
app.infra.rate_limiter -> app.infra.access, app.infra.metrics, app.infra.settings
app.infra.settings -> app.infra.access, app.infra.db_url, app.infra.envparse
app.infra.worker -> app.infra.access, app.infra.cost_tracker, app.infra.job_queue, app.infra.logging_setup, app.infra.settings, app.llm.assist_ai, app.memory.cleanup, app.memory.file_facts, app.memory.file_storage, app.memory.ingest, app.storage.s3_storage
app.llm.assist_ai -> app.llm.builtin_tools, app.llm.chat_runtime, app.llm.config, app.llm.errors, app.llm.image_ops, app.llm.media_api, app.llm.openweather, app.llm.providers, app.llm.search_tool, app.llm.tooling, app.media.media_tools
app.llm.audio_api -> app.llm.errors, app.llm.media_call, app.llm.media_types, app.llm.models_config, app.llm.providers, app.llm.speechkit_tts, app.llm.transport
app.llm.builtin_tools -> app.llm.exchangerate, app.llm.openweather, app.llm.tooling
app.llm.chat_billing -> app.infra.cost_tracker, app.llm.chat_payload, app.llm.context, app.llm.providers, app.llm.transport
app.llm.chat_payload -> app.infra.cost_tracker, app.llm.errors, app.llm.models_config, app.llm.tooling
app.llm.chat_runtime -> app.infra.metrics, app.infra.settings, app.llm.chat_billing, app.llm.chat_delta, app.llm.chat_payload, app.llm.context, app.llm.errors, app.llm.models_config, app.llm.providers, app.llm.tooling, app.llm.transport, app.memory.turn_budget, app.storage.message_trim
app.llm.config -> app.infra.envparse, app.infra.settings, app.llm.media_api, app.llm.models_config, app.llm.providers, app.llm.speechkit_tts
app.llm.context -> app.infra.settings
app.llm.exchangerate -> app.infra.circuit_breaker, app.infra.metrics
app.llm.image_ops -> app.infra.circuit_breaker, app.infra.cost_tracker, app.infra.metrics, app.infra.security, app.llm, app.llm.errors, app.llm.image_scope, app.llm.image_sizing, app.llm.image_tool, app.llm.providers, app.llm.retry, app.llm.transport, app.media.media_utils
app.llm.image_scope -> app.media.media_tools
app.llm.image_sizing -> app.llm.errors, app.llm.image_scope
app.llm.image_tool -> app.bot.image_retry, app.infra.cost_tracker, app.infra.image_gate, app.infra.job_queue, app.infra.rate_limiter, app.llm.assist_ai, app.llm.errors, app.llm.image_scope, app.llm.image_sizing, app.llm.tooling, app.storage.upload_sessions
app.llm.media_api -> app.llm.audio_api, app.llm.media_cdn, app.llm.media_types, app.llm.video_api
app.llm.media_call -> app.infra.circuit_breaker, app.infra.metrics, app.llm.errors, app.llm.providers, app.llm.transport
app.llm.media_cdn -> app.llm.errors, app.llm.media_types, app.llm.transport
app.llm.media_types -> app.infra.cost_tracker
app.llm.models_config -> app.infra.settings
app.llm.openweather -> app.infra.circuit_breaker, app.infra.metrics, app.infra.settings
app.llm.polza_media -> app.infra.cost_tracker, app.infra.settings, app.llm.errors, app.llm.providers
app.llm.providers -> app.infra.access, app.infra.settings
app.llm.search_tool -> app.llm.tooling
app.llm.speechkit_tts -> app.infra.envparse, app.infra.settings
app.llm.transport -> app.infra.circuit_breaker, app.infra.metrics, app.llm.config, app.llm.errors, app.llm.openweather, app.llm.providers
app.llm.video_api -> app.infra.cost_tracker, app.infra.metrics, app.infra.security, app.llm, app.llm.errors, app.llm.media_call, app.llm.media_cdn, app.llm.media_types, app.llm.models_config, app.llm.providers, app.llm.transport
app.media.file_magic -> app.media.media_utils
app.media.media_tools -> app.bot.image_retry, app.bot.models, app.bot.video_retry, app.infra.cost_tracker, app.infra.image_gate, app.infra.job_queue, app.infra.rate_limiter, app.infra.security, app.llm.assist_ai, app.llm.errors, app.llm.image_ops, app.llm.media_api, app.llm.tooling, app.llm.video_settings, app.media.media_utils, app.media.upload_server, app.storage.upload_sessions
app.media.upload_server -> app.infra.rate_limiter, app.infra.settings, app.media.file_magic, app.storage.s3_storage, app.storage.upload_sessions
app.memory.cleanup -> app.infra.cost_tracker, app.infra.metrics, app.infra.settings, app.memory.file_storage, app.memory.storage
app.memory.embeddings -> app.infra.cost_tracker, app.infra.metrics, app.infra.settings, app.llm, app.llm.assist_ai, app.llm.errors, app.llm.providers
app.memory.extract_jobs -> app.infra.metrics, app.infra.settings, app.llm.assist_ai, app.memory.extractor, app.memory.storage
app.memory.extractor -> app.infra.cost_tracker, app.infra.metrics, app.infra.rate_limiter, app.infra.settings, app.llm.assist_ai, app.llm.errors, app.memory.embeddings, app.memory.storage
app.memory.file_facts -> app.infra.cost_tracker, app.infra.job_queue, app.infra.metrics, app.infra.rate_limiter, app.infra.settings, app.llm.assist_ai, app.llm.errors, app.memory.embeddings, app.memory.extract_jobs, app.memory.extractor, app.memory.file_storage, app.memory.notices, app.memory.storage
app.memory.file_storage -> app.infra.metrics, app.infra.settings, app.memory.storage
app.memory.ingest -> app.infra.cost_tracker, app.infra.metrics, app.infra.settings, app.llm.vision, app.memory.chunking, app.memory.embeddings, app.memory.file_storage, app.memory.parse, app.memory.vision
app.memory.notices -> app.memory.cleanup, app.memory.file_errors, app.memory.file_facts, app.memory.file_storage
app.memory.rerank -> app.infra.cost_tracker, app.infra.metrics, app.infra.settings, app.memory.file_storage
app.memory.retrieve -> app.infra.cost_tracker, app.infra.metrics, app.infra.settings, app.llm.assist_ai, app.llm.errors, app.memory.embeddings, app.memory.extract_jobs, app.memory.extractor, app.memory.storage
app.memory.save_flow -> app.infra.cost_tracker, app.infra.job_queue, app.infra.metrics, app.infra.rate_limiter, app.infra.settings, app.llm.assist_ai, app.memory.embeddings, app.memory.file_errors, app.memory.file_storage, app.memory.ingest, app.memory.notices, app.memory.parse, app.memory.save_offer
app.memory.save_offer -> app.infra.settings, app.memory.file_storage, app.memory.parse
app.memory.search -> app.infra.metrics, app.infra.settings, app.memory.file_storage, app.memory.rerank, app.memory.turn_budget
app.memory.search_tool -> app.infra.cost_tracker, app.infra.settings, app.llm.assist_ai, app.llm.tooling, app.memory.embeddings, app.memory.file_storage, app.memory.search
app.memory.storage -> app.infra.metrics, app.infra.settings, app.memory.migrate
app.memory.vision -> app.infra.cost_tracker, app.infra.settings, app.llm.errors, app.llm.vision, app.memory.extractor
app.storage.assistant_presets -> app.llm.image_ops, app.llm.models_config, app.llm.speechkit_tts, app.storage.assistant_storage, app.storage.persona_icons
app.storage.assistant_storage -> app.infra.access, app.llm.models_config, app.llm.video_settings, app.storage.persona_icons, app.storage.redis_config
app.storage.file_delivery -> app.storage.image_delivery, app.storage.redis_await
app.storage.image_delivery -> app.llm.media_api, app.storage.redis_await
app.storage.message_trim -> app.llm.context
app.storage.pending_media -> app.infra.access, app.infra.settings
app.storage.redis_config -> app.infra.settings
app.storage.s3_endpoint -> app.infra.access, app.storage.s3_storage
app.storage.s3_storage -> app.infra.settings, app.storage.s3_endpoint
app.storage.topic_history -> app.infra.access, app.infra.settings, app.storage.message_trim
app.storage.video_delivery -> app.llm.media_api, app.storage.image_delivery, app.storage.redis_await
app.vk.client -> app.infra.metrics
app.vk.types -> app.infra.settings, app.media.media_utils
bot -> app.bot.main, app.python_version
worker -> app.infra.worker, app.python_version
```
