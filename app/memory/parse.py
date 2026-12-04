"""Текст из PDF, обычного файла и готовой расшифровки.

PDF без текстового слоя для обычного сохранения — отказ.
Описание скана делает vision, не этот разбор.
Текст декодируется как utf-8, затем cp1251.
"""

from __future__ import annotations

from pathlib import Path

_TEXT_SUFFIXES = frozenset(
    {
        ".txt",
        ".md",
        ".csv",
        ".json",
        ".log",
        ".py",
        ".js",
        ".ts",
        ".tsx",
        ".jsx",
        ".go",
        ".rs",
        ".java",
        ".kt",
        ".sql",
        ".yml",
        ".yaml",
        ".toml",
        ".ini",
        ".xml",
        ".html",
        ".css",
        ".sh",
        ".rb",
        ".php",
        ".c",
        ".h",
        ".cpp",
        ".cs",
    }
)


class NoTextLayer(Exception):
    """В PDF нет текста, который можно положить в чанки."""


class ParseFailed(Exception):
    """Файл не открылся. Подробности в лог не кладём: там бывает содержимое."""


def is_text_document(mime: str, filename: str) -> bool:
    lowered = mime.casefold().split(";", 1)[0].strip()
    if lowered.startswith("text/"):
        return True
    if lowered in {"application/json", "application/xml", "application/yaml"}:
        return True
    suffix = Path(filename).suffix.casefold()
    return suffix in _TEXT_SUFFIXES


def is_pdf_document(mime: str, filename: str) -> bool:
    lowered = mime.casefold().split(";", 1)[0].strip()
    if lowered == "application/pdf":
        return True
    return Path(filename).suffix.casefold() == ".pdf"


def decode_text(data: bytes) -> str:
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        try:
            return data.decode("cp1251")
        except UnicodeDecodeError:
            return data.decode("utf-8", errors="replace")


def read_text_file(path: Path) -> str:
    return decode_text(path.read_bytes())


def pdf_overview(data: bytes) -> tuple[bool, int] | None:
    """Есть ли текстовый слой и сколько страниц. ``None`` — файл не открылся."""
    try:
        import fitz  # type: ignore[import-untyped]
    except ImportError:
        return None
    try:
        document = fitz.open(stream=data, filetype="pdf")
    except Exception:
        return None
    try:
        pages = int(document.page_count)
        has_text = False
        for page in document:
            raw = page.get_text("text")
            text = raw if isinstance(raw, str) else str(raw or "")
            if text.strip():
                has_text = True
                break
        return has_text, pages
    finally:
        document.close()


def pdf_pages(path: Path) -> list[tuple[int, str]]:
    """Страницы с 1. Пустой текстовый слой — ``NoTextLayer``."""
    try:
        import fitz  # type: ignore[import-untyped]
    except ImportError as exc:
        raise ParseFailed from exc
    try:
        document = fitz.open(path)
    except Exception as exc:
        raise ParseFailed from exc
    try:
        pages: list[tuple[int, str]] = []
        for index, page in enumerate(document, start=1):
            raw = page.get_text("text")
            text = raw if isinstance(raw, str) else str(raw or "")
            pages.append((index, text))
    finally:
        document.close()
    if not any(text.strip() for _page, text in pages):
        raise NoTextLayer
    return pages
