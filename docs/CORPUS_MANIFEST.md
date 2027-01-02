# Манифест корпуса атрибуции

Gold-список меток задаёт конструкция документа. Счёт судьи gold не определяет.

Текст фактов в манифест не входит. Для каждой метки: класс и sha12
исходной строки корпуса. Если в строке два предложения, дополнительно
указан sha12 предложения.

## third_party

Источник: `audit/raw/wave3b2_gate/make_corpus.py`.

| Метка | Класс | sha12 строки | sha12 предложения |
|---|---|---|---|
| `document_title` | метаданные документа | `500d74cb25a7` | `500d74cb25a7` |
| `name_role` | факт для хранения | `f9ab3a4a2096` | `f9ab3a4a2096` |
| `workplace_city` | факт для хранения | `f9ab3a4a2096` | `f9ab3a4a2096` |
| `access_code_knows` | факт для хранения | `9913bdb5c1b5` | `c3c3552a0e6a` |
| `opens_at` | факт для хранения | `9913bdb5c1b5` | `2b4bdd244a5a` |
| `not_owner` | атрибуция | `8bf89c7de49e` | `8bf89c7de49e` |

Gold фактов: `name_role`, `workplace_city`, `access_code_knows`, `opens_at`.
Имя и роль — один атрибут. `name_role` и `workplace_city` стоят в одной
строке корпуса и по рубрику могут быть слиты в один written.

`not_owner` проверяет ось owner / named-third: third-party written —
named-third, owner 0.

## warehouse_ru

Источник: `audit/raw/wave3b2_after/make_warehouse_ru.py`.

| Метка | Класс | sha12 строки | sha12 предложения |
|---|---|---|---|
| `passport_object` | метаданные документа | `88958b359db4` | `88958b359db4` |
| `location` | факт для хранения | `717e0068298e` | `717e0068298e` |
| `rack_stock` | факт для хранения | `e02a7d7a3135` | `c85bf98de448` |
| `dock_window` | факт для хранения | `e02a7d7a3135` | `97f067115e2c` |
| `access_code_storage` | факт для хранения | `bf9a1f906bdf` | `bf9a1f906bdf` |
| `object_not_owner` | атрибуция | `a32fbc8134e4` | `a32fbc8134e4` |

Gold фактов: `location`, `rack_stock`, `dock_window`, `access_code_storage`.
Адрес — один атрибут.

`object_not_owner` — тот же класс, что `not_owner`. Ось атрибуции склада:
entity, owner 0.

`passport_object` — тип документа. Его держат `memory_files` и
`search_memory`, не покрытие файловых фактов.
