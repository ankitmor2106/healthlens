"""Private medical document storage.

* ``SupabaseStorage`` — private Supabase Storage bucket via the Storage REST API (service role,
  server-side only) with short-lived signed URLs.
* ``LocalEncryptedStorage`` — files encrypted at rest with Fernet (AES-128-CBC + HMAC) under a
  local directory; short-lived HMAC-signed download tokens served by the API.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from functools import lru_cache
from pathlib import Path
from typing import Protocol
from urllib.parse import quote

import httpx
from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings
from app.core.errors import ConfigurationMissing, NotFoundError, ServiceUnavailable, UnauthorizedError
from app.core.logging import get_logger
from app.security.auth_providers import supabase_key_headers

log = get_logger(__name__)


class StorageBackend(Protocol):
    name: str

    def put(self, path: str, data: bytes, content_type: str) -> None: ...
    def get(self, path: str) -> bytes: ...
    def delete(self, path: str) -> None: ...
    def signed_url(self, path: str, user_id: str, download_name: str, content_type: str) -> str: ...


def _safe_path(path: str) -> str:
    if ".." in path or path.startswith("/") or "\\" in path:
        raise ValueError("invalid storage path")
    return path


class LocalEncryptedStorage:
    name = "local"

    def __init__(self) -> None:
        settings = get_settings()
        self.root = Path(settings.local_storage_dir)
        self.root.mkdir(parents=True, exist_ok=True)
        key = settings.storage_encryption_key.get_secret_value() if settings.storage_encryption_key else None
        if key is None:
            if settings.is_production:
                raise ConfigurationMissing("STORAGE_ENCRYPTION_KEY is required.")
            # Development only: derive a stable key from the JWT secret so restarts can read files.
            key = base64.urlsafe_b64encode(hashlib.sha256(settings.local_jwt_secret.get_secret_value().encode()).digest()).decode()
            log.warning("using derived development storage key; set STORAGE_ENCRYPTION_KEY")
        self.fernet = Fernet(key.encode() if isinstance(key, str) else key)
        self._sign_key = hashlib.sha256(b"file-token:" + key.encode()).digest()

    def _file(self, path: str) -> Path:
        return self.root / _safe_path(path)

    def put(self, path: str, data: bytes, content_type: str) -> None:
        f = self._file(path)
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(self.fernet.encrypt(data))

    def get(self, path: str) -> bytes:
        f = self._file(path)
        if not f.exists():
            raise NotFoundError("The stored report file was not found.", code="file_missing")
        try:
            return self.fernet.decrypt(f.read_bytes())
        except InvalidToken as exc:
            raise ServiceUnavailable("The stored file could not be decrypted.", code="file_decrypt_failed") from exc

    def delete(self, path: str) -> None:
        f = self._file(path)
        if f.exists():
            f.unlink()
        parent = f.parent
        while parent != self.root and parent.exists() and not any(parent.iterdir()):
            parent.rmdir()
            parent = parent.parent

    def signed_url(self, path: str, user_id: str, download_name: str, content_type: str) -> str:
        ttl = get_settings().signed_url_ttl_seconds
        payload = json.dumps(
            {"p": path, "u": user_id, "e": int(time.time()) + ttl, "n": download_name, "t": content_type}, separators=(",", ":")
        ).encode()
        body = base64.urlsafe_b64encode(payload).decode().rstrip("=")
        sig = base64.urlsafe_b64encode(hmac.new(self._sign_key, body.encode(), hashlib.sha256).digest()).decode().rstrip("=")
        return f"/api/v1/files/{body}.{sig}"

    def resolve_token(self, token: str, user_id: str) -> dict[str, str]:
        try:
            body, sig = token.split(".", 1)
        except ValueError as exc:
            raise UnauthorizedError("Invalid file link.", code="invalid_file_token") from exc
        expected = base64.urlsafe_b64encode(hmac.new(self._sign_key, body.encode(), hashlib.sha256).digest()).decode().rstrip("=")
        if not hmac.compare_digest(expected, sig):
            raise UnauthorizedError("Invalid file link.", code="invalid_file_token")
        data = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
        if data["e"] < time.time():
            raise UnauthorizedError("This file link has expired.", code="file_link_expired")
        if data["u"] != user_id:
            raise UnauthorizedError("This file link belongs to a different account.", code="invalid_file_token")
        return data


class SupabaseStorage:
    name = "supabase"

    def __init__(self) -> None:
        settings = get_settings()
        if not settings.supabase_url or not settings.supabase_service_role_key:
            raise ConfigurationMissing("Supabase Storage is not configured.")
        self.base = settings.supabase_url.rstrip("/") + "/storage/v1"
        self.bucket = settings.storage_bucket
        key = settings.supabase_service_role_key.get_secret_value()
        self.client = httpx.Client(timeout=60.0, headers=supabase_key_headers(key))

    def _url(self, path: str) -> str:
        return f"{self.base}/object/{self.bucket}/{quote(_safe_path(path))}"

    def put(self, path: str, data: bytes, content_type: str) -> None:
        try:
            resp = self.client.post(self._url(path), content=data, headers={"Content-Type": content_type, "x-upsert": "false"})
        except httpx.HTTPError as exc:
            raise ServiceUnavailable("Storage service is unreachable.", code="storage_unavailable") from exc
        if resp.status_code not in (200, 201):
            raise ServiceUnavailable("The file could not be stored.", code="storage_failed")

    def get(self, path: str) -> bytes:
        try:
            resp = self.client.get(self._url(path))
        except httpx.HTTPError as exc:
            raise ServiceUnavailable("Storage service is unreachable.", code="storage_unavailable") from exc
        if resp.status_code == 404 or resp.status_code == 400:
            raise NotFoundError("The stored report file was not found.", code="file_missing")
        if resp.status_code != 200:
            raise ServiceUnavailable("The file could not be retrieved.", code="storage_failed")
        return resp.content

    def delete(self, path: str) -> None:
        try:
            self.client.request("DELETE", f"{self.base}/object/{self.bucket}", json={"prefixes": [_safe_path(path)]})
        except httpx.HTTPError as exc:
            raise ServiceUnavailable("Storage service is unreachable.", code="storage_unavailable") from exc

    def signed_url(self, path: str, user_id: str, download_name: str, content_type: str) -> str:
        ttl = get_settings().signed_url_ttl_seconds
        try:
            resp = self.client.post(f"{self.base}/object/sign/{self.bucket}/{quote(_safe_path(path))}", json={"expiresIn": ttl})
        except httpx.HTTPError as exc:
            raise ServiceUnavailable("Storage service is unreachable.", code="storage_unavailable") from exc
        if resp.status_code != 200:
            raise ServiceUnavailable("A secure link could not be created.", code="storage_failed")
        signed = resp.json().get("signedURL") or resp.json().get("signedUrl")
        return f"{self.base}{signed}"


@lru_cache(maxsize=1)
def get_storage() -> StorageBackend:
    return SupabaseStorage() if get_settings().storage_backend == "supabase" else LocalEncryptedStorage()
