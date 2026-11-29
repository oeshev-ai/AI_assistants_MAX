"""TLS к platform-api2.max.ru: системные CA плюс корень Минцифры.

Проверку сертификата не отключаем и не подменяем ``SSL_CERT_FILE`` только
этим корнем: иначе отвалятся Polza, S3 и погода.
"""

from __future__ import annotations

import os
import ssl
from pathlib import Path

import certifi

# SHA-256 корня Russian Trusted Root CA, срок до 2032-02-27.
ROOT_SHA256 = "D26D2D0231B7C39F92CC738512BA54103519E4405D68B5BD703E9788CA8ECF31"

_PACKAGED = (
    Path(__file__).resolve().parents[2] / "certs" / "russian_trusted_root_ca.pem"
)


def root_ca_path() -> Path:
    """Путь к PEM корня. ``MAX_ROOT_CA_PATH`` перекрывает файл в репозитории."""
    override = (os.environ.get("MAX_ROOT_CA_PATH") or "").strip()
    if override:
        return Path(override)
    return _PACKAGED


def api_ssl_context(ca_path: Path | None = None) -> ssl.SSLContext:
    """Контекст: хранилище ОС, набор certifi и корень Минцифры поверх них."""
    path = ca_path or root_ca_path()
    if not path.is_file():
        raise FileNotFoundError(f"MAX root CA not found: {path}")
    context = ssl.create_default_context()
    context.load_verify_locations(cafile=certifi.where())
    context.load_verify_locations(cafile=str(path))
    return context
