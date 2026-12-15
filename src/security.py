"""Security helpers for SkyFall.

Two concerns are handled here:

* **At-rest protection of API keys.**  Sensitive settings values are encrypted
  with Fernet before they are written to ``~/.skyfall/settings.json``.  The key
  itself lives in ``~/.skyfall/secret.key`` with ``0600`` permissions.  The rest
  of the code base keeps working with plaintext values, so encryption stays
  fully transparent.

* **A shared local access token** used by the MCP server and the graph bridge so
  other local processes cannot drive the OSINT tooling or the graph canvas.

Only ``cryptography`` (already a dependency) is required.
"""

from __future__ import annotations

import hmac
import os
import secrets as _secrets
import stat
import tempfile
import threading
from pathlib import Path

from loguru import logger

CONFIG_DIR = Path.home() / ".skyfall"
KEY_FILE = CONFIG_DIR / "secret.key"

ENC_PREFIX = "enc:v1:"


class SettingsEncryptionError(RuntimeError):
    """Raised when sensitive settings cannot be encrypted safely."""


#: Environment variable carrying the shared MCP / graph-bridge token.
TOKEN_ENV = "SKYFALL_MCP_TOKEN"
#: Settings keys that must never touch disk in plaintext.
SENSITIVE_KEYS = frozenset(
    {
        "tg_api_key",
        "telegram_api_hash",
        "telegram_phone",
        "intelligent_x_api_key",
        "hibp_api_key",
        "virustotal_api_key",
        "google_safe_api_key",
        "ipinfo_api_key",
        "github_token",
        "shodan_api_key",
        "numverify_api_key",
        "abstractapi_api_key",
        "trongrid_api_key",
        "etherscan_api_key",
        "bscscan_api_key",
        "tonapi_api_key",
        "helius_api_key",
        "abuseipdb_api_key",
        "greynoise_api_key",
        "whoisfreaks_api_key",
        "ipgeolocation_api_key",
        "ip2locationio_api_key",
        "leakcheck_api_key",
        "dehashed_email",
        "dehashed_api_key",
        "firms_map_key",
        "reddit_client_id",
        "reddit_client_secret",
    }
)

_fernet = None
_fernet_ready = False
_fernet_lock = threading.Lock()


def restrict_file(path: Path) -> None:
    """Best-effort chmod 0600 (owner read/write only)."""
    try:
        os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)
    except OSError as exc:  # pragma: no cover - platform dependent
        logger.debug(f"Could not restrict permissions on {path}: {exc}")


def ensure_config_dir() -> Path:
    """Create ``~/.skyfall`` and tighten it to ``0700``."""
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(CONFIG_DIR, stat.S_IRWXU)
    except OSError as exc:  # pragma: no cover - platform dependent
        logger.debug(f"Could not restrict permissions on {CONFIG_DIR}: {exc}")
    return CONFIG_DIR


def _restrict_secret(fd: int, path: Path) -> None:
    """Best-effort 0600 for a secret file.

    ``os.fchmod`` exists on Windows but raises ``PermissionError`` for
    read-only descriptors, so fall back to a path-based ``os.chmod``.
    """
    try:
        if hasattr(os, "fchmod"):
            os.fchmod(fd, stat.S_IRUSR | stat.S_IWUSR)
            return
    except OSError as exc:  # pragma: no cover - platform dependent
        logger.debug(f"fchmod failed on {path}: {exc}")
    try:
        os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)
    except OSError as exc:  # pragma: no cover - platform dependent
        logger.debug(f"Could not restrict permissions on {path}: {exc}")


def _read_or_create_secret(path: Path, create_value) -> tuple[bytes, bool]:
    """Atomically publish a mode-0600 secret and repair permissions when reading."""
    ensure_config_dir()
    created = False
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    except FileNotFoundError:
        value = create_value()
        fd, temporary_path = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
        try:
            _restrict_secret(fd, temporary_path)
            with os.fdopen(fd, "wb") as stream:
                fd = -1
                stream.write(value)
                stream.flush()
                os.fsync(stream.fileno())
            try:
                os.link(temporary_path, path)
                created = True
            except FileExistsError:
                pass
        finally:
            if fd >= 0:
                os.close(fd)
            os.unlink(temporary_path)
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))

    try:
        file_stat = os.fstat(fd)
        current_uid = getattr(os, "getuid", lambda: file_stat.st_uid)()
        if file_stat.st_uid != current_uid:
            raise OSError(f"Secret file is not owned by the current user: {path}")
        _restrict_secret(fd, path)
        with os.fdopen(fd, "rb") as stream:
            fd = -1
            value = stream.read()
        if not value:
            raise OSError(f"Secret file is empty: {path}")
        return value, created
    finally:
        if fd >= 0:
            os.close(fd)


def _get_fernet():
    global _fernet, _fernet_ready
    with _fernet_lock:
        if _fernet_ready:
            if _fernet is None:
                raise SettingsEncryptionError(
                    "Secret storage is unavailable; sensitive settings were not saved."
                )
            return _fernet

        try:
            from cryptography.fernet import Fernet
        # pragma: no cover - cryptography is a hard dependency
        except ImportError as exc:
            _fernet_ready = True
            raise SettingsEncryptionError(
                "cryptography is unavailable; sensitive settings were not saved."
            ) from exc

        try:
            ensure_config_dir()
            key, created = _read_or_create_secret(KEY_FILE, Fernet.generate_key)
            key = key.strip()
            if not key:
                raise OSError(f"Secret key file is empty: {KEY_FILE}")
            if created:
                logger.info(f"Generated secret storage key at {KEY_FILE}")
            _fernet = Fernet(key)
        except Exception as exc:
            _fernet_ready = True
            raise SettingsEncryptionError(
                "Secret storage is unavailable; sensitive settings were not saved."
            ) from exc
        _fernet_ready = True
        return _fernet


def is_encrypted(value: object) -> bool:
    return isinstance(value, str) and value.startswith(ENC_PREFIX)


def encrypt(value: str) -> str:
    """Encrypt a sensitive value, raising if encryption is unavailable."""
    if not isinstance(value, str) or not value or is_encrypted(value):
        return value
    try:
        fernet = _get_fernet()
        return ENC_PREFIX + fernet.encrypt(value.encode()).decode()
    except Exception as exc:  # pragma: no cover
        if isinstance(exc, SettingsEncryptionError):
            raise
        raise SettingsEncryptionError(
            "Sensitive settings could not be encrypted; they were not saved."
        ) from exc


def decrypt(value: str) -> str:
    """Decrypt a single value. Plaintext values are returned unchanged."""
    if not is_encrypted(value):
        return value
    fernet = _get_fernet()
    try:
        return fernet.decrypt(value[len(ENC_PREFIX) :].encode()).decode()
    except Exception as exc:
        raise SettingsEncryptionError(
            "A stored secret could not be decrypted; settings were not saved."
        ) from exc


def encrypt_settings(data: dict) -> dict:
    """Return a copy of ``data`` with :data:`SENSITIVE_KEYS` values encrypted."""
    return {
        key: (encrypt(val) if key in SENSITIVE_KEYS else val)
        for key, val in data.items()
    }


def decrypt_settings(data: dict) -> dict:
    """Return a copy of ``data`` with encrypted sensitive values decrypted.

    Plaintext values are left untouched so existing settings files migrate on
    the next save.
    """
    return {
        key: (decrypt(val) if key in SENSITIVE_KEYS else val)
        for key, val in data.items()
    }


def get_or_create_token(name: str = "mcp_token") -> str:
    """Return the shared local access token, generating it on first use."""
    ensure_config_dir()
    path = CONFIG_DIR / name
    token_data, created = _read_or_create_secret(
        path, lambda: _secrets.token_urlsafe(32).encode("utf-8")
    )
    token = token_data.decode("utf-8").strip()
    if not token:
        raise OSError(f"Secret token file is empty: {path}")
    if created:
        logger.info(f"Generated local access token at {path}")
    return token


def read_token(name: str = "mcp_token") -> str:
    """Token from the environment when set, otherwise from the token file."""
    env = os.environ.get(TOKEN_ENV)
    if env and env.strip():
        return env.strip()
    return get_or_create_token(name)


def tokens_equal(expected: str, provided: object) -> bool:
    """Constant-time comparison that tolerates non-string input."""
    if not expected or not isinstance(provided, str):
        return False
    return hmac.compare_digest(expected, provided)
