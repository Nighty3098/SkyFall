"""Shared Telegram session location.

All Telegram features (the login window, the OSINT tab, graph transforms and
the channel downloader) point at the same SQLite session file so authorizing
once is enough.  The file lives in ``~/.skyfall`` next to the other SkyFall
configuration; case-specific media and databases stay in their case folders.

An explicit ``session_path`` in a module configuration always overrides the
shared default, which keeps embedding use-cases and tests isolated.
"""

from __future__ import annotations

import os
from pathlib import Path

SESSION_NAME = "tg_session.session"


def default_config_dir() -> Path:
    """Return SkyFall's per-user configuration directory."""
    return Path.home() / ".skyfall"


def default_session_dir() -> Path:
    """Return the directory holding the shared Telegram session file."""
    return default_config_dir()


def default_data_dir() -> Path:
    """Return the default data directory used when no case is open."""
    return default_config_dir() / "data"


def resolve_session_dir(
    config: dict | None = None, fallback: str | os.PathLike | None = None
) -> str:
    """Resolve the directory that stores ``tg_session.session``.

    Only an explicit ``session_path`` overrides the shared default.  The
    legacy ``path`` key identifies data/media storage and must not silently
    move the session out of ``~/.skyfall``.
    """
    if isinstance(config, dict):
        explicit = config.get("session_path")
        if explicit:
            return str(explicit)
    if fallback:
        return str(fallback)
    return str(default_session_dir())


def ensure_session_dir(session_dir: str | os.PathLike | None = None) -> str:
    """Create the session directory if needed and return its absolute path."""
    base = Path(session_dir).expanduser() if session_dir else default_session_dir()
    base = base.absolute()
    base.mkdir(parents=True, exist_ok=True)
    return str(base)


def session_file_path(session_dir: str | os.PathLike | None = None) -> str:
    """Return the absolute path of the session file inside ``session_dir``."""
    base = Path(session_dir).expanduser() if session_dir else default_session_dir()
    return str((base.absolute() / SESSION_NAME))


__all__ = [
    "SESSION_NAME",
    "default_config_dir",
    "default_data_dir",
    "default_session_dir",
    "ensure_session_dir",
    "resolve_session_dir",
    "session_file_path",
]
