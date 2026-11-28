"""Blob storage interface. The MVP uses a persistent mounted filesystem; object storage can implement
the same protocol later without touching callers."""

from __future__ import annotations

import asyncio
import os
import re
import shutil
import unicodedata
from pathlib import Path
from typing import Protocol


class BlobStorage(Protocol):
    async def put(self, key: str, data: bytes) -> None: ...
    async def get(self, key: str) -> bytes: ...
    async def delete(self, key: str) -> None: ...
    async def delete_prefix(self, prefix: str) -> None: ...
    async def exists(self, key: str) -> bool: ...
    def local_path(self, key: str) -> Path | None: ...
    async def healthcheck(self) -> None: ...


_SAFE_KEY = re.compile(r"^[A-Za-z0-9_\-./]+$")


class LocalFileStorage:
    def __init__(self, root: str | os.PathLike[str]) -> None:
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        if not _SAFE_KEY.match(key) or ".." in key.split("/") or key.startswith("/"):
            raise ValueError("Invalid storage key")
        path = (self.root / key).resolve()
        if self.root not in path.parents and path != self.root:
            raise ValueError("Storage key escapes storage root")
        return path

    def local_path(self, key: str) -> Path | None:
        return self._path(key)

    async def put(self, key: str, data: bytes) -> None:
        path = self._path(key)

        def _write() -> None:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(path.suffix + ".tmp")
            tmp.write_bytes(data)
            os.replace(tmp, path)

        await asyncio.to_thread(_write)

    async def get(self, key: str) -> bytes:
        return await asyncio.to_thread(self._path(key).read_bytes)

    async def exists(self, key: str) -> bool:
        return await asyncio.to_thread(self._path(key).exists)

    async def delete(self, key: str) -> None:
        path = self._path(key)
        await asyncio.to_thread(lambda: path.unlink(missing_ok=True))

    async def delete_prefix(self, prefix: str) -> None:
        path = self._path(prefix.rstrip("/"))
        await asyncio.to_thread(lambda: shutil.rmtree(path, ignore_errors=True))

    async def healthcheck(self) -> None:
        probe = self.root / ".healthcheck"
        await asyncio.to_thread(probe.write_text, "ok")


def sanitize_filename(name: str, max_length: int = 120) -> str:
    """Strip directories, control characters and unsafe symbols from an uploaded filename."""
    name = unicodedata.normalize("NFKC", name or "")
    name = name.replace("\\", "/").split("/")[-1]
    name = re.sub(r"[^A-Za-z0-9._\- ]+", "_", name).strip(" ._")
    name = re.sub(r"\s+", "_", name)
    if not name:
        name = "file"
    stem, dot, ext = name.rpartition(".")
    if dot and len(ext) <= 10:
        stem = stem[: max_length - len(ext) - 1] or "file"
        return f"{stem}.{ext.lower()}"
    return name[:max_length]
