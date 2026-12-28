"""Telethon ports of the portable Maltego Telegram transforms.

The module contains pure parsing helpers plus graph transform handlers for the
Telegram actions that need MTProto: bot referral resolution, deleted-post gaps,
forwarded users, compressed-image OS fingerprinting, phone lookup, profile
groups, profile IP discovery and sticker-set ownership.
"""

from __future__ import annotations

import asyncio
import atexit
import base64
import inspect
import io
import ipaddress
import json
import logging
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from PIL import ExifTags, Image
from telethon import functions
from telethon.tl import types as tl_types
from telethon.tl.types import (
    InputPhoneContact,
    InputStickerSetShortName,
    InputUser,
    MessageEntityTextUrl,
    MessageEntityUrl,
    PeerChannel,
    PeerChat,
    PeerUser,
)

from src.modules.tg.proxy import (
    proxy_url_for,
    proxy_url_from_settings,
    refresh_engine_proxy,
)
from src.transforms.models import ChildNodeDef, TransformResult

logger = logging.getLogger(__name__)

# Telegram's default profile palette (also used for generated avatars).
PALETTE = [
    "#d45246",
    "#46ba43",
    "#e5ca77",
    "#408acf",
    "#6c61df",
    "#d95574",
    "#359ad4",
    "#f68136",
]
MAP = [0, 7, 4, 1, 6, 3, 5]

MESSAGE_LIMIT = 100
MAX_DESCRIPTION_LEN = 120
MAX_REFERRAL_GROUPS = 15

_TG_LINK_RE = re.compile(
    r"(?:https?://)?(?:www\.)?(?:t\.me|telegram\.me|telegram\.dog)/([^\s/?#]+)",
    re.IGNORECASE,
)
_TME_URL_RE = re.compile(
    r"(?:https?://|tg://|(?:www\.)?(?:t\.me|telegram\.me|telegram\.dog)/)"
    r"[^\s<>\"'()\[\]]+",
    re.IGNORECASE,
)
_BASE64_RE = re.compile(r"^[A-Za-z0-9+/=\s]+$")

_TGSCAN_PROD_URL = "https://api.tgdev.io/tgscan/v1/search"
_TGSCAN_TEST_URL = "https://api.tgdev.io/tgscan/v1/test/search"

_REFERRAL_PARAMS = (
    "start",
    "startapp",
    "startgroup",
    "startattach",
    "ref",
    "referral",
    "code",
)
_CHANNEL_REFERRAL_PARAMS = (
    "start",
    "startapp",
    "startgroup",
    "startattach",
    "ref",
    "referral",
)
_GROUP_SEARCH_BOT = "tgscanrobot"
_USER_LOOKUP_BOT = "usinfobot"
_RESERVED_PATHS = {
    "s",
    "c",
    "joinchat",
    "addstickers",
    "addemoji",
    "addtheme",
    "share",
    "login",
    "iv",
    "contact",
    "invoice",
    "socks",
    "proxy",
    "setlanguage",
}

try:
    from pytgcalls import PyTgCalls  # type: ignore[import-not-found]
    from pytgcalls.types import CallConfig  # type: ignore[import-not-found]
except Exception:  # pragma: no cover - optional dependency
    PyTgCalls = None
    CallConfig = None


# ---------------------------------------------------------------------------
# Generic helpers
# ---------------------------------------------------------------------------


def get_color(profile_id: int) -> str:
    """Return the deterministic Telegram accent colour for a peer ID."""
    return PALETTE[MAP[abs(int(profile_id)) % len(MAP)]]


def get_default_photo_b64(profile_id: int, size: int = 64) -> str:
    """Generate a solid-colour PNG avatar as base64 for profiles without photos."""
    color = get_color(profile_id)
    img = Image.new("RGB", (size, size), color)
    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    return base64.b64encode(buffer.getvalue()).decode("utf-8")


def normalize_identifier(value: str | None) -> str:
    """Strip t.me links, ``@`` markers and surrounding slashes."""
    if not value:
        return ""
    val = str(value).strip()
    val = re.sub(
        r"^https?://(?:www\.)?t\.me/(?:s/)?", "", val, flags=re.IGNORECASE
    )
    val = re.sub(r"^t\.me/", "", val, flags=re.IGNORECASE)
    return val.lstrip("@").strip("/ ")


def normalize_phone(phone: str | None) -> str:
    """Keep digits and an optional leading plus sign."""
    if not phone:
        return ""
    val = str(phone).strip()
    has_plus = val.startswith("+")
    digits = re.sub(r"\D", "", val)
    return f"+{digits}" if has_plus else digits


def _normalize_target(value: str) -> str:
    value = str(value or "").strip()
    if not value:
        raise ValueError("Enter a Telegram username, link or peer ID")
    if value.lower().startswith("tg://resolve?"):
        parsed = urllib.parse.urlparse(value)
        query = urllib.parse.parse_qs(parsed.query)
        value = (query.get("domain") or [""])[0] or value
    link = _TG_LINK_RE.search(value)
    if link:
        if "://" in value:
            parsed = urllib.parse.urlparse(value)
            path = [p for p in parsed.path.strip("/").split("/") if p]
        else:
            parsed = urllib.parse.urlparse(f"https://{value.lstrip('@')}")
            path = [p for p in parsed.path.strip("/").split("/") if p]
        if path and path[0].lower() == "c" and len(path) > 1:
            return f"-100{path[1]}"
        if path and path[0].lower() == "s" and len(path) > 1:
            value = path[1]
        else:
            value = link.group(1)
    value = value.split("?", 1)[0].split("/", 1)[0].lstrip("@")
    if not value:
        raise ValueError("Enter a Telegram username, link or peer ID")
    return value


def _value_text(value: Any) -> str:
    return str(value or "").strip()


def _first_field(text: str, names: tuple[str, ...]) -> str | None:
    if not text:
        return None
    for name in names:
        label = r"[\s_-]+".join(
            re.escape(part) for part in re.split(r"[\s_-]+", name) if part
        )
        match = re.search(
            rf"(?im)^\s*{label}\s*:\s*(.+?)\s*$",
            text,
        )
        if match and match.group(1).strip():
            return match.group(1).strip()
    return None


def _maybe_await(result: Any) -> Any:
    async def _resolve() -> Any:
        if inspect.isawaitable(result):
            return await result
        return result

    return _resolve()


async def _call_maybe_async(func: Any, *args: Any, **kwargs: Any) -> Any:
    result = func(*args, **kwargs)
    if inspect.isawaitable(result):
        result = await result
    return result


def _field_lines(fields: dict[str, object]) -> str:
    return "\n".join(
        f"{key}: {value}"
        for key, value in fields.items()
        if value is not None and value != ""
    )


def _child(node_title: str, entity_type: str, **fields: Any) -> ChildNodeDef:
    evidence = fields.pop("evidence", [])
    return ChildNodeDef(
        title=str(node_title),
        entity_type=entity_type,
        content=_field_lines(fields),
        evidence=[str(item) for item in evidence if item],
    )


def _error(label: str, exc: Exception) -> TransformResult:
    return TransformResult(content=f"{label} failed: {exc}")


def _display_name(entity: Any) -> str:
    title = getattr(entity, "title", None)
    if title:
        return str(title)
    first = getattr(entity, "first_name", None) or ""
    last = getattr(entity, "last_name", None) or ""
    full = " ".join(part for part in (first, last) if part)
    if full:
        return full
    username = getattr(entity, "username", None)
    if username:
        return str(username)
    return str(getattr(entity, "id", "") or "")


def _message_url(entity: Any, message: Any) -> str:
    username = getattr(entity, "username", None)
    if username:
        return f"https://t.me/{username}/{message.id}"
    peer_id = int(getattr(entity, "id", 0) or 0)
    bare_id = str(abs(peer_id))
    if peer_id < 0 and bare_id.startswith("100") and len(bare_id) > 3:
        bare_id = bare_id[3:]
    return f"https://t.me/c/{bare_id}/{message.id}"


async def _connect(modules: dict[str, Any]) -> Any:
    engine = modules.get("tg_osint")
    if engine is None:
        raise RuntimeError("Telegram OSINT module is unavailable")
    refresh_engine_proxy(engine, modules.get("proxy"))
    client = None
    getter = getattr(engine, "get_client", None)
    if callable(getter):
        try:
            client = await _call_maybe_async(getter)
        except Exception:
            client = None
    if client is None:
        client = getattr(engine, "client", None)
    if client is None:
        raise RuntimeError(
            "Telegram is not authorized. Sign in from the Telegram tab."
        )
    return client


async def _resolve_entity(client: Any, value: Any) -> Any:
    target_text = _value_text(value)
    target = _normalize_target(target_text)
    if target.lstrip("-").isdigit():
        target = int(target)
    return await _call_maybe_async(client.get_entity, target)


def _channel_target(value: Any) -> str:
    text = _value_text(value)
    if "\n" in text:
        field = _first_field(
            text,
            ("channel", "channel_id", "username", "link", "url", "id"),
        )
        if field:
            text = field
    return _normalize_target(text)


async def _resolve_channel(client: Any, value: Any) -> Any:
    target = _channel_target(value)
    if target.lstrip("-").isdigit():
        target = int(target)
    return await _call_maybe_async(client.get_entity, target)


def _peer_key(peer: Any) -> tuple[str, Any]:
    if isinstance(peer, PeerUser):
        return "user", peer.user_id
    if isinstance(peer, PeerChannel):
        return "channel", peer.channel_id
    if isinstance(peer, PeerChat):
        return "chat", peer.chat_id
    if hasattr(peer, "user_id"):
        return "user", peer.user_id
    if hasattr(peer, "channel_id"):
        return "channel", peer.channel_id
    if hasattr(peer, "chat_id"):
        return "chat", peer.chat_id
    return "unknown", str(peer)


def _forward_header(message: Any) -> Any:
    forwarded = getattr(message, "fwd_from", None)
    if forwarded is None:
        forwarded = getattr(message, "forward", None)
    return forwarded


def _is_forwarded(message: Any) -> bool:
    return _forward_header(message) is not None


def _forward_original(forwarded: Any) -> Any:
    return getattr(forwarded, "original_fwd", None) or forwarded


def _unmark_channel_id(value: Any) -> int | None:
    try:
        cid = int(value)
    except (TypeError, ValueError):
        return None
    if cid < 0:
        digits = str(-cid)
        if digits.startswith("100") and len(digits) > 3:
            return int(digits[3:])
    return cid


def _forwarded_channel_source(
    message: Any,
) -> tuple[int | None, Any, Any]:
    forwarded = _forward_header(message)
    if forwarded is None:
        return None, None, None
    original = _forward_original(forwarded)
    peer = getattr(original, "from_id", None)
    if peer is None:
        peer = getattr(forwarded, "from_id", None)
    if isinstance(peer, PeerChannel) or hasattr(peer, "channel_id"):
        chat = getattr(forwarded, "chat", None)
        return (
            _unmark_channel_id(getattr(peer, "channel_id", None)),
            peer,
            chat,
        )
    if isinstance(peer, PeerChat) or hasattr(peer, "chat_id"):
        chat = getattr(forwarded, "chat", None)
        chat_id = int(getattr(peer, "chat_id", 0) or 0)
        return (-abs(chat_id) if chat_id else None), peer, chat
    if isinstance(peer, PeerUser) or hasattr(peer, "user_id"):
        return None, None, None
    chat = getattr(forwarded, "chat", None)
    if chat is not None and getattr(chat, "id", None) is not None:
        return _unmark_channel_id(getattr(chat, "id")), chat, chat
    chat_id = getattr(forwarded, "chat_id", None)
    if chat_id:
        return _unmark_channel_id(chat_id), chat_id, None
    channel_post = getattr(original, "channel_post", None) or getattr(
        forwarded, "channel_post", None
    )
    if channel_post:
        return int(channel_post), None, None
    return None, None, None


def _user_deleted(user: Any) -> bool:
    return bool(
        getattr(user, "deleted", False)
        or getattr(user, "is_deleted", False)
    )


def _has_forward_identity(message: Any) -> bool:
    """Whether a message carries a forwarding sender/chat (not anonymous)."""
    forwarded = _forward_header(message)
    if forwarded is None:
        return False
    original = _forward_original(forwarded)
    for obj in (original, forwarded):
        for attr in ("from_id", "chat", "chat_id", "sender_id", "sender"):
            if getattr(obj, attr, None) is not None:
                return True
    return False


def _is_forwarded_from_another_chat(
    message: Any,
    channel: Any = None,
    clean_id: str | None = None,
) -> bool:
    """Reference-compatible forward filter (skips other-chat forwards only)."""
    forwarded = _forward_header(message)
    if forwarded is None:
        return False
    source_id, peer, chat = _forwarded_channel_source(message)
    if source_id is None and peer is None and chat is None:
        return False
    current_ids: set[int] = set()
    current_names: set[str] = set()
    if channel is not None:
        raw_id = getattr(channel, "id", None)
        if raw_id is not None:
            try:
                current_ids.add(int(raw_id))
                unmarked = _unmark_channel_id(raw_id)
                if unmarked is not None:
                    current_ids.add(unmarked)
            except (TypeError, ValueError):
                pass
        username = normalize_identifier(getattr(channel, "username", None)).lower()
        if username:
            current_names.add(username)
        title = str(getattr(channel, "title", None) or "").strip().lower()
        if title:
            current_names.add(title)
    if clean_id:
        normalized = normalize_identifier(clean_id).lower()
        if normalized:
            current_names.add(normalized)
    source_key = None
    if source_id is not None:
        try:
            source_key = int(source_id)
        except (TypeError, ValueError):
            source_key = None
    if source_key is not None:
        source_ids = {source_key}
        unmarked_source = _unmark_channel_id(source_key)
        if unmarked_source is not None:
            source_ids.add(unmarked_source)
        if source_ids & current_ids:
            return False
    names: set[str] = set()
    for obj in (chat, peer):
        if obj is None:
            continue
        username = getattr(obj, "username", None)
        if username:
            normalized = normalize_identifier(username).lower()
            if normalized:
                names.add(normalized)
        title = getattr(obj, "title", None)
        if title:
            names.add(str(title).strip().lower())
        first = getattr(obj, "first_name", None)
        if first:
            names.add(str(first).strip().lower())
    if names and names & current_names:
        return False
    return True


def _forwarded_user_source(message: Any) -> tuple[int | None, Any, str | None]:
    forwarded = _forward_header(message)
    if forwarded is None:
        return None, None, None
    original = _forward_original(forwarded)
    from_name = getattr(original, "from_name", None) or getattr(
        forwarded, "from_name", None
    )
    peer = getattr(original, "from_id", None)
    if peer is None:
        peer = getattr(forwarded, "from_id", None)
    if isinstance(peer, PeerUser) or hasattr(peer, "user_id"):
        return int(peer.user_id), None, from_name
    if (
        isinstance(peer, (PeerChannel, PeerChat))
        or hasattr(peer, "channel_id")
        or hasattr(peer, "chat_id")
    ):
        return None, None, from_name
    sender = getattr(forwarded, "sender", None)
    if sender is not None and getattr(sender, "id", None) is not None:
        if getattr(sender, "title", None) is None:
            return int(sender.id), sender, from_name
        return None, None, from_name
    sender_id = getattr(forwarded, "sender_id", None)
    if sender_id is not None:
        try:
            uid = int(sender_id)
        except (TypeError, ValueError):
            uid = 0
        if uid > 0 and not getattr(forwarded, "chat_id", None):
            return uid, None, from_name
    return None, None, from_name


def _raw_b64_from_data_uri(value: str | None) -> str | None:
    if not value:
        return None
    if value.startswith("data:"):
        return value.rsplit(",", 1)[-1]
    return value


async def _get_user(client: Any, identifier: Any) -> Any:
    """Resolve a user by ID or username, supporting Telethon and test fakes."""
    errors: list[Exception] = []
    get_entity = getattr(client, "get_entity", None)
    if callable(get_entity):
        try:
            entity = await _call_maybe_async(get_entity, identifier)
            if isinstance(entity, (list, tuple)):
                entity = entity[0] if entity else None
            if entity is not None:
                return entity
        except Exception as exc:  # noqa: BLE001 - try fallback shape
            errors.append(exc)
    get_users = getattr(client, "get_users", None)
    if callable(get_users):
        try:
            entity = await _call_maybe_async(get_users, identifier)
            if isinstance(entity, (list, tuple)):
                entity = entity[0] if entity else None
            if entity is not None:
                return entity
        except Exception as exc:  # noqa: BLE001 - report original failure
            errors.append(exc)
    if errors:
        raise errors[-1]
    return None


async def _invoke_request(
    client: Any,
    request: Any,
    fallback_name: str | None = None,
    fallback_args: tuple[Any, ...] = (),
    fallback_kwargs: dict[str, Any] | None = None,
) -> Any:
    """Invoke a Telethon TL request on real clients and minimal fakes."""
    fallback_kwargs = fallback_kwargs or {}
    errors: list[Exception] = []
    call = getattr(client, "__call__", None)
    if callable(call):
        try:
            return await _call_maybe_async(call, request)
        except TypeError as exc:
            errors.append(exc)
        except Exception as exc:  # noqa: BLE001 - fallback to fake helpers
            errors.append(exc)
            if fallback_name is None:
                invoke = getattr(client, "invoke", None)
                if callable(invoke):
                    try:
                        return await _call_maybe_async(invoke, request)
                    except Exception:
                        pass
                raise
    invoke = getattr(client, "invoke", None)
    if callable(invoke):
        try:
            return await _call_maybe_async(invoke, request)
        except TypeError as exc:
            errors.append(exc)
        except Exception as exc:  # noqa: BLE001 - fallback to fake helpers
            errors.append(exc)
            if fallback_name is None:
                raise
    if fallback_name:
        method = getattr(client, fallback_name, None)
        if callable(method):
            return await _call_maybe_async(
                method, *fallback_args, **fallback_kwargs
            )
    if errors:
        raise errors[-1]
    raise RuntimeError(
        f"Telegram client does not support {fallback_name or type(request).__name__}"
    )


# ---------------------------------------------------------------------------
# Media, avatars and text helpers
# ---------------------------------------------------------------------------


def _as_bytes(value: Any) -> bytes | None:
    if value is None:
        return None
    if isinstance(value, (bytes, bytearray, memoryview)):
        return bytes(value)
    for attr in ("getbuffer", "getvalue"):
        getter = getattr(value, attr, None)
        if callable(getter):
            try:
                data = bytes(getter())
                if data:
                    return data
            except Exception:  # noqa: BLE001 - try other converters
                pass
    read = getattr(value, "read", None)
    if callable(read):
        try:
            data = read()
            if isinstance(data, (bytes, bytearray, memoryview)):
                return bytes(data)
        except Exception:  # noqa: BLE001 - ignore unreadable result
            pass
    if isinstance(value, (str, os.PathLike)):
        try:
            path = Path(value)
            if path.is_file():
                return path.read_bytes()
        except (OSError, ValueError):
            return None
    return None


def _image_mime(data: bytes) -> str:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return "image/webp"
    return "image/jpeg"


def _data_uri_from_bytes(data: bytes) -> str:
    mime = _image_mime(data)
    return f"data:{mime};base64,{base64.b64encode(data).decode('utf-8')}"


def _data_uri_from_b64(value: str) -> str:
    if value.startswith("data:"):
        return value
    try:
        raw = base64.b64decode(value)
    except Exception:  # noqa: BLE001 - fall back to png mime
        return f"data:image/png;base64,{value}"
    return _data_uri_from_bytes(raw)


def data_uri_to_b64(value: str | None) -> str | None:
    """Extract raw base64 from a data URI (or return the value unchanged)."""
    return _raw_b64_from_data_uri(value)


async def _download_media_bytes(
    client: Any,
    target: Any,
    *,
    thumb: Any = None,
    fallback_full: bool = True,
) -> bytes | None:
    download = getattr(client, "download_media", None)
    if not callable(download) or target is None:
        return None
    attempts: list[dict[str, Any]] = []
    if thumb is not None:
        attempts.append({"file": bytes, "thumb": thumb})
    if fallback_full or thumb is None:
        attempts.append({"file": bytes})
        attempts.append({})
        attempts.append({"in_memory": True})
    for kwargs in attempts:
        try:
            result = await _call_maybe_async(download, target, **kwargs)
        except TypeError:
            continue
        except Exception:  # noqa: BLE001 - try the next download shape
            continue
        data = _as_bytes(result)
        if data:
            return data
    return None


def _thumbnail_sizes(obj: Any) -> list[Any]:
    if obj is None:
        return []
    for attr in ("thumbs", "sizes"):
        value = getattr(obj, attr, None)
        if value:
            return list(value)
    return []


def _preview_sources(message: Any, media_obj: Any = None) -> list[Any]:
    sources: list[Any] = []
    media = getattr(message, "media", None)
    for candidate in (
        media_obj,
        getattr(media, "photo", None) if media is not None else None,
        getattr(media, "document", None) if media is not None else None,
        message,
    ):
        if candidate is not None and candidate not in sources:
            sources.append(candidate)
    return sources


async def _preview_data_uri(
    client: Any, message: Any, media_obj: Any = None
) -> str | None:
    if not callable(getattr(client, "download_media", None)):
        return None
    sources = _preview_sources(message, media_obj)
    thumbs: list[Any] = []
    for source in sources:
        # Avoid treating a bare object() fake as having no thumbnail sizes.
        if isinstance(source, (str, bytes, bytearray)):
            continue
        thumbs = _thumbnail_sizes(source)
        if thumbs:
            break
    targets = [message, media_obj]
    if thumbs:
        # Reference: once a thumbnail exists, only the thumbnail is fetched;
        # a failed thumbnail download does not fall back to the full file.
        for target in targets:
            if target is None:
                continue
            data = await _download_media_bytes(
                client, target, thumb=thumbs[0], fallback_full=False
            )
            if data:
                return _data_uri_from_bytes(data)
        return None
    for target in targets:
        if target is None:
            continue
        data = await _download_media_bytes(client, target)
        if data:
            return _data_uri_from_bytes(data)
    return None


async def _download_full_bytes(client: Any, target: Any) -> bytes | None:
    return await _download_media_bytes(client, target)


async def _download_file_bytes(client: Any, target: Any) -> bytes | None:
    download = getattr(client, "download_file", None)
    if not callable(download) or target is None:
        return None
    for kwargs in ({"file": bytes}, {}):
        try:
            result = await _call_maybe_async(download, target, **kwargs)
        except Exception:  # noqa: BLE001 - try the next download shape
            continue
        data = _as_bytes(result)
        if data:
            return data
    return None


async def download_avatar_b64(client: Any, entity_obj: Any) -> str | None:
    """Download an entity avatar via MTProto, or return a default avatar."""
    if entity_obj is None:
        return None
    entity_id = getattr(entity_obj, "id", None)
    photo = getattr(entity_obj, "photo", None)
    if photo:
        download = getattr(client, "download_profile_photo", None)
        if callable(download):
            for kwargs in ({"file": bytes}, {"in_memory": True}):
                try:
                    result = await _call_maybe_async(
                        download, entity_obj, **kwargs
                    )
                except TypeError:
                    continue
                except Exception:  # noqa: BLE001 - default avatar below
                    break
                data = _as_bytes(result)
                if data:
                    return base64.b64encode(data).decode("utf-8")
        data = await _download_media_bytes(client, entity_obj)
        if data:
            return base64.b64encode(data).decode("utf-8")
    if entity_id is not None:
        try:
            return get_default_photo_b64(int(entity_id))
        except (TypeError, ValueError):
            return None
    return None


def extract_text_slice(
    text: str | None, offset: int, length: int
) -> str | None:
    """Extract an entity substring using Telegram UTF-16 offsets."""
    if not text or offset < 0 or length <= 0:
        return None
    try:
        encoded = text.encode("utf-16-le")
        start = offset * 2
        end = (offset + length) * 2
        result = encoded[start:end].decode("utf-16-le", errors="replace").strip()
        return result or None
    except Exception:  # noqa: BLE001 - use Python slicing fallback
        fallback = text[offset : offset + length].strip()
        return fallback or None


def extract_group_links_from_text(
    text: str | None, entities: list[Any] | None = None
) -> list[str]:
    """Extract group usernames or invite links from bot response text."""
    if not text:
        return []
    results: list[str] = []

    def add(value: str) -> None:
        if value and value not in results:
            results.append(value)

    for match in re.findall(r"@([a-zA-Z0-9_]{4,})", text):
        add(match)
    for match in re.findall(
        r"(?:https?://)?t\.me/([a-zA-Z0-9_]{4,})", text
    ):
        add(match)
    for entity in entities or []:
        if isinstance(entity, MessageEntityTextUrl) and entity.url:
            match = re.search(r"t\.me/([a-zA-Z0-9_]{4,})", entity.url)
            if match:
                add(match.group(1))
        elif isinstance(entity, MessageEntityUrl):
            value = getattr(entity, "url", None)
            if value:
                match = re.search(r"t\.me/([a-zA-Z0-9_]{4,})", value)
                if match:
                    add(match.group(1))
    return results


def extract_username_from_text(text: str | None) -> str | None:
    """Extract a Telegram username from bot response text."""
    if not text:
        return None
    cleaned = re.sub(r"[\u200b-\u200f\u2060-\u206f]", "", text)
    symbol_match = re.search(
        r"[\U0001f310\U0001f464\U0001f466\U0001f3fb\U0001f466"
        r"\U0001f467\U0001f468\U0001f469]"
        r"\s*@?([a-zA-Z0-9_]{4,32})\b",
        cleaned,
    )
    if symbol_match:
        cand = symbol_match.group(1).lstrip("@")
        if not cand.isdigit() and cand.lower() not in {"user", "bot", "none"}:
            return cand
    at_match = re.search(r"@([a-zA-Z0-9_]{4,32})\b", cleaned)
    if at_match:
        return at_match.group(1)
    tme_match = re.search(
        r"(?:https?://)?t\.me/([a-zA-Z0-9_]{4,32})\b", cleaned
    )
    if tme_match:
        return tme_match.group(1)
    label_match = re.search(
        r"(?:username|login|user)\s*[:=]\s*@?([a-zA-Z0-9_]{4,32})\b",
        cleaned,
        re.IGNORECASE,
    )
    if label_match:
        return label_match.group(1)
    for line in cleaned.splitlines():
        line = line.strip().strip("`*_\":, \t")
        match = re.match(r"^@?([a-zA-Z][a-zA-Z0-9_]{3,31})$", line)
        if match:
            cand = match.group(1)
            if cand.lower() not in {
                "user",
                "bot",
                "none",
                "null",
                "false",
                "true",
                "info",
                "telegram",
            }:
                return cand
    return None


async def _query_inline_bot(
    client: Any, bot_username: str, query_text: str
) -> list[Any]:
    clean_bot = normalize_identifier(bot_username)
    if not clean_bot:
        return []
    try:
        inline_query = getattr(client, "inline_query", None)
        if callable(inline_query):
            results = await _call_maybe_async(
                inline_query, clean_bot, query_text
            )
        else:
            legacy = getattr(client, "get_inline_bot_results", None)
            if not callable(legacy):
                return []
            results = await _call_maybe_async(legacy, clean_bot, query_text)
        if hasattr(results, "results"):
            results = results.results
        return list(results or [])
    except Exception as exc:  # noqa: BLE001 - optional bot fallback
        logger.debug("Inline bot query to @%s failed: %s", clean_bot, exc)
        return []


async def _query_bot_dialog(
    client: Any,
    bot_username: str,
    query_text: str,
    timeout: float = 12.0,
) -> Any:
    clean_bot = normalize_identifier(bot_username)
    if not clean_bot:
        return None
    try:
        send = getattr(client, "send_message", None)
        if not callable(send):
            return None
        sent = await _call_maybe_async(send, clean_bot, query_text)
        sent_id = getattr(sent, "id", 0) or 0
        elapsed = 0.0
        poll_interval = 1.0
        while elapsed < timeout:
            await asyncio.sleep(poll_interval)
            elapsed += poll_interval
            iter_messages = getattr(client, "iter_messages", None)
            if not callable(iter_messages):
                return None
            async for message in iter_messages(clean_bot, limit=5):
                if (
                    int(getattr(message, "id", 0) or 0) > sent_id
                    and not getattr(message, "outgoing", False)
                ):
                    return message
    except Exception as exc:  # noqa: BLE001 - optional bot fallback
        logger.debug("Bot dialog with @%s failed: %s", clean_bot, exc)
    return None


def _inline_result_texts(result: Any) -> list[str]:
    texts: list[str] = []
    message = getattr(result, "message", None)
    send_message = getattr(result, "send_message", None)
    for obj in (message, send_message):
        if obj is None:
            continue
        for attr in ("message", "text"):
            value = getattr(obj, attr, None)
            if isinstance(value, str) and value.strip():
                texts.append(value)
    for attr in ("description", "title"):
        value = getattr(result, attr, None)
        if isinstance(value, str) and value.strip():
            texts.append(value)
    return texts


def _module_config(modules: dict[str, Any]) -> dict[str, Any]:
    config: dict[str, Any] = {}
    settings = modules.get("settings")
    if settings is not None:
        for key in dir(settings):
            if key.startswith("_"):
                continue
            try:
                value = getattr(settings, key)
            except Exception:  # noqa: BLE001 - ignore unusual properties
                continue
            if not callable(value) and isinstance(
                value, (str, int, float, bool, dict)
            ):
                config[key] = value
    engine = modules.get("tg_osint")
    engine_config = getattr(engine, "config", None)
    if isinstance(engine_config, dict):
        config.update(engine_config)
    for key, value in modules.items():
        if isinstance(value, (str, int, float, bool, dict)):
            config.setdefault(key, value)
    return config


def _setting_value(
    modules: dict[str, Any], names: tuple[str, ...], default: Any = ""
) -> Any:
    config = _module_config(modules)
    for name in names:
        value = config.get(name)
        if value not in (None, ""):
            return value
        for key, candidate in config.items():
            if key.lower() == name.lower() and candidate not in (None, ""):
                return candidate
    return default


def _scan_limit(modules: dict[str, Any] | None, default: int = MESSAGE_LIMIT) -> int:
    raw = _setting_value(
        modules or {},
        ("limit", "LIMIT", "message_limit", "MESSAGE_LIMIT"),
        None,
    )
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return default
    return value if value > 0 else default


def _concurrency(
    modules: dict[str, Any] | None, default: int = 10
) -> int:
    raw = _setting_value(
        modules or {},
        ("concurrency", "CONCURRENCY"),
        None,
    )
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return default
    return value if value > 0 else default


def _configured_timeout(
    modules: dict[str, Any] | None,
    settings: Any = None,
    default: float = 15.0,
) -> float:
    combined = dict(modules or {})
    if settings is not None and "settings" not in combined:
        combined["settings"] = settings
    raw = _setting_value(combined, ("timeout", "TIMEOUT"), None)
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return default
    return value if value > 0 else default


def _truthy(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value or "").strip().lower() in {"1", "true", "yes", "test"}


# ---------------------------------------------------------------------------
# Person/profile helpers
# ---------------------------------------------------------------------------


async def _profile_evidence(
    client: Any, user: Any, extra_evidence: list[str] | None = None
) -> list[str]:
    evidence: list[str] = []
    username = getattr(user, "username", None)
    if username:
        evidence.append(f"https://t.me/{username}")
    if extra_evidence:
        evidence.extend(str(item) for item in extra_evidence if item)
    avatar_b64 = await download_avatar_b64(client, user)
    if avatar_b64:
        evidence.append(_data_uri_from_b64(avatar_b64))
    return evidence


async def _profile_child(
    client: Any,
    user: Any,
    *,
    extra_fields: dict[str, object] | None = None,
    extra_evidence: list[str] | None = None,
    entity_type: str = "Telegram Profile",
) -> ChildNodeDef:
    username = getattr(user, "username", None)
    first = getattr(user, "first_name", None) or ""
    last = getattr(user, "last_name", None) or ""
    full_name = " ".join(part for part in (first, last) if part).strip()
    fields: dict[str, object] = {
        "ID": getattr(user, "id", None),
        "Username": f"@{username}" if username else None,
        "Name": full_name or _display_name(user),
        "Phone": getattr(user, "phone", None)
        or getattr(user, "phone_number", None),
        "Bot": getattr(user, "bot", None)
        if getattr(user, "bot", None) is not None
        else None,
        "Verified": getattr(user, "verified", None)
        if getattr(user, "verified", None)
        else None,
    }
    if extra_fields:
        fields.update(extra_fields)
    evidence = await _profile_evidence(client, user, extra_evidence)
    return _child(
        _display_name(user),
        entity_type,
        **fields,
        evidence=evidence,
    )


def _profile_identifier(value: Any) -> str:
    text = _value_text(value)
    if not text:
        return ""
    field = _first_field(
        text,
        ("username", "channel", "login", "user", "id", "user_id"),
    )
    if field:
        text = field
    text = text.strip()
    if text.startswith("@"):
        return text[1:]
    link = _TG_LINK_RE.search(text)
    if link:
        name = link.group(1)
        if name.lower() == "c":
            return _normalize_target(text)
        return normalize_identifier(text)
    if text.lstrip("-").isdigit():
        return text
    return normalize_identifier(text)


def _profile_target(value: Any) -> int | str:
    ident = _profile_identifier(value)
    if not ident:
        raise ValueError("Enter a Telegram username or ID")
    if ident.lstrip("-").isdigit():
        return int(ident)
    return ident


# ---------------------------------------------------------------------------
# Bot referral links parsing and transforms
# ---------------------------------------------------------------------------


@dataclass
class ReferralMatch:
    url: str
    original_url: str
    bot_username: str
    referral_param: str
    referral_code: str


@dataclass
class ExtractedReferral:
    match: ReferralMatch
    button_text: str | None = None
    link_text: str | None = None


@dataclass
class ReferralLinkItem:
    url: str
    bot_username: str
    referral_param: str
    referral_code: str
    first_post_id: int
    last_post_id: int
    mention_count: int = 1
    post_urls: list[str] = field(default_factory=list)
    button_texts: list[str] = field(default_factory=list)
    link_texts: list[str] = field(default_factory=list)
    is_forwarded: bool = False


def parse_bot_referral(raw_url: str | None) -> ReferralMatch | None:
    """Parse a Telegram bot referral/deep link."""
    if not raw_url:
        return None
    clean_url = str(raw_url).strip().rstrip(".,;:!?'\")>")
    if not clean_url:
        return None
    if clean_url.startswith("tg://"):
        try:
            parsed = urllib.parse.urlparse(clean_url)
            query = urllib.parse.parse_qs(parsed.query)
            domain_list = query.get("domain", [])
            bot_username = (
                domain_list[0].strip().lstrip("@") if domain_list else None
            )
            if not bot_username or bot_username.lower() in _RESERVED_PATHS:
                return None
            for param in _CHANNEL_REFERRAL_PARAMS:
                values = query.get(param)
                if values and values[0].strip():
                    code = values[0].strip()
                    canonical = (
                        f"https://t.me/{bot_username}?{param}={code}"
                    )
                    return ReferralMatch(
                        url=canonical,
                        original_url=clean_url,
                        bot_username=bot_username,
                        referral_param=param,
                        referral_code=code,
                    )
        except Exception:  # noqa: BLE001 - malformed URL
            return None
        return None
    has_scheme = clean_url.startswith(("http://", "https://"))
    url_to_parse = clean_url if has_scheme else f"https://{clean_url}"
    try:
        parsed = urllib.parse.urlparse(url_to_parse)
    except Exception:  # noqa: BLE001 - malformed URL
        return None
    netloc = parsed.netloc.lower().split(":")[0]
    if netloc.startswith("www."):
        netloc = netloc[4:]
    if netloc not in ("t.me", "telegram.me", "telegram.dog"):
        return None
    path = parsed.path.strip("/")
    if not path:
        return None
    segments = path.split("/")
    raw_username = segments[0]
    if raw_username.startswith("+") or raw_username.lower() in _RESERVED_PATHS:
        return None
    if not re.match(r"^[A-Za-z0-9_]{3,32}$", raw_username):
        return None
    query = urllib.parse.parse_qs(parsed.query)
    ref_param = ref_code = None
    for param in _CHANNEL_REFERRAL_PARAMS:
        values = query.get(param)
        if values and values[0].strip():
            ref_param = param
            ref_code = values[0].strip()
            break
    if not ref_param or not ref_code:
        return None
    if len(segments) > 1 and ref_param in ("startapp", "startattach"):
        canonical = (
            f"https://t.me/{raw_username}/{segments[1]}"
            f"?{ref_param}={ref_code}"
        )
    else:
        canonical = f"https://t.me/{raw_username}?{ref_param}={ref_code}"
    return ReferralMatch(
        url=canonical,
        original_url=clean_url if has_scheme else f"https://{clean_url}",
        bot_username=raw_username,
        referral_param=ref_param,
        referral_code=ref_code,
    )


def extract_referrals_from_message(
    message: Any, clean_channel_id: str
) -> list[ExtractedReferral]:
    """Extract bot referral links and their button/anchor labels."""
    del clean_channel_id
    found: list[ExtractedReferral] = []
    seen_urls: set[str] = set()

    def consider(
        candidate_url: str | None,
        button_text: str | None = None,
        link_text: str | None = None,
    ) -> None:
        if not candidate_url:
            return
        match = parse_bot_referral(candidate_url)
        if not match:
            return
        if match.url in seen_urls:
            for item in found:
                if item.match.url == match.url:
                    if button_text and not item.button_text:
                        item.button_text = button_text
                    if link_text and not item.link_text:
                        item.link_text = link_text
            return
        seen_urls.add(match.url)
        found.append(
            ExtractedReferral(
                match=match,
                button_text=button_text,
                link_text=link_text,
            )
        )

    markup = getattr(message, "reply_markup", None)
    rows = getattr(markup, "rows", None)
    if rows is None:
        rows = getattr(markup, "inline_keyboard", None)
    for row in rows or []:
        buttons = getattr(row, "buttons", None)
        if buttons is None:
            buttons = row if isinstance(row, (list, tuple)) else []
        for button in buttons or []:
            btn_url = getattr(button, "url", None)
            btn_text = getattr(button, "text", None)
            consider(btn_url, button_text=btn_text)
            web_app = getattr(button, "web_app", None)
            web_url = getattr(web_app, "url", None) or getattr(
                button, "web_app_url", None
            )
            if web_url:
                consider(web_url, button_text=btn_text)

    raw_text = (
        getattr(message, "raw_text", None)
        or getattr(message, "message", None)
        or getattr(message, "caption", None)
        or getattr(message, "text", None)
        or ""
    )
    if not isinstance(raw_text, str):
        raw_text = str(raw_text)
    entity_sources = (
        (getattr(message, "entities", None) or [], raw_text),
        (
            getattr(message, "caption_entities", None) or [],
            str(getattr(message, "caption", None) or ""),
        ),
    )
    for entities, source_text in entity_sources:
        for entity in entities:
            if isinstance(entity, MessageEntityTextUrl) and entity.url:
                anchor = extract_text_slice(
                    source_text, entity.offset, entity.length
                )
                consider(entity.url, link_text=anchor)
            elif isinstance(entity, MessageEntityUrl):
                url_value = getattr(entity, "url", None)
                if url_value:
                    consider(url_value, link_text=None)
    for candidate in _TME_URL_RE.finditer(raw_text):
        consider(candidate.group(0))
    caption_text = getattr(message, "caption", None)
    if isinstance(caption_text, str) and caption_text != raw_text:
        for candidate in _TME_URL_RE.finditer(caption_text):
            consider(candidate.group(0))

    web_page = getattr(message, "web_preview", None) or getattr(
        message, "web_page", None
    )
    if web_page is not None:
        webpage_inner = getattr(web_page, "webpage", None)
        if webpage_inner is not None:
            web_page = webpage_inner
        page_url = getattr(web_page, "url", None)
        page_title = getattr(web_page, "title", None)
        if page_url:
            consider(page_url, link_text=page_title)
    return found


async def collect_bot_referrals(
    client: Any, identifier: str, limit: int = MESSAGE_LIMIT
) -> list[ReferralLinkItem]:
    clean_id = normalize_identifier(identifier)
    target_entity = await _resolve_entity(client, identifier)
    referrals: dict[str, ReferralLinkItem] = {}
    async for message in client.iter_messages(target_entity, limit=limit):
        extracted = extract_referrals_from_message(message, clean_id)
        if not extracted:
            continue
        is_forwarded = _has_forward_identity(message)
        post_url = _message_url(target_entity, message)
        for item in extracted:
            key = item.match.url
            if key not in referrals:
                referrals[key] = ReferralLinkItem(
                    url=item.match.url,
                    bot_username=item.match.bot_username,
                    referral_param=item.match.referral_param,
                    referral_code=item.match.referral_code,
                    first_post_id=message.id,
                    last_post_id=message.id,
                    mention_count=1,
                    post_urls=[post_url],
                    button_texts=(
                        [item.button_text] if item.button_text else []
                    ),
                    link_texts=([item.link_text] if item.link_text else []),
                    is_forwarded=is_forwarded,
                )
            else:
                ref_item = referrals[key]
                ref_item.mention_count += 1
                ref_item.first_post_id = min(
                    ref_item.first_post_id, message.id
                )
                ref_item.last_post_id = max(
                    ref_item.last_post_id, message.id
                )
                if post_url not in ref_item.post_urls:
                    ref_item.post_urls.append(post_url)
                if (
                    item.button_text
                    and item.button_text not in ref_item.button_texts
                ):
                    ref_item.button_texts.append(item.button_text)
                if (
                    item.link_text
                    and item.link_text not in ref_item.link_texts
                ):
                    ref_item.link_texts.append(item.link_text)
    return list(referrals.values())


def data_uri_from_b64(value: str) -> str:
    """Return a data URI for a base64-encoded image."""
    return _data_uri_from_b64(value)


def data_uri_from_bytes(data: bytes) -> str:
    """Return a data URI for raw image bytes."""
    return _data_uri_from_bytes(data)


def extract_profile_id_from_referral(url_or_code: str | None) -> int | None:
    """Extract a 5-12 digit Telegram profile ID from a referral URL or code."""
    if not url_or_code:
        return None
    text = str(url_or_code).strip()
    target = text
    if "\n" in text:
        field = _first_field(
            text,
            ("source_referral", "url", "link", "code", "start", "referral"),
        )
        if field:
            target = field
    if "?" in target:
        try:
            parsed = urllib.parse.urlparse(target)
            query = urllib.parse.parse_qs(parsed.query)
            for param in _REFERRAL_PARAMS:
                values = query.get(param)
                if values and values[0].strip():
                    target = values[0].strip()
                    break
        except Exception:  # noqa: BLE001 - raw code fallback
            target = target
    prefix_match = re.search(
        r"(?:invite|ref|user|id|u|r|c)[_\-:]?(\d{5,12})\b",
        target,
        re.IGNORECASE,
    )
    if prefix_match:
        value = int(prefix_match.group(1))
        if value > 0:
            return value
    digits_match = re.search(r"\b(\d{5,12})\b", target)
    if digits_match:
        value = int(digits_match.group(1))
        if value > 0:
            return value
    any_digits = re.findall(r"\d{5,12}", target)
    if any_digits:
        value = int(any_digits[0])
        if value > 0:
            return value
    return None


async def transform_bot_referral_profile(
    value: Any, modules: dict[str, Any]
) -> TransformResult:
    try:
        raw_value = _value_text(value)
        if not raw_value:
            return TransformResult(content="No URL or referral code specified")
        profile_id = extract_profile_id_from_referral(raw_value)
        if not profile_id:
            return TransformResult(
                content=f"No profile ID could be extracted from: {value}"
            )
        client = await _connect(modules)
        user = None
        try:
            user = await _get_user(client, profile_id)
        except Exception:  # noqa: BLE001 - bot fallback below
            user = None
        if user is None or _user_deleted(user):
            lookup_bot = _setting_value(
                modules,
                ("user_lookup_bot", "USER_LOOKUP_BOT", "tgdb_bot"),
                _USER_LOOKUP_BOT,
            )
            if lookup_bot:
                inline_results = await _query_inline_bot(
                    client, lookup_bot, str(profile_id)
                )
                for result in inline_results:
                    for text in _inline_result_texts(result):
                        username = extract_username_from_text(text)
                        if not username:
                            continue
                        try:
                            user = await _get_user(client, username)
                        except Exception:  # noqa: BLE001 - synthesize below
                            user = SimpleNamespace(
                                id=profile_id,
                                username=username,
                                first_name=username,
                                last_name=None,
                                bot=False,
                            )
                        if user is not None:
                            break
                    if user is not None:
                        break
                if user is None:
                    reply = await _query_bot_dialog(
                        client, str(lookup_bot), str(profile_id), timeout=8.0
                    )
                    reply_text = (
                        getattr(reply, "message", None)
                        or getattr(reply, "text", None)
                        if reply is not None
                        else None
                    )
                    username = extract_username_from_text(reply_text)
                    if username:
                        try:
                            user = await _get_user(client, username)
                        except Exception:  # noqa: BLE001 - synthesize below
                            user = SimpleNamespace(
                                id=profile_id,
                                username=username,
                                first_name=username,
                                last_name=None,
                                bot=False,
                            )
        if user is None or _user_deleted(user):
            user = SimpleNamespace(
                id=profile_id,
                username=None,
                first_name=f"User #{profile_id}",
                last_name=None,
                bot=False,
            )
        child = await _profile_child(
            client,
            user,
            extra_fields={
                "Extracted ID": profile_id,
                "Source Referral": _value_text(value),
            },
        )
        return TransformResult(children=[child])
    except Exception as exc:  # noqa: BLE001 - surface failures in graph
        return _error("Bot referral profile lookup", exc)


transform_bot_referral_to_profile = transform_bot_referral_profile


# ---------------------------------------------------------------------------
# Channel gap and forwarded-user transforms
# ---------------------------------------------------------------------------


def find_missing_ids(ids: list[int]) -> list[int]:
    """Return IDs missing between the smallest and largest observed IDs."""
    if len(ids) < 2:
        return []
    full_range = set(range(min(ids), max(ids) + 1))
    return sorted(full_range.difference(ids))


async def transform_deleted_posts(
    value: Any, modules: dict[str, Any]
) -> TransformResult:
    try:
        client = await _connect(modules)
        channel = await _resolve_channel(client, value)
        clean_id = _channel_target(value)
        ids: list[int] = []
        async for message in client.iter_messages(
            channel, limit=_scan_limit(modules)
        ):
            ids.append(int(message.id))
        missing = find_missing_ids(ids)
        children = []
        for post_id in missing:
            link = f"https://tgstat.ru/channel/{clean_id}/{post_id}"
            children.append(
                _child(
                    f"Deleted Post #{post_id}",
                    "URL",
                    url=link,
                    title=f"Deleted Post #{post_id}",
                    note="ID gap observation; a gap does not prove a post was deleted",
                    evidence=[link],
                )
            )
        return TransformResult(
            children=children,
            content=(
                "No message ID gaps in the scanned range"
                if not children
                else (
                    "Archive links for missing post IDs; an ID gap is an "
                    "observation and does not prove a post was deleted."
                )
            ),
        )
    except Exception as exc:  # noqa: BLE001 - surface failures in graph
        return _error("Deleted post lookup", exc)


async def _forwarded_user_entries(
    client: Any,
    channel: Any,
    limit: int = MESSAGE_LIMIT,
) -> list[ChildNodeDef]:
    users: dict[int, Any] = {}
    authors: dict[str, int] = {}
    async for message in client.iter_messages(channel, limit=limit):
        forwarded = _forward_header(message)
        if forwarded is None:
            continue
        uid, hinted_user, _ = _forwarded_user_source(message)
        if uid is not None:
            if uid not in users:
                if hinted_user is not None:
                    users[uid] = hinted_user
                else:
                    try:
                        user = await _get_user(client, uid)
                    except Exception:  # noqa: BLE001 - minimal fallback
                        user = None
                    if user is None or _user_deleted(user):
                        user = SimpleNamespace(
                            id=uid,
                            username=None,
                            first_name=f"User #{uid}",
                            last_name=None,
                            bot=False,
                        )
                    users[uid] = user
            continue
        original = _forward_original(forwarded)
        sender_name = getattr(forwarded, "from_name", None) or getattr(
            original, "from_name", None
        )
        if sender_name and str(sender_name).strip():
            name = str(sender_name).strip()
            authors.setdefault(name, int(getattr(message, "id", 0) or 0))
    children: list[ChildNodeDef] = []
    for name in sorted(authors):
        children.append(
            _child(
                name,
                "Telegram Author",
                source_post_id=authors[name],
                kind="forwarded sender name",
            )
        )
    for user in users.values():
        children.append(
            await _profile_child(
                client,
                user,
                extra_fields={"Source": "forwarded message"},
            )
        )
    return children


async def transform_forwarded_users(
    value: Any, modules: dict[str, Any]
) -> TransformResult:
    try:
        client = await _connect(modules)
        channel = await _resolve_channel(client, value)
        children = await _forwarded_user_entries(
            client, channel, limit=_scan_limit(modules)
        )
        return TransformResult(
            children=children,
            content=(
                "No forwarded users or sender names found"
                if not children
                else ""
            ),
        )
    except Exception as exc:  # noqa: BLE001 - surface failures in graph
        return _error("Forwarded user lookup", exc)


# ---------------------------------------------------------------------------
# Compressed image OS fingerprinting
# ---------------------------------------------------------------------------

SMARTPHONE = "maltego.Smartphone"
DESKTOP = "maltego.DesktopComputer"


@dataclass(frozen=True)
class DeviceSignature:
    prefix_bytes: bytes
    os_name: str
    device_type: str


SIGNATURES: tuple[DeviceSignature, ...] = (
    DeviceSignature(
        bytes.fromhex(
            "FFD8FFE000104A46494600010100000100010000FFDB004300090607"
        ),
        "iOS",
        SMARTPHONE,
    ),
    DeviceSignature(
        bytes.fromhex(
            "FFD8FFE000104A46494600010101004800480000FFE201D84943435F50524F46494C45"
        ),
        "Android",
        SMARTPHONE,
    ),
    DeviceSignature(
        bytes.fromhex("FFD8FFE000104A464946000101010078"),
        "Desktop Windows/Linux",
        DESKTOP,
    ),
    DeviceSignature(
        bytes.fromhex("FFD8FFE000104A464946000101010060"),
        "Desktop (Alternative)",
        DESKTOP,
    ),
    DeviceSignature(
        bytes.fromhex("FFD8FFE000104A46494600010101004800480000FFE201DB"),
        "Desktop (ICC Profile)",
        DESKTOP,
    ),
    DeviceSignature(
        bytes.fromhex("FFD8FFE000104A46494600010101004800480000FFDB00"),
        "iOS, Desktop",
        DESKTOP,
    ),
    DeviceSignature(
        bytes.fromhex("FFD8FFE000104A46494600010101004800480000FFE202"),
        "Android (Legacy)",
        SMARTPHONE,
    ),
    DeviceSignature(
        bytes.fromhex("FFD8FFE000104A4649460001010101"),
        "Desktop macOS",
        DESKTOP,
    ),
    DeviceSignature(
        bytes.fromhex(
            "FFD8FFE000104A46494600010101009000900000FFE201DB"
        ),
        "Desktop macOS (High-DPI)",
        DESKTOP,
    ),
    DeviceSignature(
        bytes.fromhex(
            "FFD8FFE000104A46494600010100000100010000FFDB004300090606"
        ),
        "macOS (Preview)",
        DESKTOP,
    ),
    DeviceSignature(
        bytes.fromhex(
            "FFD8FFE000104A46494600010100000100010000FFDB004300080606"
        ),
        "macOS (Export)",
        DESKTOP,
    ),
    DeviceSignature(
        bytes.fromhex(
            "FFD8FFE000104A46494600010101009000900000FFDB004300"
        ),
        "macOS (Retina)",
        DESKTOP,
    ),
)


def identify_device(image_bytes: bytes) -> DeviceSignature | None:
    """Match JPEG header bytes against Telegram compression signatures."""
    for signature in SIGNATURES:
        if image_bytes.startswith(signature.prefix_bytes):
            return signature
    return None


def _extract_image_bytes(value: Any) -> bytes | None:
    text = _value_text(value)
    if not text:
        return None
    data_uri = re.search(
        r"data:image/[A-Za-z0-9.+-]+;base64,([A-Za-z0-9+/=\s]+)", text
    )
    if data_uri:
        try:
            return base64.b64decode(data_uri.group(1))
        except Exception:  # noqa: BLE001 - try other forms
            pass
    field = _first_field(
        text, ("base64", "image_base64", "preview", "data", "image")
    )
    candidates = [(field, True)] if field else [(text, False)]
    for candidate, is_field in candidates:
        candidate = candidate.strip()
        if not candidate:
            continue
        if candidate.startswith("data:image/") and "," in candidate:
            candidate = candidate.split(",", 1)[1]
        if candidate.startswith("file://"):
            candidate = candidate[7:]
        try:
            path = Path(candidate)
            if len(candidate) < 260 and path.is_file():
                return path.read_bytes()
        except (OSError, ValueError):
            pass
        if not is_field and re.search(r"\s", candidate):
            continue
        if _BASE64_RE.fullmatch(candidate):
            cleaned = re.sub(r"\s+", "", candidate)
            try:
                return base64.b64decode(cleaned, validate=True)
            except Exception:  # noqa: BLE001 - invalid base64
                continue
    return None


async def transform_compressed_image_os(
    value: Any, modules: dict[str, Any]
) -> TransformResult:
    del modules
    text = _value_text(value)
    labeled = _first_field(
        text, ("base64", "image_base64", "preview", "data", "image")
    )
    image_bytes: bytes | None
    if labeled:
        candidate = labeled.strip()
        if candidate.startswith("data:image/") and "," in candidate:
            candidate = candidate.split(",", 1)[1]
        if candidate.startswith("file://"):
            candidate = candidate[7:]
        try:
            path = Path(candidate)
            if len(candidate) < 260 and path.is_file():
                image_bytes = path.read_bytes()
            else:
                image_bytes = base64.b64decode(
                    re.sub(r"\s+", "", candidate), validate=True
                )
        except Exception as exc:  # noqa: BLE001 - reference surfaces decode errors
            return TransformResult(
                content=f"Error analyzing image compression: {exc}"
            )
    else:
        image_bytes = _extract_image_bytes(value)
    if not image_bytes:
        return TransformResult(content="No base64 image data found")
    try:
        match = identify_device(image_bytes)
    except Exception as exc:  # noqa: BLE001 - surface failures in graph
        return _error("Compressed image analysis", exc)
    if not match:
        return TransformResult(content="Unknown compression signature")
    kind = (
        "smartphone"
        if match.device_type == SMARTPHONE
        else "desktop"
        if match.device_type == DESKTOP
        else "device"
    )
    return TransformResult(
        children=[
            _child(
                match.os_name,
                "Device",
                os=match.os_name,
                device=match.device_type,
                device_kind=kind,
            )
        ],
        content=f"Compression signature matched {match.os_name}",
    )


# ---------------------------------------------------------------------------
# Phone to profile
# ---------------------------------------------------------------------------


async def _delete_imported_contact(client: Any, user: Any) -> None:
    user_id = getattr(user, "id", None)
    if user_id is None:
        return
    access_hash = getattr(user, "access_hash", None)
    if access_hash is None:
        try:
            input_user = await _call_maybe_async(
                client.get_input_entity, user_id
            )
            access_hash = getattr(input_user, "access_hash", 0) or 0
        except Exception:  # noqa: BLE001 - best-effort cleanup
            access_hash = 0
    try:
        await _invoke_request(
            client,
            functions.contacts.DeleteContactsRequest(
                id=[InputUser(user_id=int(user_id), access_hash=int(access_hash))]
            ),
            fallback_name="delete_contacts",
            fallback_args=([user_id],),
        )
    except Exception:  # noqa: BLE001 - cleanup must not fail lookup
        pass


async def transform_phone_to_profile(
    value: Any, modules: dict[str, Any]
) -> TransformResult:
    try:
        text = _value_text(value)
        phone = _first_field(text, ("phone", "phonenumber", "phone_number")) or text
        clean_phone = normalize_phone(phone)
        if not clean_phone:
            return TransformResult(content="No phone number specified")
        client = await _connect(modules)
        contact = InputPhoneContact(
            client_id=0,
            phone=clean_phone,
            first_name="TargetProfile",
            last_name="",
        )
        try:
            response = await _invoke_request(
                client,
                functions.contacts.ImportContactsRequest([contact]),
                fallback_name="import_contacts",
                fallback_args=([contact],),
            )
        except Exception:  # noqa: BLE001 - reference treats lookup failures as no match
            return TransformResult(
                content="No Telegram account found for this phone number"
            )
        users = getattr(response, "users", None)
        if users is None and isinstance(response, (list, tuple)):
            users = response
        if not users:
            return TransformResult(
                content="No Telegram account found for this phone number"
            )
        user = users[0]
        await _delete_imported_contact(client, user)
        child = await _profile_child(
            client,
            user,
            extra_fields={"Phone": clean_phone},
        )
        return TransformResult(children=[child])
    except Exception as exc:  # noqa: BLE001 - surface failures in graph
        return _error("Phone profile lookup", exc)


# ---------------------------------------------------------------------------
# TgScan and profile-to-group
# ---------------------------------------------------------------------------


@dataclass
class TgScanGroup:
    id: int
    title: str
    username: str | None = None
    date_updated: str | None = None

    @property
    def identifier(self) -> str:
        if self.username:
            return self.username.lstrip("@")
        return str(self.id)


@dataclass
class TgScanResult:
    user: dict[str, Any] | None
    groups: list[TgScanGroup]
    meta: dict[str, Any]
    is_test: bool = False
    raw: dict[str, Any] | None = None


def _tgscan_credentials(
    settings: Any = None,
    modules: dict[str, Any] | None = None,
    test_mode: bool | None = None,
) -> tuple[str, str, bool]:
    config = _module_config(modules or {})
    if settings is not None and settings is not modules:
        if isinstance(settings, dict):
            for key, value in settings.items():
                config.setdefault(key, value)
        else:
            for key in (
                "tgscan_api_key",
                "tgscan_api_key_prod",
                "tgscan_api_key_test",
                "tgscan_url_prod",
                "tgscan_url_test",
                "tgscan_test_mode",
            ):
                value = getattr(settings, key, None)
                if value not in (None, ""):
                    config.setdefault(key, value)
    def lookup(key: str) -> Any:
        value = config.get(key)
        if value in (None, ""):
            value = config.get(key.upper())
        if value in (None, ""):
            for config_key, candidate in config.items():
                if config_key.lower() == key.lower() and candidate not in (
                    None,
                    "",
                ):
                    return candidate
        return value

    prod_url = str(lookup("tgscan_url_prod") or _TGSCAN_PROD_URL)
    test_url = str(lookup("tgscan_url_test") or _TGSCAN_TEST_URL)
    prod_key = str(
        lookup("tgscan_api_key_prod") or lookup("tgscan_api_key") or ""
    )
    test_key = str(lookup("tgscan_api_key_test") or "")
    if test_mode is None:
        configured_mode = lookup("tgscan_test_mode")
        if configured_mode is not None:
            test_mode = _truthy(configured_mode)
    if test_mode is True:
        return test_url, test_key, True
    if test_mode is False:
        return prod_url, prod_key, False
    if prod_key or not test_key:
        return prod_url, prod_key, False
    return test_url, test_key, True


def _tgscan_proxy_url(settings: Any, modules: dict[str, Any] | None) -> str | None:
    proxy = (modules or {}).get("proxy")
    if proxy is not None:
        return proxy_url_for(proxy)
    settings_source = settings
    if settings_source is None:
        settings_source = (modules or {}).get("settings")
    return proxy_url_from_settings(settings_source)


def _tgscan_post_with_proxy(
    url: str,
    data: bytes,
    headers: dict[str, str],
    timeout: float | None,
    proxy_url: str,
) -> dict[str, Any]:
    scheme = urllib.parse.urlsplit(proxy_url).scheme.lower()
    if scheme in {"socks4", "socks4a", "socks5", "socks5h"}:
        import requests

        response = requests.post(
            url,
            data=data,
            headers=headers,
            proxies={"http": proxy_url, "https": proxy_url},
            timeout=timeout,
        )
        response.raise_for_status()
        return json.loads(response.content.decode("utf-8"))

    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({"http": proxy_url, "https": proxy_url})
    )
    request = urllib.request.Request(url, data=data, headers=headers, method="POST")
    with opener.open(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def query_tgscan(
    query: str,
    api_key: str | None = None,
    test_mode: bool | None = None,
    timeout: float | None = None,
    settings: Any = None,
    modules: dict[str, Any] | None = None,
) -> TgScanResult | None:
    """Query the TgScan API for a user's associated groups."""
    clean_query = str(query or "").strip().lstrip("@")
    if not clean_query:
        return None
    url, resolved_key, is_test = _tgscan_credentials(
        settings=settings, modules=modules, test_mode=test_mode
    )
    final_key = api_key or resolved_key
    if not final_key:
        logger.debug("No TgScan API key configured.")
        return None
    try:
        req_timeout = float(timeout) if timeout and float(timeout) > 0 else None
    except (TypeError, ValueError):
        req_timeout = None
    if req_timeout is None:
        req_timeout = _configured_timeout(modules, settings=settings, default=15.0)
    headers = {
        "Api-Key": final_key,
        "User-Agent": "SkyFall-Telegram-TgScan/1.0",
        "Content-Type": "application/x-www-form-urlencoded",
    }
    data = urllib.parse.urlencode({"query": clean_query}).encode("utf-8")
    request = urllib.request.Request(
        url, data=data, headers=headers, method="POST"
    )
    proxy_url = _tgscan_proxy_url(settings, modules)
    try:
        if proxy_url:
            payload = _tgscan_post_with_proxy(
                url, data, headers, req_timeout, proxy_url
            )
        else:
            with urllib.request.urlopen(request, timeout=req_timeout) as response:
                payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        try:
            body = exc.read().decode("utf-8", errors="replace")
        except Exception:  # noqa: BLE001 - keep original error log
            body = ""
        logger.warning("TgScan HTTP %s error: %s", exc.code, body)
        return None
    except Exception as exc:  # noqa: BLE001 - optional external API
        logger.warning("TgScan connection error (%s): %s", url, exc)
        return None
    if not isinstance(payload, dict) or payload.get("status") != "ok":
        result_payload = payload.get("result", {}) if isinstance(payload, dict) else {}
        err_msg = (
            result_payload.get("message", "Unknown error")
            if isinstance(result_payload, dict)
            else "Unknown error"
        )
        logger.warning("TgScan API error response: %s", err_msg)
        return None
    result = payload.get("result", {}) or {}
    parsed_groups: list[TgScanGroup] = []
    for raw_group in result.get("groups", []) or []:
        try:
            gid = int(raw_group.get("id"))
            title = raw_group.get("title") or str(gid)
            username = raw_group.get("username")
            if username:
                username = str(username).lstrip("@")
            parsed_groups.append(
                TgScanGroup(
                    id=gid,
                    title=title,
                    username=username,
                    date_updated=raw_group.get("date_updated"),
                )
            )
        except (TypeError, ValueError):
            continue
    return TgScanResult(
        user=result.get("user"),
        groups=parsed_groups,
        meta=result.get("meta", {}) or {},
        is_test=is_test,
        raw=payload,
    )


async def async_query_tgscan(
    query: str,
    api_key: str | None = None,
    test_mode: bool | None = None,
    timeout: float | None = None,
    settings: Any = None,
    modules: dict[str, Any] | None = None,
) -> TgScanResult | None:
    return await asyncio.to_thread(
        query_tgscan,
        query,
        api_key,
        test_mode,
        timeout,
        settings,
        modules,
    )


@dataclass
class ResolvedGroup:
    chat: Any
    identifier: str
    title: str
    avatar_b64: str | None = None
    group_id: int | None = None
    source: str = "mtproto"
    date_updated: str | None = None
    username: str | None = None
    members: int | None = None
    description: str | None = None


async def _resolve_group_chat(client: Any, identifier: str) -> Any:
    target: int | str = (
        int(identifier) if identifier.lstrip("-").isdigit() else identifier
    )
    arguments = (target,) if target == identifier else (target, identifier)
    for method_name in ("get_entity", "get_chat"):
        method = getattr(client, method_name, None)
        if not callable(method):
            continue
        for argument in arguments:
            try:
                chat = await _call_maybe_async(method, argument)
            except Exception:  # noqa: BLE001 - try next client lookup shape
                continue
            if chat is not None:
                return chat
    return None


async def search_user_groups(
    client: Any = None,
    query: str | None = None,
    *,
    api_key: str | None = None,
    test_mode: bool | None = None,
    settings: Any = None,
    modules: dict[str, Any] | None = None,
) -> list[ResolvedGroup]:
    """Find groups associated with a profile via TgScan and bot fallback."""
    if query is None and isinstance(client, str):
        query = client
        client = None
    if query is None:
        query = ""
    if client is None:
        client = await _connect(modules or {})
    search_modules = dict(modules or {})
    if settings is not None:
        search_modules["settings"] = settings
    return await _search_user_groups(
        client,
        query,
        search_modules,
        api_key=api_key,
        test_mode=test_mode,
    )


search_user_groups_mtproto = search_user_groups


async def _search_user_groups(
    client: Any,
    query: str,
    modules: dict[str, Any],
    api_key: str | None = None,
    test_mode: bool | None = None,
) -> list[ResolvedGroup]:
    clean_query = normalize_identifier(query)
    if not clean_query:
        return []
    discovered: list[tuple[str, str, int | None, str | None, str]] = []
    settings = modules.get("settings")
    try:
        tgscan_res = await async_query_tgscan(
            clean_query,
            api_key=api_key,
            test_mode=test_mode,
            settings=settings,
            modules=modules,
        )
        if tgscan_res and tgscan_res.groups:
            source_label = "tgscan_test" if tgscan_res.is_test else "tgscan_prod"
            for group in tgscan_res.groups:
                discovered.append(
                    (
                        group.identifier,
                        group.title,
                        group.id,
                        group.date_updated,
                        source_label,
                    )
                )
    except Exception:  # noqa: BLE001 - bot fallback below
        pass
    if not discovered:
        group_bot = _setting_value(
            modules,
            ("group_search_bot", "GROUP_SEARCH_BOT", "tgscan_bot"),
            _GROUP_SEARCH_BOT,
        )
        if group_bot:
            mtproto_groups: list[str] = []
            try:
                inline_results = await _query_inline_bot(
                    client, group_bot, clean_query
                )
                for result in inline_results:
                    send_message = getattr(result, "send_message", None)
                    text = getattr(send_message, "message", None)
                    if not text:
                        text = getattr(result, "description", None)
                    if text:
                        mtproto_groups.extend(
                            extract_group_links_from_text(str(text))
                        )
            except Exception:  # noqa: BLE001 - dialog fallback below
                pass
            if not mtproto_groups:
                reply = await _query_bot_dialog(
                    client,
                    str(group_bot),
                    f"@{clean_query}",
                    timeout=_configured_timeout(
                        modules, default=15.0
                    ),
                )
                if reply is not None:
                    reply_text = (
                        getattr(reply, "message", None)
                        or getattr(reply, "text", None)
                        or ""
                    )
                    mtproto_groups = extract_group_links_from_text(
                        str(reply_text), getattr(reply, "entities", None)
                    )
            for group_link in mtproto_groups:
                cleaned = normalize_identifier(group_link)
                if cleaned:
                    discovered.append(
                        (cleaned, cleaned, None, None, "mtproto_bot")
                    )
    seen: set[str] = set()
    unique: list[tuple[str, str, int | None, str | None, str]] = []
    for entry in discovered:
        key = entry[0].lower()
        if key in seen:
            continue
        seen.add(key)
        unique.append(entry)
    unique = unique[:MAX_REFERRAL_GROUPS]
    sem = asyncio.Semaphore(_concurrency(modules))

    async def _resolve_group_entry(
        entry: tuple[str, str, int | None, str | None, str],
    ) -> ResolvedGroup:
        ident, title, gid, date_updated, source = entry
        async with sem:
            chat = await _resolve_group_chat(client, ident)
            avatar_b64 = None
            if chat is not None:
                avatar_b64 = await download_avatar_b64(client, chat)
                username = getattr(chat, "username", None)
                identifier = username or str(getattr(chat, "id", ident))
                return ResolvedGroup(
                    chat=chat,
                    identifier=identifier,
                    title=getattr(chat, "title", None) or title,
                    avatar_b64=avatar_b64,
                    group_id=getattr(chat, "id", None) or gid,
                    source=source,
                    date_updated=date_updated,
                    username=username,
                    members=getattr(chat, "participants_count", None)
                    or getattr(chat, "members_count", None),
                    description=getattr(chat, "description", None),
                )
            return ResolvedGroup(
                chat=None,
                identifier=ident,
                title=title,
                avatar_b64=None,
                group_id=gid,
                source=source,
                date_updated=date_updated,
            )

    if not unique:
        return []
    return list(
        await asyncio.gather(*(_resolve_group_entry(entry) for entry in unique))
    )


async def transform_profile_to_group(
    value: Any, modules: dict[str, Any]
) -> TransformResult:
    try:
        query = _profile_identifier(value)
        if not query:
            return TransformResult(content="No username or ID specified")
        client = await _connect(modules)
        api_key = _setting_value(
            modules, ("tgscan_api_key", "TGSCAN_API_KEY"), None
        )
        test_mode_raw = _setting_value(
            modules, ("tgscan_test_mode", "TGSCAN_TEST_MODE"), None
        )
        test_mode = (
            _truthy(test_mode_raw) if test_mode_raw not in (None, "") else None
        )
        groups = await _search_user_groups(
            client,
            query,
            modules,
            api_key=str(api_key) if api_key else None,
            test_mode=test_mode,
        )
        if not groups:
            return TransformResult(content="No associated groups found")
        children = []
        for group in groups:
            evidence: list[str] = []
            if group.username:
                evidence.append(f"https://t.me/{group.username}")
            if group.avatar_b64:
                evidence.append(_data_uri_from_b64(group.avatar_b64))
            children.append(
                _child(
                    group.title or group.identifier,
                    "Telegram Group",
                    identifier=group.identifier,
                    title=group.title,
                    id=group.group_id,
                    username=group.username,
                    members_count=group.members,
                    description=(group.description or "")[:200] or None,
                    source=group.source,
                    date_updated=group.date_updated,
                    evidence=evidence,
                )
            )
        return TransformResult(children=children)
    except Exception as exc:  # noqa: BLE001 - surface failures in graph
        return _error("Profile group lookup", exc)


# ---------------------------------------------------------------------------
# Profile to IP (WebRTC ICE candidate capture)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Candidate:
    address: str
    port: int
    protocol: str
    kind: str

    @property
    def is_global(self) -> bool:
        return ipaddress.ip_address(self.address).is_global

    @property
    def is_ipv6(self) -> bool:
        return ":" in self.address


def parse_candidate(sdp_string: str) -> Candidate | None:
    """Parse an RFC 5245/8445 SDP candidate attribute string."""
    if not isinstance(sdp_string, str):
        return None
    parts = sdp_string.strip().removeprefix("a=").split()
    if (
        len(parts) < 8
        or not parts[0].startswith("candidate:")
        or parts[6].lower() != "typ"
    ):
        return None
    proto = parts[2].lower()
    kind = parts[7].lower()
    address = parts[4].strip("[]")
    port = parts[5]
    if kind not in {"host", "srflx", "prflx", "relay"} or proto not in {
        "udp",
        "tcp",
    }:
        return None
    try:
        ip = ipaddress.ip_address(address)
        port_num = int(port)
    except ValueError:
        return None
    if ip.is_unspecified or ip.is_multicast or not (0 < port_num <= 65535):
        return None
    return Candidate(str(ip), port_num, proto, kind)


class CandidateHandler(logging.Handler):
    """Logging/native-signaling handler for WebRTC ICE candidate payloads."""

    def __init__(self, callback):
        super().__init__(logging.DEBUG)
        self.callback = callback

    def _process_payload(self, payload: Any) -> None:
        if isinstance(payload, dict):
            if payload.get("@type") == "Candidates":
                for item in payload.get("candidates", []) or []:
                    if isinstance(item, dict):
                        self._process_payload(item.get("sdpString"))
            else:
                for value in payload.values():
                    self._process_payload(value)
        elif isinstance(payload, (list, tuple)):
            for value in payload:
                self._process_payload(value)
        elif isinstance(payload, str):
            candidate = parse_candidate(payload)
            if candidate:
                self.callback(candidate)
                return
            for line in payload.replace("\\r", "\r").splitlines():
                candidate = parse_candidate(line.strip())
                if candidate:
                    self.callback(candidate)

    def emit_bytes(self, data: bytes | bytearray | str) -> None:
        """Process bytes delivered by ntgcalls.on_signaling_data()."""
        try:
            if isinstance(data, (bytes, bytearray)):
                text = bytes(data).decode("utf-8", errors="ignore")
            else:
                text = str(data)
            stripped = text.strip("\x00 \t\r\n")
            if stripped:
                try:
                    self._process_payload(json.loads(stripped))
                except json.JSONDecodeError:
                    self._process_payload(stripped)
        except Exception:  # noqa: BLE001 - ignore malformed signaling data
            pass

    def emit(self, record):
        msg = record.getMessage()
        if "processSignalingData" not in msg:
            return
        try:
            separator = (
                "processSignalingData: "
                if "processSignalingData: " in msg
                else "processSignalingData:"
            )
            json_part = msg.split(separator, 1)[1]
            self._process_payload(json.loads(json_part))
        except Exception:  # noqa: BLE001 - ignore malformed log lines
            pass


class P2PUnavailableError(RuntimeError):
    """Raised when optional pytgcalls support is not installed."""


_webrtc_cleanup_registered = False


def _register_webrtc_teardown() -> None:
    """Register exit cleanup for WebRTC native threads on Windows.

    Bypasses the loader-lock deadlock in ntgcalls/libwebrtc during interpreter
    shutdown, matching the reference transform's behavior.
    """
    global _webrtc_cleanup_registered
    if _webrtc_cleanup_registered:
        return
    _webrtc_cleanup_registered = True

    def _on_exit() -> None:
        sys.stdout.flush()
        sys.stderr.flush()
        if sys.platform.startswith("win"):
            try:
                import ctypes

                kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
                kernel32.TerminateProcess.argtypes = [
                    ctypes.c_void_p,
                    ctypes.c_uint,
                ]
                kernel32.GetCurrentProcess.restype = ctypes.c_void_p
                kernel32.TerminateProcess(kernel32.GetCurrentProcess(), 0)
            except Exception:  # noqa: BLE001 - fall back to os._exit
                pass
        os._exit(0)

    atexit.register(_on_exit)


async def fetch_profile_ip(
    identifier: str,
    timeout: int | None = None,
    *,
    client: Any = None,
    modules: dict[str, Any] | None = None,
) -> list[Candidate]:
    """Capture ICE candidates for a peer-to-peer Telegram call."""
    _register_webrtc_teardown()
    if PyTgCalls is None:
        raise P2PUnavailableError(
            "P2P profile IP capture is unavailable: optional pytgcalls is "
            "not installed"
        )
    if client is None:
        client = await _connect(modules or {})
    clean_id = normalize_identifier(identifier)
    if not clean_id:
        return []
    target: int | str = (
        int(clean_id) if clean_id.lstrip("-").isdigit() else clean_id
    )
    peer = await _get_user(client, target)
    me = await _call_maybe_async(client.get_me)
    if (
        me is None
        or getattr(me, "bot", False)
        or getattr(peer, "bot", False)
        or getattr(peer, "id", None) == getattr(me, "id", None)
    ):
        return []
    conn_timeout: int = 15
    if timeout:
        try:
            if int(timeout) > 0:
                conn_timeout = int(timeout)
        except (TypeError, ValueError):
            pass
    else:
        configured = _setting_value(
            modules or {},
            ("connection_timeout", "CONNECTION_TIMEOUT", "call_timeout"),
            None,
        )
        try:
            value = int(configured)
            if value > 0:
                conn_timeout = value
        except (TypeError, ValueError):
            pass
    found_event = asyncio.Event()
    found: list[Candidate] = []

    def on_candidate(candidate: Candidate) -> None:
        if candidate not in found:
            found.append(candidate)
            if candidate.is_global and candidate.kind != "relay":
                found_event.set()

    handler = CandidateHandler(on_candidate)
    logs: list[logging.Logger] = []
    for name in ("ntgcalls", "webrtc"):
        log = logging.getLogger(name)
        log.addHandler(handler)
        log.setLevel(logging.DEBUG)
        log.propagate = False
        logs.append(log)
    calls = None
    in_call = False
    try:  # pragma: no cover - requires native pytgcalls dependency
        calls = PyTgCalls(client)
        await calls.start()

        binding = getattr(calls, "_binding", None)
        signaling_callback = getattr(binding, "on_signaling_data", None)
        if callable(signaling_callback):
            try:
                signaling_callback(
                    lambda _chat_id, data: handler.emit_bytes(data)
                )
            except Exception:  # noqa: BLE001 - native callback is optional
                pass

        p2p_allowed: bool | None = None
        app = getattr(calls, "_app", None)
        original_confirm = (
            getattr(app, "confirm_call", None) if app is not None else None
        )
        if app is not None and callable(original_confirm):
            async def hooked_confirm_call(*args: Any, **kwargs: Any) -> Any:
                nonlocal p2p_allowed
                result = await _call_maybe_async(
                    original_confirm, *args, **kwargs
                )
                p2p_allowed = getattr(result, "p2p_allowed", None)
                return result

            try:
                app.confirm_call = hooked_confirm_call
            except Exception:  # noqa: BLE001 - optional hook
                pass
        config = (
            CallConfig(timeout=conn_timeout) if CallConfig else None
        )
        in_call = True
        try:
            await calls.play(peer.id, config=config)
        except Exception as exc:
            error_name = type(exc).__name__
            if error_name not in {
                "TimedOutAnswer",
                "TimeoutError",
                "TimedOut",
            }:
                raise
        if p2p_allowed is False:
            return []
    finally:  # pragma: no cover - native calls cleanup
        if calls is not None:
            if in_call:
                try:
                    await calls.leave_call(peer.id)
                except Exception:
                    pass
            try:
                calls.executor.shutdown(wait=False, cancel_futures=True)
            except Exception:
                pass
        for log in logs:
            try:
                log.removeHandler(handler)
            except Exception:
                pass
    priority = {"srflx": 3, "prflx": 2, "host": 1}
    unique: dict[str, Candidate] = {}
    for candidate in found:
        if candidate.kind == "relay" or not candidate.is_global:
            continue
        existing = unique.get(candidate.address)
        if existing is None or priority.get(candidate.kind, 0) > priority.get(
            existing.kind, 0
        ):
            unique[candidate.address] = candidate
    return list(unique.values())


async def transform_profile_to_ip(
    value: Any, modules: dict[str, Any]
) -> TransformResult:
    try:
        identifier = _profile_identifier(value)
        if not identifier:
            return TransformResult(content="No user profile specified")
        if PyTgCalls is None:
            return TransformResult(
                content=(
                    "No public IP address discovered: P2P capture is "
                    "unavailable because optional pytgcalls is not installed"
                )
            )
        client = await _connect(modules)
        timeout_raw = _setting_value(
            modules, ("connection_timeout", "CONNECTION_TIMEOUT"), None
        )
        custom_timeout = (
            int(timeout_raw)
            if str(timeout_raw or "").strip().isdigit()
            else None
        )
        try:
            candidates = await fetch_profile_ip(
                identifier,
                timeout=custom_timeout,
                client=client,
                modules=modules,
            )
        except P2PUnavailableError as exc:
            return TransformResult(
                content=f"No public IP address discovered: {exc}"
            )
        except Exception as exc:  # noqa: BLE001 - surface failures in graph
            error_name = type(exc).__name__
            if error_name in {
                "UserPrivacyRestricted",
                "UserPrivacyRestrictedError",
                "ButtonUserPrivacyRestrictedError",
            }:
                message = (
                    "Target user's Telegram privacy settings restrict "
                    "incoming calls"
                )
            elif error_name in {
                "UserIsBot",
                "UserIsBotError",
                "UserDeactivated",
                "UserDeactivatedError",
                "UserDeactivatedBan",
                "UserDeactivatedBanError",
            }:
                message = (
                    "Target account is inactive or a bot; calls are not "
                    "supported"
                )
            elif error_name in {
                "UsernameNotOccupied",
                "UsernameNotOccupiedError",
                "PeerIdInvalid",
                "PeerIdInvalidError",
                "UsernameInvalid",
                "UsernameInvalidError",
            }:
                message = f"Telegram profile '{identifier}' not found"
            else:
                message = f"Error resolving profile IP: {exc}"
            return TransformResult(content=message)
        if not candidates:
            return TransformResult(
                content="No public IP address discovered for profile"
            )
        children = []
        for candidate in candidates:
            children.append(
                _child(
                    candidate.address,
                    "IP",
                    address=candidate.address,
                    port=candidate.port,
                    protocol=candidate.protocol.upper(),
                    type=candidate.kind,
                    version="IPv6" if candidate.is_ipv6 else "IPv4",
                )
            )
        return TransformResult(children=children)
    except Exception as exc:  # noqa: BLE001 - surface failures in graph
        return _error("Profile IP lookup", exc)


# ---------------------------------------------------------------------------
# Sticker/emoji set ownership and media helpers
# ---------------------------------------------------------------------------


async def _fetch_sticker_set(client: Any, short_name: str) -> Any:
    request = functions.messages.GetStickerSetRequest(
        stickerset=InputStickerSetShortName(short_name=short_name),
        hash=0,
    )
    return await _invoke_request(
        client,
        request,
        fallback_name="get_sticker_set",
        fallback_args=(short_name,),
    )


async def _fetch_custom_emoji_documents(
    client: Any, document_ids: list[int]
) -> list[Any]:
    if not document_ids:
        return []
    request = functions.messages.GetCustomEmojiDocumentsRequest(
        document_id=list(document_ids)
    )
    try:
        result = await _invoke_request(client, request)
    except Exception:
        getter = getattr(client, "get_custom_emoji_stickers", None)
        if not callable(getter):
            raise
        result = await _call_maybe_async(
            getter, custom_emoji_ids=list(document_ids)
        )
        if result is None:
            return []
        if isinstance(result, (list, tuple)):
            return list(result)
        return list(getattr(result, "stickers", None) or [])
    if isinstance(result, (list, tuple)):
        return list(result)
    return list(getattr(result, "documents", None) or [])


async def _sticker_set_thumbnail_b64(
    client: Any, short_name: str
) -> str | None:
    try:
        sticker_set = await _fetch_sticker_set(client, short_name)
    except Exception:  # noqa: BLE001 - optional preview fallback
        return None
    if not sticker_set:
        return None
    set_info = getattr(sticker_set, "set", None)
    documents = getattr(sticker_set, "documents", None) or []
    data: bytes | None = None
    if isinstance(set_info, tl_types.StickerSet):
        thumbs = getattr(set_info, "thumbs", None)
        if thumbs:
            thumb_version = getattr(set_info, "thumb_version", None)
            if thumb_version is not None:
                thumb_ref = tl_types.InputStickerSetThumb(
                    stickerset=InputStickerSetShortName(
                        short_name=short_name
                    ),
                    thumb_version=int(thumb_version),
                )
                data = await _download_file_bytes(client, thumb_ref)
            if data is None:
                data = await _download_media_bytes(
                    client, thumbs[0], fallback_full=False
                )
        elif documents:
            data = await _download_media_bytes(client, documents[0])
    else:
        if getattr(set_info, "thumbs", None):
            data = await _download_media_bytes(
                client, set_info.thumbs[0], fallback_full=False
            )
        elif documents:
            data = await _download_media_bytes(client, documents[0])
    if not data:
        return None
    return base64.b64encode(data).decode("utf-8")


async def _custom_emoji_thumbnail_b64(
    client: Any, document: Any
) -> str | None:
    if document is None:
        return None
    thumbs = _thumbnail_sizes(document)
    if thumbs:
        raw_thumb = thumbs[0]
        if isinstance(document, tl_types.Document) or isinstance(
            raw_thumb,
            (
                tl_types.PhotoSize,
                tl_types.PhotoCachedSize,
                tl_types.PhotoStrippedSize,
                tl_types.PhotoPathSize,
                tl_types.VideoSize,
            ),
        ):
            data = await _download_media_bytes(
                client, document, thumb=raw_thumb, fallback_full=False
            )
        else:
            data = await _download_media_bytes(
                client, raw_thumb, fallback_full=False
            )
            if data is None:
                data = await _download_media_bytes(
                    client, document, thumb=raw_thumb, fallback_full=False
                )
    else:
        data = await _download_media_bytes(client, document)
    if not data:
        return None
    return base64.b64encode(data).decode("utf-8")


async def transform_sticker_set_owner(
    value: Any, modules: dict[str, Any]
) -> TransformResult:
    try:
        text = _value_text(value)
        field = _first_field(
            text,
            (
                "short_name",
                "sticker_set",
                "link",
                "url",
                "title",
                "name",
            ),
        )
        if field:
            text = field
        addstickers = re.search(
            r"/addstickers/([^/?#\s]+)", text, re.IGNORECASE
        )
        if addstickers:
            text = addstickers.group(1)
        clean_name = normalize_identifier(text)
        if not clean_name:
            return TransformResult(
                content="No sticker set short name specified"
            )
        client = await _connect(modules)
        sticker_set = await _fetch_sticker_set(client, clean_name)
        set_info = getattr(sticker_set, "set", None) if sticker_set else None
        if set_info is None or getattr(set_info, "id", None) is None:
            return TransformResult(
                content=(
                    f"Error finding sticker set owner: Sticker pack "
                    f"'{clean_name}' not found"
                )
            )
        owner_id = int(set_info.id) >> 32
        user = None
        try:
            user = await _get_user(client, owner_id)
        except Exception:  # noqa: BLE001 - synthetic profile below
            user = None
        if user is None or _user_deleted(user):
            lookup_bot = _setting_value(
                modules,
                ("user_lookup_bot", "USER_LOOKUP_BOT", "tgdb_bot"),
                _USER_LOOKUP_BOT,
            )
            if lookup_bot:
                inline_results = await _query_inline_bot(
                    client, str(lookup_bot), str(owner_id)
                )
                for result in inline_results:
                    for text_value in _inline_result_texts(result):
                        username = extract_username_from_text(text_value)
                        if not username:
                            continue
                        try:
                            user = await _get_user(client, username)
                        except Exception:  # noqa: BLE001 - synthesize below
                            user = SimpleNamespace(
                                id=owner_id,
                                username=username,
                                first_name=username,
                                last_name=None,
                                bot=False,
                            )
                        if user is not None:
                            break
                    if user is not None:
                        break
        if user is None or _user_deleted(user):
            user = SimpleNamespace(
                id=owner_id,
                username=None,
                first_name=f"User #{owner_id}",
                last_name=None,
                bot=False,
            )
        child = await _profile_child(
            client,
            user,
            extra_fields={
                "Extracted Owner ID": owner_id,
                "Sticker Set": clean_name,
            },
        )
        return TransformResult(children=[child])
    except Exception as exc:  # noqa: BLE001 - surface failures in graph
        return _error("Sticker set owner lookup", exc)


async def sticker_set_preview_b64(client: Any, short_name: str) -> str | None:
    """Public helper used by channel sticker/emoji transforms."""
    return await _sticker_set_thumbnail_b64(client, short_name)


async def custom_emoji_preview_b64(client: Any, document: Any) -> str | None:
    """Public helper used by the custom-emoji transform."""
    return await _custom_emoji_thumbnail_b64(client, document)


def flatten_exif(data: dict[str, Any], prefix: str = "") -> dict[str, Any]:
    """Flatten nested EXIF dictionaries into dotted ``key: value`` pairs."""
    items: dict[str, Any] = {}
    for key, value in data.items():
        full_key = f"{prefix}.{key}" if prefix else str(key)
        if isinstance(value, dict) and value:
            items.update(flatten_exif(value, full_key))
        else:
            items[full_key] = str(value)
    return items


def extract_exif(data: bytes) -> dict[str, Any]:
    """Parse EXIF metadata from JPEG bytes, returning ``{}`` on failure."""
    if not data:
        return {}
    try:
        with Image.open(io.BytesIO(data)) as image:
            exif = image.getexif()
            if not exif:
                return {}
            ifd_lookup = {ifd.value: ifd.name for ifd in ExifTags.IFD}
            result: dict[str, Any] = {}
            for ifd_code, ifd_name in ifd_lookup.items():
                if ifd_code not in exif:
                    continue
                ifd_data = exif.get_ifd(ifd_code)
                parsed = {
                    str(
                        ExifTags.GPSTAGS.get(tag)
                        or ExifTags.TAGS.get(tag)
                        or tag
                    ): str(val)
                    for tag, val in ifd_data.items()
                }
                if parsed:
                    result[ifd_name] = parsed
            return result
    except Exception:  # noqa: BLE001 - malformed image
        return {}


async def media_preview_data_uri(
    client: Any, message: Any, media_obj: Any = None
) -> str | None:
    """Public helper to fetch a base64 preview for channel media messages."""
    return await _preview_data_uri(client, message, media_obj)


async def raw_photo_details(
    client: Any, message: Any, document: Any
) -> tuple[dict[str, Any], str | None]:
    """Download a raw photo, extract EXIF and return preview fields."""
    file_bytes = await _download_full_bytes(client, message)
    metadata: dict[str, Any] = {}
    if file_bytes:
        metadata = extract_exif(file_bytes)
    preview = await _preview_data_uri(client, message, document)
    if preview is None and file_bytes:
        has_thumb = any(
            _thumbnail_sizes(source)
            for source in _preview_sources(message, document)
            if source is not None
        )
        if not has_thumb:
            preview = _data_uri_from_bytes(file_bytes)
    return metadata, preview


def default_photo_uri(profile_id: int) -> str:
    return _data_uri_from_b64(get_default_photo_b64(profile_id))


# Expose types referenced in type hints for callers that import helpers.
_TL_TYPES = tl_types
__all__ = [
    "Candidate",
    "CandidateHandler",
    "DESKTOP",
    "DeviceSignature",
    "ExtractedReferral",
    "MAP",
    "P2PUnavailableError",
    "PALETTE",
    "ReferralLinkItem",
    "ReferralMatch",
    "ResolvedGroup",
    "SIGNATURES",
    "SMARTPHONE",
    "TgScanGroup",
    "TgScanResult",
    "async_query_tgscan",
    "collect_bot_referrals",
    "custom_emoji_preview_b64",
    "data_uri_from_b64",
    "data_uri_from_bytes",
    "default_photo_uri",
    "download_avatar_b64",
    "extract_exif",
    "extract_group_links_from_text",
    "extract_profile_id_from_referral",
    "extract_referrals_from_message",
    "extract_text_slice",
    "extract_username_from_text",
    "fetch_profile_ip",
    "find_missing_ids",
    "flatten_exif",
    "get_color",
    "get_default_photo_b64",
    "identify_device",
    "media_preview_data_uri",
    "normalize_identifier",
    "normalize_phone",
    "parse_bot_referral",
    "parse_candidate",
    "query_tgscan",
    "raw_photo_details",
    "search_user_groups",
    "search_user_groups_mtproto",
    "sticker_set_preview_b64",
    "transform_bot_referral_profile",
    "transform_bot_referral_to_profile",
    "transform_compressed_image_os",
    "transform_deleted_posts",
    "transform_forwarded_users",
    "transform_phone_to_profile",
    "transform_profile_to_group",
    "transform_profile_to_ip",
    "transform_sticker_set_owner",
]
