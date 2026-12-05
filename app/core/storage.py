from __future__ import annotations

import os
from pathlib import Path, PurePosixPath
from typing import Protocol, runtime_checkable


class StorageError(Exception):
    """Base error for object/media storage operations."""


class StoragePathError(ValueError):
    """Raised when a storage key is malformed or attempts path traversal."""


class StorageObjectNotFoundError(FileNotFoundError):
    """Raised when a requested storage object does not exist."""


@runtime_checkable
class StorageBackend(Protocol):
    """Minimal storage adapter interface for media and future binary attachments."""

    def put(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> None:
        ...

    def get(self, key: str) -> bytes:
        ...

    def delete(self, key: str) -> None:
        ...

    def exists(self, key: str) -> bool:
        ...


def normalize_storage_key(key: str) -> str:
    """
    Validates and normalizes a relative POSIX-style storage key.
    Rejects empty keys, null bytes, backslashes, absolute paths, and '..' traversal segments.
    """
    if not isinstance(key, str):
        raise StoragePathError("Storage key must be a string")
    raw = key.strip()
    if not raw or "\x00" in raw or "\\" in raw:
        raise StoragePathError("Invalid media storage path")
    if raw.startswith("/") or ":" in raw:
        raise StoragePathError("Invalid media storage path")

    pure = PurePosixPath(raw)
    if pure.is_absolute() or any(part in ("", ".", "..") for part in pure.parts):
        raise StoragePathError("Invalid media storage path")
    return "/".join(pure.parts)


def get_default_uploads_root() -> Path:
    configured = os.getenv("PRP_UPLOADS_DIR", "").strip()
    if configured:
        root = Path(configured).resolve()
    else:
        project_root = Path(__file__).resolve().parent.parent.parent
        root = (project_root / "uploads").resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


class LocalFilesystemStorage:
    """
    Self-hosted default StorageBackend backed by the local filesystem.
    Uses atomic writes (.tmp + os.replace) and strict root containment checks.
    """

    def __init__(self, root: Path | None = None) -> None:
        self._explicit_root = root.resolve() if root is not None else None

    @property
    def root(self) -> Path:
        if self._explicit_root is not None:
            self._explicit_root.mkdir(parents=True, exist_ok=True)
            return self._explicit_root
        return get_default_uploads_root()

    def resolve_path(self, key: str) -> Path:
        norm_key = normalize_storage_key(key)
        root = self.root
        candidate = (root / norm_key).resolve()
        if not candidate.is_relative_to(root):
            raise StoragePathError("Invalid media storage path")
        return candidate

    def put(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> None:
        target = self.resolve_path(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = target.with_suffix(target.suffix + ".tmp")
        tmp_path.write_bytes(data)
        os.replace(tmp_path, target)

    def get(self, key: str) -> bytes:
        target = self.resolve_path(key)
        if not target.is_file():
            raise StorageObjectNotFoundError(f"Storage object not found: {key}")
        return target.read_bytes()

    def delete(self, key: str) -> None:
        target = self.resolve_path(key)
        target.unlink(missing_ok=True)

    def exists(self, key: str) -> bool:
        target = self.resolve_path(key)
        return target.is_file()


class InMemoryStorage:
    """Lightweight in-memory StorageBackend for unit tests and backend-agnostic verification."""

    def __init__(self) -> None:
        self._objects: dict[str, tuple[bytes, str]] = {}

    def put(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> None:
        norm_key = normalize_storage_key(key)
        self._objects[norm_key] = (bytes(data), content_type)

    def get(self, key: str) -> bytes:
        norm_key = normalize_storage_key(key)
        entry = self._objects.get(norm_key)
        if entry is None:
            raise StorageObjectNotFoundError(f"Storage object not found: {key}")
        return entry[0]

    def delete(self, key: str) -> None:
        norm_key = normalize_storage_key(key)
        self._objects.pop(norm_key, None)

    def exists(self, key: str) -> bool:
        norm_key = normalize_storage_key(key)
        return norm_key in self._objects

    def content_type_for(self, key: str) -> str | None:
        norm_key = normalize_storage_key(key)
        entry = self._objects.get(norm_key)
        return entry[1] if entry is not None else None


_storage_override: StorageBackend | None = None
_default_local_storage = LocalFilesystemStorage()


def set_storage_backend(backend: StorageBackend | None) -> None:
    """Overrides the active StorageBackend (pass None to restore default)."""
    global _storage_override
    _storage_override = backend


def get_storage_backend() -> StorageBackend:
    """Returns the configured StorageBackend (defaults to LocalFilesystemStorage)."""
    if _storage_override is not None:
        return _storage_override
    backend_name = os.getenv("PRP_STORAGE_BACKEND", "local").strip().lower() or "local"
    if backend_name == "local":
        return _default_local_storage
    raise ValueError(f"Unsupported PRP_STORAGE_BACKEND '{backend_name}'. Supported: 'local'.")
