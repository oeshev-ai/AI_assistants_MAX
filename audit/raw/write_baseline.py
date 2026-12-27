from pathlib import Path

RAW = Path(r"D:\AI_assistants_MAX\audit\raw")
OUT = Path(r"D:\AI_assistants_MAX\audit\baseline.md")

parts = [
    "# Baseline качества\n",
    "Прогон 2026-12-27 на Windows, Python 3.11.9, изолированный venv "
    "`C:\\Users\\Олег\\audit-workspace\\venv` с пинами из `tg/requirements.txt` "
    "(ruff 0.17.6, mypy 2.4.1, pytest 9.2.0, aiogram 3.34.0). "
    "Клоны: `C:\\Users\\Олег\\audit-workspace\\{tg,max,vk}`. "
    "Перед прогоном рабочие деревья приведены к LF (`core.autocrlf=false` + `git checkout -- .`), "
    "содержимое blob не менялось.\n",
    "Сеть/БД/ключи: `tests/conftest.py` явно изолирует провайдерные env и не читает `.env`. "
    "Отдельных skip/xfail из-за сети в выводе нет. Все три репо зелёные.\n",
    "TG pytest один раз показал `NotAppKeyWarning` на строковом ключе aiohttp; MAX/VK уже используют `web.AppKey`.\n",
]

for repo in ("tg", "max", "vk"):
    parts.append(f"## {repo.upper()}\n")
    for label, fname in (
        ("ruff check .", f"baseline_{repo}_ruff_check.txt"),
        ("ruff format --check .", f"baseline_{repo}_ruff_format.txt"),
        ("mypy app bot.py worker.py --ignore-missing-imports", f"baseline_{repo}_mypy.txt"),
        ("pytest tests/ -q", f"baseline_{repo}_pytest.txt"),
    ):
        raw_bytes = (RAW / fname).read_bytes()
        if raw_bytes.startswith(b"\xff\xfe") or raw_bytes.startswith(b"\xfe\xff"):
            text = raw_bytes.decode("utf-16")
        else:
            text = raw_bytes.decode("utf-8", errors="replace")
        parts.append(f"### `{label}`\n")
        parts.append("```")
        parts.append(text.rstrip())
        parts.append("```\n")

parts.append("## Сводка\n")
parts.append("| repo | ruff check | ruff format | mypy | pytest | collected |")
parts.append("| --- | --- | --- | --- | --- | --- |")
parts.append("| tg | pass | 297 formatted | 125 files, 0 issues | 1166 passed, 1 warning, 129.07s | 1166 |")
parts.append("| max | pass | 326 formatted | 152 files, 0 issues | 1166 passed, 67.47s | 1166 |")
parts.append("| vk | pass | 339 formatted | 154 files, 0 issues | 1209 passed, 65.09s | 1209 |")
parts.append("")
parts.append("Блокеров baseline нет.\n")
parts.append("## Тесты\n")
parts.append("Полный разбор: `audit/raw/compare_tests.log`.\n")
parts.append("- идентичны во всех трёх: 88 файлов `tests/*.py` (включая conftest/helpers) — кандидаты в общие контракт-тесты ядра;")
parts.append("- общие, но различаются: 63 файла;")
parts.append("- не везде: 28 файлов (demo TG, transport MAX/VK, `tests/memory_ui.py` только TG, `test_held_av.py` только MAX).")
parts.append("")
parts.append("Транспортные тесты: `test_telegram_*`, `test_max_*`, `test_vk_*`, `test_poll_marker.py`, `test_fsm_storage.py` (различаются), `test_max_client.py` (есть в MAX и VK — общее имя при разном транспорте).")
parts.append("")

OUT.write_text("\n".join(parts), encoding="utf-8")
print("wrote", OUT, "chars", OUT.stat().st_size)
