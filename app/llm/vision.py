"""Утилиты Vision: скачивание вложений по URL и подготовка мультимодального контента."""

from __future__ import annotations

import base64
import io
import logging
import math
from typing import Any

logger = logging.getLogger("Vision")

MAX_IMAGE_SIZE_MB = 20
MAX_PDF_PAGES = 3
_PDF_RENDER_DPI = 150
# A0 на 150 dpi ≈ 35 Мп. Выше — crafted MediaBox, pixmap не создаём.
MAX_PDF_PIXELS = 40_000_000
IMAGE_DETAIL = "auto"
_DEFAULT_VISION_PROMPT = "Опиши, что изображено на картинке."


class VisionError(Exception):
    """Сбой обработки изображения или документа для пользователя."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


async def download_telegram_file(
    bot: Any, file_id: str, *, max_bytes: int | None = None
) -> bytes:
    """Скачивает вложение. ``file_id`` — URL из Bot API MAX."""
    limit = MAX_IMAGE_SIZE_MB * 1024 * 1024 if max_bytes is None else max_bytes
    buffer = io.BytesIO()
    try:
        await bot.download(file_id, destination=buffer, max_bytes=limit)
    except Exception as exc:
        code = getattr(exc, "code", "")
        if code == "attachment.too_large":
            limit_mb = max(1, (limit + 1024 * 1024 - 1) // (1024 * 1024))
            raise VisionError(
                f"Файл слишком большой. Максимум — {limit_mb} МБ."
            ) from exc
        logger.exception("Не удалось скачать файл")
        raise VisionError("Не удалось загрузить файл") from exc
    data = buffer.getvalue()
    if not data:
        raise VisionError("Файл пустой.")
    return data


def encode_image_base64(data: bytes) -> str:
    """Кодирует байты в base64 без префикса ``data:...``."""
    return base64.b64encode(data).decode("ascii")


def build_image_content(
    data: bytes, mime: str, detail: str = IMAGE_DETAIL
) -> dict[str, Any]:
    """Элемент ``image_url`` для OpenAI-совместимого multimodal content."""
    encoded = encode_image_base64(data)
    return {
        "type": "image_url",
        "image_url": {
            "url": f"data:{mime};base64,{encoded}",
            "detail": detail,
        },
    }


def _page_pixel_area(width: float, height: float, *, dpi: int) -> float:
    """Сколько пикселей даст рендер при ``scale = dpi/72`` до выделения буфера."""
    if (
        width <= 0
        or height <= 0
        or not math.isfinite(width)
        or not math.isfinite(height)
    ):
        raise VisionError("Страница PDF имеет недопустимый размер.")
    scale = dpi / 72.0
    return width * scale * height * scale


def process_pdf(data: bytes, max_pages: int = MAX_PDF_PAGES) -> list[bytes]:
    """Конвертирует первые страницы PDF в PNG (dpi=150).

    Страница, чей растр превысил бы ``MAX_PDF_PIXELS``, не рендерится.
    """
    try:
        from assistant_core.memory.pdfium_backend import locked_document
    except ImportError as exc:
        raise VisionError("Обработка PDF недоступна.") from exc
    if max_pages < 1:
        raise VisionError("Число страниц PDF должно быть не меньше 1.")
    try:
        with locked_document(data) as document:
            page_count = len(document)
            limit = min(max_pages, page_count)
            pages: list[bytes] = []
            scale = _PDF_RENDER_DPI / 72.0
            for index in range(limit):
                page = document[index]
                bitmap = None
                try:
                    width, height = page.get_size()
                    pixels = _page_pixel_area(
                        float(width), float(height), dpi=_PDF_RENDER_DPI
                    )
                    if pixels > MAX_PDF_PIXELS:
                        logger.warning(
                            "PDF: страница %s слишком большая (%.0f px)",
                            index + 1,
                            pixels,
                        )
                        raise VisionError(
                            "Страница PDF слишком большая для распознавания."
                        )
                    bitmap = page.render(scale=scale)
                    image = bitmap.to_pil().convert("RGB")
                    buffer = io.BytesIO()
                    image.save(buffer, format="PNG")
                    pages.append(buffer.getvalue())
                finally:
                    if bitmap is not None:
                        bitmap.close()
                    page.close()
            logger.info("PDF: страниц=%s, отправлено=%s", page_count, len(pages))
            if not pages:
                raise VisionError("PDF не содержит страниц.")
            return pages
    except VisionError:
        raise
    except ImportError as exc:
        raise VisionError("Обработка PDF недоступна.") from exc
    except Exception as exc:
        logger.exception("Не удалось открыть PDF")
        raise VisionError("Не удалось прочитать PDF.") from exc


def extract_image_from_message(message: Any) -> tuple[str, str, str] | str:
    """Определяет поддерживаемое вложение и возвращает ``(file_id, mime, name)``."""
    if message.photo:
        largest = message.photo[-1]
        return largest.file_id, "image/jpeg", "photo.jpg"

    document = message.document
    if document is None:
        return "Этот тип файлов пока не поддерживается"

    mime = (document.mime_type or "").strip().casefold()
    file_name = document.file_name or "document"
    if mime.startswith("image/"):
        return document.file_id, mime, file_name
    if mime == "application/pdf":
        return document.file_id, "application/pdf", file_name
    return "Этот тип файлов пока не поддерживается"


def build_multimodal_content(
    text: str, images: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Собирает text + image_url блоки. Пустой текст заменяется дефолтной просьбой."""
    content: list[dict[str, Any]] = []
    cleaned = text.strip()
    if cleaned:
        content.append({"type": "text", "text": cleaned})
    else:
        content.append({"type": "text", "text": _DEFAULT_VISION_PROMPT})
    content.extend(images)
    return content


def ensure_within_size_limit(data: bytes, *, label: str = "Файл") -> None:
    """Проверяет лимит ``MAX_IMAGE_SIZE_MB``."""
    limit = MAX_IMAGE_SIZE_MB * 1024 * 1024
    if len(data) > limit:
        raise VisionError(
            f"{label} слишком большой. Максимум — {MAX_IMAGE_SIZE_MB} МБ."
        )
