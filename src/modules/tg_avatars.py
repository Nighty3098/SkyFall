"""Resolve and cache Telegram avatars and sticker-set previews for graph cards.

Telegram transforms already attach avatar ``data:image/...`` URIs as evidence
when an authorized MTProto session is available.  Nodes created manually,
imported from a file, or produced by a transform that could not download the
image still need a way to obtain the image.  This module provides:

* a quick public ``t.me`` ``og:image`` fallback for public channels/groups
  (works without an authorized Telegram session);
* MTProto lookup via the shared ``TgOSINT`` client for private entities and
  sticker/custom-emoji set previews;
* a small in-memory cache plus in-flight request deduplication used by the
  graph cards when they are painted.
"""

from __future__ import annotations

import asyncio
import base64
import html
import inspect
import re
import time
import urllib.parse
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from loguru import logger

from src.modules.tg.proxy import (
    parse_proxies_text,
    proxy_text_for,
    proxy_url_for,
    proxy_url_from_settings,
    refresh_engine_proxy,
)

AVATAR_ENTITY_TYPES = {
    "Telegram Channel",
    "Telegram Group",
    "Telegram Sticker Set",
}

_TME_HOSTS = {
    "t.me",
    "www.t.me",
    "telegram.me",
    "www.telegram.me",
    "telegram.dog",
    "www.telegram.dog",
}
_RESERVED_TME_PATHS = {
    "addstickers",
    "addemoji",
    "addlist",
    "boost",
    "c",
    "contact",
    "iv",
    "joinchat",
    "proxy",
    "s",
    "share",
    "socks",
}
_USERNAME_RE = re.compile(r"^[A-Za-z0-9_]{4,32}$")
_NUMERIC_ID_RE = re.compile(r"^-?\d{1,20}$")
_STICKER_NAME_RE = re.compile(r"^[A-Za-z0-9_]{3,64}$")
_STICKER_URL_RE = re.compile(
    r"(?:https?://)?(?:www\.)?(?:t\.me|telegram\.me|telegram\.dog)/"
    r"(?:addstickers|addemoji)/([A-Za-z0-9_]{3,64})",
    re.IGNORECASE,
)
_URL_TOKEN_RE = re.compile(
    r"(?<![\w./-])(?:"
    r"(?:https?://)?(?:www\.)?(?:t\.me|telegram\.me|telegram\.dog)/[^\s<>\"']+"
    r"|tg://resolve\?[^\s<>\"']+"
    r")",
    re.IGNORECASE,
)
_MENTION_RE = re.compile(r"(?<![A-Za-z0-9_])@([A-Za-z0-9_]{4,32})(?![A-Za-z0-9_])")
_META_TAG_RE = re.compile(r"<meta\b[^>]*>", re.IGNORECASE | re.DOTALL)
_ATTR_RE = re.compile(r"""([A-Za-z_:][-A-Za-z0-9_:.]*)\s*=\s*(?:"([^"]*)"|'([^']*)')""")
_USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) SkyFall/1.0"

_MAX_IMAGE_BYTES = 12 * 1024 * 1024
_HTTP_TIMEOUT = 8.0
_POSITIVE_TTL = 12 * 60 * 60.0
_NEGATIVE_TTL = 60.0
_CLIENT_FAILURE_COOLDOWN = 30.0
_MAX_CACHE_ENTRIES = 512


def _is_username(value: str) -> bool:
    return bool(_USERNAME_RE.fullmatch(value)) and not value.isdigit()


@dataclass(frozen=True)
class AvatarTarget:
    """A Telegram entity whose avatar/icon can be resolved."""

    kind: str  # "channel", "group" or "sticker"
    identifier: str

    @property
    def is_public_username(self) -> bool:
        return self.kind in {"channel", "group"} and _is_username(self.identifier)

    @property
    def cache_key(self) -> str:
        if self.kind == "sticker":
            return f"sticker:{self.identifier}"
        return f"{self.kind}:{self.identifier.lower()}"


def _username_from_url(value: str) -> str | None:
    raw = str(value or "").strip()
    if not raw:
        return None
    if raw.lower().startswith("tg://resolve"):
        parsed = urllib.parse.urlparse(raw)
        query = urllib.parse.parse_qs(parsed.query)
        raw = (query.get("domain") or [""])[0]
        username = raw.strip().lstrip("@")
        return username if _is_username(username) else None
    candidate = raw if "://" in raw else f"https://{raw.lstrip('/')}"
    try:
        parsed = urllib.parse.urlparse(candidate)
    except ValueError:
        return None
    host = (parsed.hostname or "").lower()
    if host not in _TME_HOSTS:
        return None
    parts = [part for part in parsed.path.split("/") if part]
    if not parts:
        return None
    if parts[0].lower() == "s" and len(parts) > 1:
        parts = parts[1:]
    first = parts[0].lstrip("@")
    if (
        first.lower() in _RESERVED_TME_PATHS
        or first.startswith("+")
        or first.isdigit()
        or not _is_username(first)
    ):
        return None
    return first


def _sticker_from_url(value: str) -> str | None:
    raw = str(value or "").strip()
    if not raw:
        return None
    if raw.lower().startswith("tg://addstickers"):
        parsed = urllib.parse.urlparse(raw)
        query = urllib.parse.parse_qs(parsed.query)
        name = (query.get("set") or [""])[0].strip()
        return name or None
    match = _STICKER_URL_RE.search(raw)
    if match:
        return match.group(1)
    return None


def _username_from_text(value: str) -> str | None:
    """Find a public Telegram username in free-form text or a URL."""
    raw = str(value or "").strip()
    if not raw:
        return None
    username = _username_from_url(raw)
    if username:
        return username
    for match in _URL_TOKEN_RE.finditer(raw):
        token = match.group(0).rstrip(".,;:!?)]}")
        username = _username_from_url(token)
        if username:
            return username
    for match in _MENTION_RE.finditer(raw):
        username = match.group(1)
        if _is_username(username):
            return username
    return None


def _strip_identifier_prefix(value: str) -> str:
    raw = str(value or "").strip().strip("\"'")
    lowered = raw.lower()
    for prefix in ("channel:", "group:", "chat:", "user:"):
        if lowered.startswith(prefix):
            return raw[len(prefix) :].strip()
    return raw


def _username_from_field(value: str) -> str | None:
    raw = _strip_identifier_prefix(value)
    if not raw:
        return None
    username = _username_from_text(raw)
    if username:
        return username
    if raw.startswith("@"):
        raw = raw[1:].strip()
    return raw if _is_username(raw) else None


def _single_content_token(content: str) -> str | None:
    lines = [line.strip() for line in str(content or "").splitlines() if line.strip()]
    if len(lines) != 1:
        return None
    token = lines[0].strip().strip("\"'")
    if not token or any(char.isspace() for char in token):
        return None
    return token


def _content_fields(content: str) -> list[tuple[str, str]]:
    fields: list[tuple[str, str]] = []
    for line in str(content or "").splitlines():
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        key = key.strip().lower()
        value = value.strip()
        if key and value:
            fields.append((key, value))
    return fields


def _extract_channel_target(
    title: str, content: str, evidence: list[str] | None
) -> AvatarTarget | None:
    for value in evidence or []:
        username = _username_from_url(value)
        if username:
            return AvatarTarget(kind="channel", identifier=username)

    fields = _content_fields(content)
    for key, value in fields:
        if key in {
            "username",
            "handle",
            "user",
            "login",
            "channel",
            "identifier",
            "tg_id",
        }:
            username = _username_from_field(value)
            if username:
                return AvatarTarget(kind="channel", identifier=username)
        if key in {"link", "url"}:
            username = _username_from_text(value)
            if username:
                return AvatarTarget(kind="channel", identifier=username)

    for key, value in fields:
        if key not in {
            "id",
            "chat_id",
            "channel_id",
            "tg_id",
            "peer_id",
            "identifier",
        }:
            continue
        identifier = _strip_identifier_prefix(value)
        if _NUMERIC_ID_RE.fullmatch(identifier) and int(identifier) != 0:
            return AvatarTarget(kind="channel", identifier=identifier)

    username = _username_from_text(content)
    if username:
        return AvatarTarget(kind="channel", identifier=username)
    token = _single_content_token(content)
    if token:
        bare = token.lstrip("@")
        if _is_username(bare):
            return AvatarTarget(kind="channel", identifier=bare)

    title_text = str(title or "").strip()
    username = _username_from_text(title_text)
    if username:
        return AvatarTarget(kind="channel", identifier=username)
    if not str(content or "").strip() and _is_username(title_text):
        return AvatarTarget(kind="channel", identifier=title_text)
    return None


def _extract_sticker_target(
    title: str, content: str, evidence: list[str] | None
) -> AvatarTarget | None:
    for value in evidence or []:
        name = _sticker_from_url(value)
        if name:
            return AvatarTarget(kind="sticker", identifier=name)

    fields = _content_fields(content)
    for key, value in fields:
        if key in {"link", "url"}:
            name = _sticker_from_url(value)
            if name:
                return AvatarTarget(kind="sticker", identifier=name)
        if key in {
            "short_name",
            "sticker_set",
            "stickerset",
            "identifier",
            "set",
            "name",
        }:
            raw = _strip_identifier_prefix(value)
            name = _sticker_from_url(raw)
            if name:
                return AvatarTarget(kind="sticker", identifier=name)
            name = raw.lstrip("@")
            if _STICKER_NAME_RE.fullmatch(name):
                return AvatarTarget(kind="sticker", identifier=name)

    name = _sticker_from_url(content)
    if name:
        return AvatarTarget(kind="sticker", identifier=name)
    token = _single_content_token(content)
    if token and _STICKER_NAME_RE.fullmatch(token.lstrip("@")):
        return AvatarTarget(kind="sticker", identifier=token.lstrip("@"))

    title_text = str(title or "").strip()
    name = _sticker_from_url(title_text)
    if name:
        return AvatarTarget(kind="sticker", identifier=name)
    if (not str(content or "").strip() or not fields) and _STICKER_NAME_RE.fullmatch(
        title_text
    ):
        return AvatarTarget(kind="sticker", identifier=title_text)
    return None


def extract_avatar_target(
    entity_type: str,
    title: str = "",
    content: str = "",
    evidence: list[str] | None = None,
) -> AvatarTarget | None:
    """Extract a channel/group username or sticker-set name from a graph node."""
    if entity_type not in AVATAR_ENTITY_TYPES:
        return None
    if entity_type == "Telegram Sticker Set":
        return _extract_sticker_target(title, content, evidence)
    target = _extract_channel_target(title, content, evidence)
    if target is None:
        return None
    if entity_type == "Telegram Group":
        return AvatarTarget(kind="group", identifier=target.identifier)
    return target


def _is_placeholder_image_url(url: str) -> bool:
    try:
        host = (urllib.parse.urlparse(url).hostname or "").lower()
    except ValueError:
        return True
    return host == "telegram.org" or host.endswith(".telegram.org")


def parse_tme_og_image(page_html: str) -> str | None:
    """Return the public avatar URL advertised by a ``t.me`` page."""
    if not page_html:
        return None
    candidates: list[tuple[int, str]] = []
    for tag_match in _META_TAG_RE.finditer(page_html):
        attrs: dict[str, str] = {}
        for attr in _ATTR_RE.finditer(tag_match.group(0)):
            key = attr.group(1).lower()
            value = attr.group(2) if attr.group(2) is not None else attr.group(3)
            attrs[key] = html.unescape(value or "")
        marker = (attrs.get("property") or attrs.get("name") or "").lower()
        if marker not in {"og:image", "twitter:image"}:
            continue
        url = attrs.get("content", "").strip()
        if not url:
            continue
        if url.startswith("//"):
            url = f"https:{url}"
        if not url.startswith(("http://", "https://")):
            continue
        if _is_placeholder_image_url(url):
            continue
        priority = 0 if marker == "og:image" else 1
        candidates.append((priority, url))
    if not candidates:
        return None
    candidates.sort(key=lambda item: item[0])
    return candidates[0][1]


def _looks_like_image(data: bytes) -> bool:
    if not data:
        return False
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return True
    if data.startswith(b"\xff\xd8\xff"):
        return True
    if data.startswith((b"GIF87a", b"GIF89a")):
        return True
    if data.startswith(b"BM"):
        return True
    if len(data) >= 12 and data[0:4] == b"RIFF" and data[8:12] == b"WEBP":
        return True
    return False


def _image_mime(data: bytes) -> str:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if len(data) >= 12 and data[0:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return "image/jpeg"


def _data_uri_from_bytes(data: bytes) -> str:
    return f"data:{_image_mime(data)};base64,{base64.b64encode(data).decode('ascii')}"


def _format_proxy_tuple(entry: tuple) -> str | None:
    if not entry:
        return None
    proxy_type = str(entry[0] or "").lower()
    if proxy_type == "mtproto" or proxy_type not in {
        "http",
        "https",
        "socks4",
        "socks4a",
        "socks5",
        "socks5h",
    }:
        return None
    host = str(entry[1])
    port = entry[2]
    user = entry[3] if len(entry) > 3 else None
    password = entry[4] if len(entry) > 4 else None
    auth = ""
    if user:
        auth = f"{urllib.parse.quote(str(user), safe='')}:"
        auth += f"{urllib.parse.quote(str(password or ''), safe='')}@"
    if ":" in host and not host.startswith("["):
        host = f"[{host}]"
    return f"{proxy_type}://{auth}{host}:{port}"


def normalize_web_proxy_url(raw: Any) -> str | None:
    """Return a requests-compatible HTTP/SOCKS proxy URL or ``None``."""
    if not raw:
        return None
    if isinstance(raw, (list, tuple)) and len(raw) >= 3 and isinstance(raw[0], str):
        return _format_proxy_tuple(tuple(raw))
    text = str(raw).strip()
    if not text:
        return None
    entries = parse_proxies_text(text)
    for entry in entries:
        url = _format_proxy_tuple(entry)
        if url:
            return url
    return None


def proxy_url_for_modules(modules: dict[str, Any] | None) -> str | None:
    """Resolve the proxy configured for a graph/module registry."""
    modules = modules or {}
    proxy = modules.get("proxy")
    if proxy is not None:
        candidate = proxy_url_for(proxy)
        url = normalize_web_proxy_url(candidate)
        if url:
            return url
        text_candidate = proxy_text_for(proxy)
        url = normalize_web_proxy_url(text_candidate)
        if url:
            return url
    settings = modules.get("settings")
    return normalize_web_proxy_url(proxy_url_from_settings(settings))


def fetch_tme_avatar_bytes(
    username: str,
    proxy_url: str | None = None,
    *,
    timeout: float = _HTTP_TIMEOUT,
    session: Any = None,
) -> bytes | None:
    """Fetch a public channel/group avatar using the ``t.me`` preview page."""
    username = str(username or "").strip().lstrip("@")
    if not _is_username(username):
        return None
    import requests

    proxies = {"http": proxy_url, "https": proxy_url} if proxy_url else None
    headers = {"User-Agent": _USER_AGENT}
    getter = session.get if session is not None else requests.get
    page_url = f"https://t.me/{urllib.parse.quote(username)}"
    try:
        response = getter(page_url, headers=headers, timeout=timeout, proxies=proxies)
        response.raise_for_status()
        image_url = parse_tme_og_image(getattr(response, "text", "") or "")
        if not image_url:
            return None
        image_response = getter(
            image_url, headers=headers, timeout=timeout, proxies=proxies
        )
        image_response.raise_for_status()
        data = bytes(image_response.content or b"")
    except Exception as exc:  # noqa: BLE001 - fallback is best-effort
        logger.debug("Telegram public avatar fetch failed for {}: {}", username, exc)
        return None
    if len(data) > _MAX_IMAGE_BYTES or not _looks_like_image(data):
        return None
    return data


async def _maybe_await(value: Any) -> Any:
    if inspect.isawaitable(value):
        return await value
    return value


_CLIENT_FAILED_AT: dict[int, float] = {}
_CLIENT_PENDING: dict[tuple[int, int], asyncio.Task] = {}


async def _client_is_usable(client: Any) -> bool:
    if client is None:
        return False
    checker = getattr(client, "is_user_authorized", None)
    if callable(checker):
        try:
            authorized = await _maybe_await(checker())
        except Exception as exc:  # noqa: BLE001 - disconnected/broken client
            logger.debug("Telegram client authorization check failed: {}", exc)
            return False
        if not authorized:
            return False
    return True


async def _resolve_tg_client(engine: Any, key: int) -> Any:
    getter = getattr(engine, "get_client", None)
    client = None
    if callable(getter):
        try:
            client = await _maybe_await(getter())
        except Exception as exc:  # noqa: BLE001 - unauthorized/unavailable
            logger.debug("Telegram client unavailable for avatar fetch: {}", exc)
            client = None
    if client is None:
        client = getattr(engine, "client", None)
    if not await _client_is_usable(client):
        client = None
    if client is None:
        _CLIENT_FAILED_AT[key] = time.monotonic()
        return None
    _CLIENT_FAILED_AT.pop(key, None)
    return client


async def _get_tg_client(modules: dict[str, Any] | None) -> Any:
    modules = modules or {}
    engine = modules.get("tg_osint")
    if engine is None:
        return None
    proxy = modules.get("proxy")
    if proxy is not None:
        try:
            refresh_engine_proxy(engine, proxy)
        except Exception:  # noqa: BLE001 - proxy refresh is optional
            pass
    key = id(engine)
    now = time.monotonic()
    failed_at = _CLIENT_FAILED_AT.get(key)
    if failed_at is not None and now - failed_at < _CLIENT_FAILURE_COOLDOWN:
        return None
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return None
    pending_key = (id(loop), key)
    task = _CLIENT_PENDING.get(pending_key)
    if task is None or task.done():
        task = loop.create_task(_resolve_tg_client(engine, key))
        _CLIENT_PENDING[pending_key] = task

        def _cleanup(done_task: asyncio.Task, pk: tuple[int, int] = pending_key):
            if _CLIENT_PENDING.get(pk) is done_task:
                _CLIENT_PENDING.pop(pk, None)

        task.add_done_callback(_cleanup)
    try:
        return await asyncio.shield(task)
    except Exception as exc:  # noqa: BLE001 - best-effort fallback
        logger.debug("Telegram client lookup failed for avatar fetch: {}", exc)
        return None


async def _resolve_entity(client: Any, target: AvatarTarget) -> Any:
    getter = getattr(client, "get_entity", None)
    if not callable(getter):
        getter = getattr(client, "get_users", None)
    if not callable(getter):
        return None
    identifiers: list[Any] = [target.identifier]
    if not target.is_public_username:
        try:
            numeric = int(target.identifier)
        except (TypeError, ValueError):
            numeric = None
        if numeric is not None:
            if numeric < 0:
                identifiers = [numeric]
            else:
                # Telethon resolves positive integers as user IDs; private
                # channels/supergroups and basic chats use marked negative IDs.
                identifiers = [int(f"-100{numeric}"), -numeric, numeric]
    last_error: Exception | None = None
    for identifier in identifiers:
        try:
            entity = await _maybe_await(getter(identifier))
        except Exception as exc:  # noqa: BLE001 - try the next ID form
            last_error = exc
            continue
        if isinstance(entity, (list, tuple)):
            entity = entity[0] if entity else None
        if entity is not None:
            return entity
    if last_error is not None:
        logger.debug(
            "Telegram entity lookup failed for {}: {}",
            target.identifier,
            last_error,
        )
    return None


async def _resolve_via_mtproto(client: Any, target: AvatarTarget) -> str | None:
    from src.modules.tg_transforms import (
        _data_uri_from_b64,
        download_avatar_b64,
        sticker_set_preview_b64,
    )

    if target.kind == "sticker":
        preview_b64 = await sticker_set_preview_b64(client, target.identifier)
        return _data_uri_from_b64(preview_b64) if preview_b64 else None
    entity = await _resolve_entity(client, target)
    if entity is None:
        return None
    avatar_b64 = await download_avatar_b64(client, entity)
    if not avatar_b64:
        return None
    return _data_uri_from_b64(avatar_b64)


async def resolve_avatar_data_uri(
    target: AvatarTarget,
    modules: dict[str, Any] | None = None,
) -> str | None:
    """Resolve an avatar/preview as a ``data:image/...`` URI."""
    if not isinstance(target, AvatarTarget):
        return None
    if target.kind in {"channel", "group"}:
        if target.is_public_username:
            proxy_url = proxy_url_for_modules(modules)
            data = await asyncio.to_thread(
                fetch_tme_avatar_bytes, target.identifier, proxy_url
            )
            if data:
                return _data_uri_from_bytes(data)
        client = await _get_tg_client(modules)
        if client is not None:
            try:
                return await _resolve_via_mtproto(client, target)
            except Exception as exc:  # noqa: BLE001 - best-effort fallback
                logger.debug(
                    "Telegram avatar MTProto fetch failed for {}: {}",
                    target.identifier,
                    exc,
                )
        return None
    if target.kind == "sticker":
        client = await _get_tg_client(modules)
        if client is None:
            return None
        try:
            return await _resolve_via_mtproto(client, target)
        except Exception as exc:  # noqa: BLE001 - best-effort fallback
            logger.debug(
                "Telegram sticker preview fetch failed for {}: {}",
                target.identifier,
                exc,
            )
        return None
    return None


# ---------------------------------------------------------------------------
# In-memory cache and in-flight request deduplication
# ---------------------------------------------------------------------------

_CACHE: dict[str, tuple[float, str | None]] = {}
_PENDING: dict[str, list[Callable[[str | None], None]]] = {}
_TASKS: set[asyncio.Task] = set()


def clear_avatar_cache() -> None:
    """Clear cached avatar results and pending callbacks (mainly for tests)."""
    _CACHE.clear()
    _PENDING.clear()
    _CLIENT_FAILED_AT.clear()
    _CLIENT_PENDING.clear()


def _get_cached(key: str) -> tuple[bool, str | None]:
    entry = _CACHE.get(key)
    if entry is None:
        return False, None
    stored_at, value = entry
    ttl = _POSITIVE_TTL if value else _NEGATIVE_TTL
    if time.monotonic() - stored_at > ttl:
        _CACHE.pop(key, None)
        return False, None
    return True, value


def _store_cache(key: str, value: str | None) -> None:
    if len(_CACHE) >= _MAX_CACHE_ENTRIES and key not in _CACHE:
        oldest = min(_CACHE, key=lambda item: _CACHE[item][0])
        _CACHE.pop(oldest, None)
    _CACHE[key] = (time.monotonic(), value)


def _deliver(callbacks: list[Callable[[str | None], None]], value: str | None) -> None:
    for callback in callbacks:
        try:
            callback(value)
        except Exception:  # noqa: BLE001 - node may have been deleted
            continue


async def _load_and_deliver(
    key: str, target: AvatarTarget, modules: dict[str, Any] | None
) -> None:
    value: str | None = None
    try:
        value = await resolve_avatar_data_uri(target, modules)
    except Exception as exc:  # noqa: BLE001 - keep the card usable
        logger.debug("Telegram avatar resolution failed for {}: {}", key, exc)
    finally:
        _store_cache(key, value)
        callbacks = _PENDING.pop(key, [])
        _deliver(callbacks, value)


def schedule_avatar_fetch(
    target: AvatarTarget,
    modules: dict[str, Any] | None,
    callback: Callable[[str | None], None],
) -> bool:
    """Schedule avatar resolution on the running asyncio loop.

    Returns ``True`` when the request is pending or a cached image was
    scheduled.  Returns ``False`` when no event loop is running or the target
    recently failed and is negatively cached.
    """
    if not isinstance(target, AvatarTarget):
        return False
    key = target.cache_key
    found, cached = _get_cached(key)
    if found:
        if not cached:
            return False
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return False
        loop.call_soon(callback, cached)
        return True
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return False
    if key in _PENDING:
        _PENDING[key].append(callback)
        return True
    _PENDING[key] = [callback]
    task = loop.create_task(_load_and_deliver(key, target, modules))
    _TASKS.add(task)
    task.add_done_callback(_TASKS.discard)
    return True


__all__ = [
    "AVATAR_ENTITY_TYPES",
    "AvatarTarget",
    "clear_avatar_cache",
    "extract_avatar_target",
    "fetch_tme_avatar_bytes",
    "normalize_web_proxy_url",
    "parse_tme_og_image",
    "proxy_url_for_modules",
    "resolve_avatar_data_uri",
    "schedule_avatar_fetch",
]
