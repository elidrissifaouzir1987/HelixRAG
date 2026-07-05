"""BlobStore — stockage des fichiers bruts derrière interface (constitution IV).

Implémentation 002 : disque local, clé = sha256 (dédup naturelle au niveau blob).
MinIO/S3 = future implémentation de la même interface.
"""

from __future__ import annotations

import hashlib
import os
import tempfile
from pathlib import Path
from typing import Protocol


class BlobStore(Protocol):
    async def put(self, data: bytes) -> str:
        """Stocke et retourne la clé (idempotent)."""
        ...

    async def get(self, key: str) -> bytes: ...

    async def path(self, key: str) -> Path:
        """Chemin local lisible (pour ffmpeg/outils externes)."""
        ...

    async def exists(self, key: str) -> bool: ...


class LocalDiskBlobStore:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)

    def _path_for(self, key: str) -> Path:
        return self.root / key[:2] / key

    async def put(self, data: bytes) -> str:
        key = hashlib.sha256(data).hexdigest()
        target = self._path_for(key)
        if target.exists():
            return key
        target.parent.mkdir(parents=True, exist_ok=True)
        # Écriture atomique : jamais de blob à moitié écrit, même en cas de crash.
        fd, tmp_name = tempfile.mkstemp(dir=target.parent, suffix=".tmp")
        try:
            with os.fdopen(fd, "wb") as tmp:
                tmp.write(data)
            os.replace(tmp_name, target)
        except BaseException:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)
            raise
        return key

    async def get(self, key: str) -> bytes:
        return self._path_for(key).read_bytes()

    async def path(self, key: str) -> Path:
        return self._path_for(key)

    async def exists(self, key: str) -> bool:
        return self._path_for(key).exists()
