"""Приложение сверяет Fake, SQL, pending media и S3Storage с Protocols ядра."""

from __future__ import annotations

from assistant_core.conformance import assert_conforms
from assistant_core.ports import (
    FileStoragePort,
    MemoryFactStoragePort,
    PendingMediaStoragePort,
    S3StoragePort,
)

from app.memory.file_storage import FakeFileStorage, PostgresFileStorage
from app.memory.storage import FakeMemoryStorage, MemoryFactStorage
from app.storage.pending_media import (
    InMemoryPendingMediaStorage,
    RedisPendingMediaStorage,
)
from app.storage.s3_storage import S3Storage


def test_memory_ports_match_protocol() -> None:
    assert_conforms(FakeMemoryStorage, MemoryFactStoragePort)
    assert_conforms(MemoryFactStorage, MemoryFactStoragePort)


def test_file_ports_match_protocol() -> None:
    assert_conforms(FakeFileStorage, FileStoragePort)
    assert_conforms(PostgresFileStorage, FileStoragePort)


def test_pending_media_match_protocol() -> None:
    assert_conforms(InMemoryPendingMediaStorage, PendingMediaStoragePort)
    assert_conforms(RedisPendingMediaStorage, PendingMediaStoragePort)


def test_s3_storage_matches_protocol() -> None:
    assert_conforms(S3Storage, S3StoragePort)
