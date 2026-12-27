# Покрытие MAX: memory / storage / llm

Прогон только в MAX (`D:\AI_assistants_MAX`), изолированный venv аудита.
Команда:

```
pytest tests/ -q --cov=app.memory --cov=app.storage --cov=app.llm --cov-report=term-missing
```

Набор зелёный. Число тестов здесь не цель, ниже только проценты покрытия statements.

## Слои

| слой | файлов | statements | covered | % |
| --- | --- | --- | --- | --- |
| `app.memory` | 22 | 3158 | 2264 | **71.7%** |
| `app.storage` | 15 | 2760 | 1836 | **66.5%** |
| `app.llm` | 32 | 4482 | 3533 | **78.8%** |
| три слоя вместе | 69 | 10400 | 7633 | **73.4%** |

## Четыре крупных файла

| файл | % | statements | covered | miss |
| --- | --- | --- | --- | --- |
| `app/memory/file_storage.py` | **59.6%** | 550 | 328 | 222 |
| `app/storage/topic_history.py` | **66.2%** | 618 | 409 | 209 |
| `app/memory/storage.py` | **75.3%** | 360 | 271 | 89 |
| `app/llm/builtin_tools.py` | **39.6%** | 313 | 124 | 189 |

`builtin_tools.py` и `file_storage.py` — самые тонкие места внутри волны A / памяти. У `file_storage` не покрыты длинные postgres-ветки и часть статусов файла. У `topic_history` не покрыты миграция ключей и часть Redis watch/error путей.

Карта module → tests: `audit/test_map.csv`.
