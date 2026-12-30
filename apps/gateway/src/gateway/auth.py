"""API key authentication.

Keys are high-entropy secrets. At rest we store a random salt and
``sha256(salt || key)``; plaintext keys exist only at issuance time. Lookup uses
a non-secret prefix, and comparison is constant-time.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta
from pathlib import Path

from pydantic import BaseModel

from gateway.errors import AuthenticationError

KEY_SCHEME = "vllm_live"
KEY_PREFIX_LEN = 12


class KeyRecord(BaseModel):
    """Stored key metadata. Never store the plaintext key here."""

    id: str
    prefix: str
    salt: str
    hash: str
    name: str = ""
    created_at: str
    enabled: bool = True
    expires_at: str | None = None
    rpm: int | None = None
    tpm: int | None = None


def _now() -> datetime:
    return datetime.now(UTC)


def hash_key(secret: str, salt: str) -> str:
    """Return ``sha256(salt || key)`` as hex."""

    digest = hashlib.sha256(bytes.fromhex(salt) + secret.encode("utf-8"))
    return digest.hexdigest()


def verify_key(secret: str, record: KeyRecord) -> bool:
    """Constant-time verification of a key against a stored record."""

    candidate = hash_key(secret, record.salt)
    return hmac.compare_digest(candidate, record.hash)


def generate_key(
    *,
    name: str = "",
    expires_days: int | None = None,
    rpm: int | None = None,
    tpm: int | None = None,
) -> tuple[str, KeyRecord]:
    """Create a new key. Returns ``(plaintext, record)``.

    The plaintext is shown once and is never persisted.
    """

    secret = f"{KEY_SCHEME}_{secrets.token_hex(24)}"
    salt = secrets.token_hex(16)
    expires_at = None
    if expires_days is not None:
        expires_at = (_now() + timedelta(days=expires_days)).isoformat()
    record = KeyRecord(
        id=secrets.token_hex(8),
        prefix=secret[:KEY_PREFIX_LEN],
        salt=salt,
        hash=hash_key(secret, salt),
        name=name,
        created_at=_now().isoformat(),
        expires_at=expires_at,
        rpm=rpm,
        tpm=tpm,
    )
    return secret, record


def authenticate(
    authorization: str | None,
    store: KeyStore,
    *,
    auth_required: bool = True,
) -> KeyRecord:
    """Resolve an ``Authorization`` header to a key record.

    Raises :class:`AuthenticationError` with a generic message on any failure so
    the response does not reveal whether a key exists.
    """

    if not auth_required:
        return KeyRecord(
            id="anonymous",
            prefix="-",
            salt="",
            hash="",
            name="anonymous",
            created_at=_now().isoformat(),
        )

    if not authorization:
        raise AuthenticationError("Missing Authorization header")
    if not authorization.startswith("Bearer "):
        raise AuthenticationError("Malformed Authorization header; expected 'Bearer <key>'")

    token = authorization[len("Bearer ") :].strip()
    if not token:
        raise AuthenticationError("Empty API key")

    record = store.get_by_prefix(token[:KEY_PREFIX_LEN])
    if record is None or not verify_key(token, record):
        raise AuthenticationError("Invalid API key")
    if not record.enabled:
        raise AuthenticationError("API key revoked")
    if record.expires_at is not None:
        expires = datetime.fromisoformat(record.expires_at)
        if _now() >= expires:
            raise AuthenticationError("API key expired")
    return record


class KeyStore:
    """File-backed store of hashed key records.

    The reader reloads when the file changes on disk, so keys created by the
    CLI (or another process on the same volume) are picked up without a
    restart. Single-node assumption: no locking beyond atomic-ish writes.
    """

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self._records: dict[str, KeyRecord] = {}
        self._mtime: int | None = None

    def load(self) -> None:
        import json

        self._mtime = self._current_mtime()
        if not self.path.exists():
            self._records = {}
            return
        raw = json.loads(self.path.read_text(encoding="utf-8"))
        self._records = {item["id"]: KeyRecord.model_validate(item) for item in raw.get("keys", [])}

    def save(self) -> None:
        import json

        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"keys": [record.model_dump() for record in self._records.values()]}
        self.path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        self._mtime = self._current_mtime()

    def _current_mtime(self) -> int | None:
        try:
            return self.path.stat().st_mtime_ns
        except OSError:
            return None

    def _reload_if_changed(self) -> None:
        mtime = self._current_mtime()
        if mtime != self._mtime:
            self.load()

    def add(self, record: KeyRecord) -> None:
        self._records[record.id] = record

    def get_by_prefix(self, prefix: str) -> KeyRecord | None:
        self._reload_if_changed()
        for record in self._records.values():
            if record.prefix == prefix:
                return record
        return None

    def list(self) -> list[KeyRecord]:
        return list(self._records.values())

    def revoke(self, key_id: str) -> bool:
        record = self._records.get(key_id)
        if record is None:
            return False
        record.enabled = False
        return True


__all__ = [
    "KeyRecord",
    "KeyStore",
    "authenticate",
    "generate_key",
    "hash_key",
    "verify_key",
]
