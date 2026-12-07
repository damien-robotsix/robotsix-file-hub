"""Unit tests for storage backend abstractions (local) and utilities."""

import tempfile
from unittest.mock import patch

import pytest

from src.robotsix_file_hub.config import Settings
from src.robotsix_file_hub.storage import (
    LocalStorageBackend,
    StorageError,
    StorageFullError,
    _get_storage,
    create_storage_backend,
)

# ---------------------------------------------------------------------------
# create_storage_backend factory
# ---------------------------------------------------------------------------


def test_create_storage_backend_default_is_local() -> None:
    """create_storage_backend() returns LocalStorageBackend."""
    backend = create_storage_backend()
    assert isinstance(backend, LocalStorageBackend)


def test_create_storage_backend_local() -> None:
    """create_storage_backend() uses configured local_storage_path."""
    with patch("src.robotsix_file_hub.storage.settings") as mock_settings:
        mock_settings.local_storage_path = "/tmp/test"
        backend = create_storage_backend()
        assert isinstance(backend, LocalStorageBackend)


# ---------------------------------------------------------------------------
# LocalStorageBackend direct unit tests
# ---------------------------------------------------------------------------


@pytest.fixture
def tmp_dir() -> str:
    """Temporary directory for LocalStorageBackend tests."""
    with tempfile.TemporaryDirectory() as d:
        yield d


@pytest.fixture
def local_backend(tmp_dir: str) -> LocalStorageBackend:
    """LocalStorageBackend pointing at the temp directory."""
    return LocalStorageBackend(base_path=tmp_dir)


async def test_local_save_creates_parent_dirs(tmp_dir: str) -> None:
    """save() creates the base_path directory if it does not exist."""
    import os

    base = os.path.join(tmp_dir, "nested", "sub")
    backend = LocalStorageBackend(base_path=base)
    path = await backend.save("test.txt", b"content")
    assert path.startswith(base)
    assert os.path.isdir(base)


async def test_local_save_and_get_roundtrip(local_backend: LocalStorageBackend) -> None:
    """Data saved can be retrieved with the same bytes."""
    content = b"roundtrip payload"
    path = await local_backend.save("myfile.bin", content)
    result = await local_backend.get(path)
    assert result == content


async def test_local_save_stream_roundtrip(local_backend: LocalStorageBackend) -> None:
    """save_stream() copies a readable stream to storage byte-for-byte."""
    import io

    content = b"streamed payload " * 1000
    path = await local_backend.save_stream("streamed.bin", io.BytesIO(content))
    assert await local_backend.get(path) == content


async def test_local_save_stream_enospc_raises_full_and_cleans_up(
    local_backend: LocalStorageBackend,
) -> None:
    """A full disk (OSError ENOSPC) mid-copy raises StorageFullError and leaves no file."""

    import errno

    class BrokenSource:
        """A readable source that fails with ENOSPC after its first read."""

        def __init__(self) -> None:
            self._reads = 0

        def read(self, size: int = -1) -> bytes:
            if self._reads == 0:
                self._reads += 1
                return b"x" * (1024 if size == -1 else size)
            raise OSError(errno.ENOSPC, "No space left on device")

    with pytest.raises(StorageFullError):
        await local_backend.save_stream("enospc.bin", BrokenSource())

    assert not (local_backend.base_path / "enospc.bin").exists()


async def test_local_save_stream_oserror_cleans_up_partial_file(
    local_backend: LocalStorageBackend,
) -> None:
    """A generic OSError mid-copy raises StorageError and leaves no file behind."""

    import errno

    class BrokenSource:
        """A readable source that fails with a generic OSError after its first read."""

        def __init__(self) -> None:
            self._reads = 0

        def read(self, size: int = -1) -> bytes:
            if self._reads == 0:
                self._reads += 1
                return b"y" * (1024 if size == -1 else size)
            raise OSError(errno.EIO, "Input/output error")

    with pytest.raises(StorageError):
        await local_backend.save_stream("eio.bin", BrokenSource())

    assert not (local_backend.base_path / "eio.bin").exists()


async def test_local_save_and_delete_roundtrip(local_backend: LocalStorageBackend) -> None:
    """Data saved can be deleted, and subsequent get raises StorageError."""
    path = await local_backend.save("to-delete.bin", b"tmp")
    await local_backend.delete(path)
    with pytest.raises(StorageError):
        await local_backend.get(path)


async def test_local_get_missing_file_raises_storage_error(
    local_backend: LocalStorageBackend,
) -> None:
    """Reading a non-existent path raises StorageError."""
    import os

    fake_path = os.path.join(local_backend.base_path, "does-not-exist")
    with pytest.raises(StorageError):
        await local_backend.get(fake_path)


async def test_local_delete_missing_ok(local_backend: LocalStorageBackend) -> None:
    """Deleting a non-existent path does not raise (missing_ok=True)."""
    import os

    fake_path = os.path.join(local_backend.base_path, "does-not-exist")
    # Should not raise
    await local_backend.delete(fake_path)


async def test_local_delete_then_delete_missing_ok(
    local_backend: LocalStorageBackend,
) -> None:
    """Deleting the same file twice: first succeeds, second is silent."""
    path = await local_backend.save("double-delete.bin", b"data")
    await local_backend.delete(path)
    # Second delete on same path should not raise (missing_ok)
    await local_backend.delete(path)


class TestCreateStorageBackend:
    """Tests for create_storage_backend factory."""

    def test_returns_local_backend(self) -> None:
        """create_storage_backend() always returns LocalStorageBackend."""
        local_settings = Settings(
            local_storage_path="/tmp/uploads",
        )
        with patch("src.robotsix_file_hub.storage.settings", local_settings):
            backend = create_storage_backend()

        assert isinstance(backend, LocalStorageBackend)
        assert str(backend.base_path) == "/tmp/uploads"


class TestGetStorage:
    """Tests for the _get_storage() lazy singleton helper."""

    def test_cache_miss_creates_backend(self) -> None:
        """First call creates a StorageBackend and caches it in _storage."""
        import src.robotsix_file_hub.storage as storage_module

        storage_module._storage = None  # reset singleton
        result = _get_storage()
        assert isinstance(result, LocalStorageBackend)
        assert storage_module._storage is result

    def test_cache_hit_returns_same_instance(self) -> None:
        """Second call returns the exact same object (identity check)."""
        import src.robotsix_file_hub.storage as storage_module

        first = _get_storage()
        second = _get_storage()
        assert first is second
        assert storage_module._storage is first

    async def test_concurrent_calls_return_same_instance(self) -> None:
        """Multiple concurrent calls all get the same singleton."""
        import asyncio

        import src.robotsix_file_hub.storage as storage_module

        storage_module._storage = None  # reset singleton

        async def get_in_task() -> object:
            # Simulate a context switch so tasks overlap
            await asyncio.sleep(0)
            return _get_storage()

        # Launch several tasks concurrently
        results = await asyncio.gather(
            get_in_task(),
            get_in_task(),
            get_in_task(),
        )
        # All must be the same instance
        assert results[0] is results[1] is results[2]
        assert storage_module._storage is results[0]
