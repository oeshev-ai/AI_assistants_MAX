"""Compatibility re-export. Implementation lives in assistant_core."""

from __future__ import annotations

from assistant_core.memory.parse import *
from assistant_core.memory.parse import (
    NoTextLayer as NoTextLayer,
    ParseFailed as ParseFailed,
    _DOCX_MIME as _DOCX_MIME,
    _IMAGE_SUFFIXES as _IMAGE_SUFFIXES,
    _TEXT_SUFFIXES as _TEXT_SUFFIXES,
    _ZIP_LOCAL as _ZIP_LOCAL,
    decode_text as decode_text,
    docx_signature_matches as docx_signature_matches,
    docx_text as docx_text,
    is_docx_document as is_docx_document,
    is_image_document as is_image_document,
    is_pdf_document as is_pdf_document,
    is_text_document as is_text_document,
    pdf_overview as pdf_overview,
    pdf_pages as pdf_pages,
    read_text_file as read_text_file,
)

__all__ = [
    "NoTextLayer",
    "ParseFailed",
    "_DOCX_MIME",
    "_IMAGE_SUFFIXES",
    "_TEXT_SUFFIXES",
    "_ZIP_LOCAL",
    "decode_text",
    "docx_signature_matches",
    "docx_text",
    "is_docx_document",
    "is_image_document",
    "is_pdf_document",
    "is_text_document",
    "pdf_overview",
    "pdf_pages",
    "read_text_file",
]
