"""Telethon-backed graph transforms for public Telegram channel data."""

from __future__ import annotations

import re
from urllib.parse import parse_qs, urlparse

from telethon import functions
from telethon.tl.types import (
    ChannelParticipantsAdmins,
    DocumentAttributeCustomEmoji,
    DocumentAttributeFilename,
    DocumentAttributeSticker,
    DocumentAttributeVideo,
    MessageEntityTextUrl,
    PeerChannel,
    PeerChat,
    PeerUser,
)
from telethon.tl.types import (
    Chat as TLChat,
)

from .models import ChildNodeDef, TransformResult

_CHANNEL_LINK = re.compile(
    r"(?:https?://)?(?:www\.)?(?:t\.me|telegram\.me|telegram\.dog)/([A-Za-z0-9_+-]+)",
    re.IGNORECASE,
)
_REFERRAL_PARAMS = ("start", "startapp", "startgroup", "startattach", "ref", "referral")
_URL_RE = re.compile(
    r"(?:https?://|tg://|(?:www\.)?(?:t\.me|telegram\.me|telegram\.dog)/)"
    r"[^\s<>'\"]+",
    re.IGNORECASE,
)
_MESSAGE_LIMIT = 500


def _normalize_target(value: str) -> str:
    value = str(value or "").strip()
    if value.lower().startswith("tg://resolve?"):
        parsed = urlparse(value)
        value = (parse_qs(parsed.query).get("domain") or [""])[0]
    link = _CHANNEL_LINK.search(value)
    if link:
        path = (
            urlparse(value if "://" in value else f"https://{value.lstrip('@')}")
            .path.strip("/")
            .split("/")
        )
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


def _field_lines(fields: dict[str, object]) -> str:
    return "\n".join(
        f"{key}: {value}"
        for key, value in fields.items()
        if value is not None and value != ""
    )


def _child(title: str, entity_type: str, **fields) -> ChildNodeDef:
    evidence = fields.pop("evidence", [])
    return ChildNodeDef(
        title=str(title),
        entity_type=entity_type,
        content=_field_lines(fields),
        evidence=evidence,
    )


def _display_name(entity) -> str:
    title = getattr(entity, "title", None)
    if title:
        return str(title)
    first = getattr(entity, "first_name", None) or ""
    last = getattr(entity, "last_name", None) or ""
    return " ".join(part for part in (first, last) if part) or str(entity.id)


def _message_url(entity, message) -> str:
    username = getattr(entity, "username", None)
    if username:
        return f"https://t.me/{username}/{message.id}"
    peer_id = int(getattr(entity, "id", 0))
    bare_id = str(abs(peer_id))
    if bare_id.startswith("100"):
        bare_id = bare_id[3:]
    return f"https://t.me/c/{bare_id}/{message.id}"


async def _connect(modules):
    engine = modules.get("tg_osint")
    if engine is None:
        raise RuntimeError("Telegram OSINT module is unavailable")
    client = await engine.get_client()
    if client is None:
        raise RuntimeError("Telegram is not authorized. Sign in from the Telegram tab.")
    return client


async def _resolve(client, value):
    target = _normalize_target(value)
    if target.lstrip("-").isdigit():
        target = int(target)
    return await client.get_entity(target)


def _error(label: str, exc: Exception) -> TransformResult:
    return TransformResult(content=f"{label} failed: {exc}")


async def _linked_group(value, modules):
    try:
        client = await _connect(modules)
        channel = await _resolve(client, value)
        full = await client(functions.channels.GetFullChannelRequest(channel))
        linked_id = getattr(full.full_chat, "linked_chat_id", None)
        if not linked_id:
            return TransformResult(content="No linked discussion group found")
        group = await client.get_entity(PeerChannel(linked_id))
        return TransformResult(
            children=[
                _child(
                    _display_name(group),
                    "Telegram Group",
                    id=group.id,
                    username=getattr(group, "username", None),
                    link=f"https://t.me/{group.username}"
                    if getattr(group, "username", None)
                    else None,
                )
            ]
        )
    except Exception as exc:
        return _error("Linked discussion group lookup", exc)


async def _similar_channels(value, modules):
    try:
        client = await _connect(modules)
        channel = await _resolve(client, value)
        response = await client(
            functions.channels.GetChannelRecommendationsRequest(channel)
        )
        children = []
        for item in getattr(response, "chats", [])[:50]:
            children.append(
                _child(
                    _display_name(item),
                    "Telegram Channel",
                    id=item.id,
                    username=getattr(item, "username", None),
                    members=getattr(item, "participants_count", None),
                    link=f"https://t.me/{item.username}"
                    if getattr(item, "username", None)
                    else None,
                )
            )
        return TransformResult(
            children=children,
            content="No similar channels returned" if not children else "",
        )
    except Exception as exc:
        return _error("Similar channel lookup", exc)


async def _authors(value, modules):
    try:
        client = await _connect(modules)
        channel = await _resolve(client, value)
        found = set()
        async for message in client.iter_messages(channel, limit=_MESSAGE_LIMIT):
            if getattr(message, "fwd_from", None):
                continue
            signature = (getattr(message, "post_author", None) or "").strip()
            if signature:
                found.add(signature)
        return TransformResult(
            children=[
                _child(name, "Telegram Author", channel=_display_name(channel))
                for name in sorted(found, key=str.casefold)
            ]
        )
    except Exception as exc:
        return _error("Channel author lookup", exc)


def _referral_matches(text: str):
    for candidate in _URL_RE.findall(text or ""):
        cleaned = candidate.rstrip(".,;:!?)]}")
        if cleaned.lower().startswith("tg://"):
            parsed = urlparse(cleaned)
            query = parse_qs(parsed.query)
            username = (query.get("domain") or [""])[0].lstrip("@")
        else:
            parsed = urlparse(cleaned if "://" in cleaned else f"https://{cleaned}")
            if parsed.netloc.lower().removeprefix("www.") not in {
                "t.me",
                "telegram.me",
                "telegram.dog",
            }:
                continue
            username = parsed.path.strip("/").split("/", 1)[0].lstrip("@")
            query = parse_qs(parsed.query)
        if not username:
            continue
        param = next(
            (name for name in _REFERRAL_PARAMS if (query.get(name) or [""])[0]), None
        )
        if param:
            code = query[param][0]
            canonical = f"https://t.me/{username}?{param}={code}"
            yield canonical, username, param, code


async def _bot_referrals(value, modules):
    try:
        client = await _connect(modules)
        channel = await _resolve(client, value)
        found = {}
        async for message in client.iter_messages(channel, limit=_MESSAGE_LIMIT):
            texts = [getattr(message, "message", "") or ""]
            for entity in getattr(message, "entities", []) or []:
                if isinstance(entity, MessageEntityTextUrl):
                    texts.append(entity.url)
            markup = getattr(message, "reply_markup", None)
            for row in getattr(markup, "rows", []) or []:
                for button in getattr(row, "buttons", []) or []:
                    texts.append(getattr(button, "url", "") or "")
                    web_app = getattr(button, "web_app", None)
                    texts.append(getattr(web_app, "url", "") or "")
            for text in texts:
                for url, username, param, code in _referral_matches(text):
                    found.setdefault(
                        url,
                        _child(
                            url,
                            "Telegram Referral",
                            bot=f"@{username}",
                            parameter=param,
                            code=code,
                            post_id=message.id,
                            post_url=_message_url(channel, message),
                            evidence=[_message_url(channel, message)],
                        ),
                    )
        return TransformResult(children=list(found.values()))
    except Exception as exc:
        return _error("Bot referral scan", exc)


def _forward_peer(message):
    forwarded = getattr(message, "fwd_from", None)
    peer = getattr(forwarded, "from_id", None)
    if isinstance(peer, PeerChannel):
        return peer, "Telegram Channel"
    if isinstance(peer, PeerChat):
        return peer, "Telegram Group"
    if isinstance(peer, PeerUser):
        return peer, "Telegram Profile"
    return None, None


async def _forward_sources(value, modules):
    try:
        client = await _connect(modules)
        channel = await _resolve(client, value)
        found = {}
        async for message in client.iter_messages(channel, limit=_MESSAGE_LIMIT):
            peer, entity_type = _forward_peer(message)
            if peer is None:
                continue
            key = (
                entity_type,
                peer.user_id
                if isinstance(peer, PeerUser)
                else peer.channel_id
                if isinstance(peer, PeerChannel)
                else peer.chat_id,
            )
            if key in found:
                continue
            try:
                entity = await client.get_entity(peer)
            except Exception:
                continue
            found[key] = _child(
                _display_name(entity),
                entity_type,
                id=entity.id,
                username=getattr(entity, "username", None),
                source_post_id=message.id,
            )
        return TransformResult(children=list(found.values()))
    except Exception as exc:
        return _error("Forward source lookup", exc)


async def _media(value, modules, media_kind: str):
    try:
        client = await _connect(modules)
        channel = await _resolve(client, value)
        children = []
        async for message in client.iter_messages(channel, limit=_MESSAGE_LIMIT):
            if media_kind in {"photo", "video", "raw_photo"} and getattr(
                message, "fwd_from", None
            ):
                continue
            media = getattr(message, "media", None)
            document = getattr(media, "document", None)
            photo = getattr(media, "photo", None)
            if media_kind == "photo" and photo is None:
                continue
            if media_kind in {"video", "circle", "raw_photo"} and document is None:
                continue
            attrs = getattr(document, "attributes", []) or []
            is_video = any(isinstance(attr, DocumentAttributeVideo) for attr in attrs)
            is_circle = any(
                isinstance(attr, DocumentAttributeVideo)
                and getattr(attr, "round_message", False)
                for attr in attrs
            )
            filename = next(
                (
                    attr.file_name
                    for attr in attrs
                    if isinstance(attr, DocumentAttributeFilename)
                ),
                None,
            )
            mime = getattr(document, "mime_type", "") if document else "image/jpeg"
            if media_kind == "video" and not is_video:
                continue
            if media_kind == "circle" and not is_circle:
                continue
            if media_kind == "raw_photo" and not mime.startswith("image/"):
                continue
            entity_type = {
                "photo": "Telegram Photo",
                "video": "Telegram Video",
                "circle": "Telegram Circle",
                "raw_photo": "Telegram Raw Photo",
            }[media_kind]
            url = _message_url(channel, message)
            fields = {
                "post_id": message.id,
                "mime_type": mime,
                "size": getattr(document, "size", None),
                "file_name": filename,
                "caption": (getattr(message, "message", "") or "")[:300],
                "url": url,
            }
            if media_kind in {"video", "circle"}:
                video_attr = next(
                    (
                        attr
                        for attr in attrs
                        if isinstance(attr, DocumentAttributeVideo)
                    ),
                    None,
                )
                fields["duration_seconds"] = getattr(video_attr, "duration", None)
            children.append(
                _child(
                    filename
                    or (
                        getattr(message, "message", "")
                        or f"{media_kind.title()} #{message.id}"
                    )[:80],
                    entity_type,
                    **fields,
                    evidence=[url],
                )
            )
        return TransformResult(children=children)
    except Exception as exc:
        return _error(f"Channel {media_kind} scan", exc)


async def _sticker_sets(value, modules, *, custom_emoji=False):
    try:
        client = await _connect(modules)
        channel = await _resolve(client, value)
        sets = {}
        async for message in client.iter_messages(channel, limit=_MESSAGE_LIMIT):
            if custom_emoji and getattr(message, "fwd_from", None):
                continue
            document = getattr(getattr(message, "media", None), "document", None)
            for attr in getattr(document, "attributes", []) or []:
                if custom_emoji and not isinstance(attr, DocumentAttributeCustomEmoji):
                    continue
                if not custom_emoji and not isinstance(attr, DocumentAttributeSticker):
                    continue
                sticker_set = getattr(attr, "stickerset", None)
                short_name = getattr(sticker_set, "short_name", None)
                if short_name:
                    sets[short_name] = _child(
                        short_name,
                        "Telegram Sticker Set",
                        short_name=short_name,
                        kind="custom emoji" if custom_emoji else "sticker",
                        channel=_display_name(channel),
                    )
        return TransformResult(children=list(sets.values()))
    except Exception as exc:
        label = "Custom emoji" if custom_emoji else "Sticker set"
        return _error(f"{label} scan", exc)


async def _message_gaps(value, modules):
    try:
        client = await _connect(modules)
        channel = await _resolve(client, value)
        ids = sorted(
            {
                int(message.id)
                async for message in client.iter_messages(channel, limit=_MESSAGE_LIMIT)
            }
        )
        gaps = []
        for lower, upper in zip(ids, ids[1:]):
            if upper - lower > 1:
                gaps.append(
                    _child(
                        f"IDs {lower + 1}–{upper - 1}",
                        "Telegram Message Gap",
                        first_missing_id=lower + 1,
                        last_missing_id=upper - 1,
                        note=(
                            "An ID gap is not proof of deleted posts; IDs may be "
                            "non-sequential."
                        ),
                    )
                )
        return TransformResult(
            children=gaps,
            content=(
                "No message ID gaps in the scanned range"
                if not gaps
                else (
                    "Message ID gaps are observations only and do not establish "
                    "that posts were deleted."
                )
            ),
        )
    except Exception as exc:
        return _error("Message ID gap scan", exc)


async def _group_admins(value, modules):
    try:
        client = await _connect(modules)
        group = await _resolve(client, value)
        children = []
        async for user in client.iter_participants(
            group, filter=ChannelParticipantsAdmins(), limit=100
        ):
            children.append(
                _child(
                    _display_name(user),
                    "Telegram Profile",
                    id=user.id,
                    username=getattr(user, "username", None),
                    bot=getattr(user, "bot", None),
                )
            )
        return TransformResult(children=children)
    except Exception as exc:
        return _error("Group admin lookup", exc)


async def _profile_details(value, modules):
    try:
        client = await _connect(modules)
        text = str(value or "").strip()
        username = re.search(r"(?im)^\s*username:\s*@?([A-Za-z0-9_]{4,32})\s*$", text)
        peer_id = re.search(r"(?im)^\s*(?:id|telegram_id):\s*(-?\d{5,16})\s*$", text)
        target = (
            username.group(1)
            if username
            else (peer_id.group(1) if peer_id else _normalize_target(text))
        )
        if target.lstrip("-").isdigit():
            target = int(target)
        user = await client.get_entity(target)
        fields = {
            "ID": getattr(user, "id", None),
            "Username": f"@{user.username}"
            if getattr(user, "username", None)
            else None,
            "Name": _display_name(user),
            "Bot": getattr(user, "bot", None),
            "Verified": getattr(user, "verified", None),
        }
        return TransformResult(content=_field_lines(fields))
    except Exception as exc:
        return _error("Public profile lookup", exc)


async def _public_entity(value, modules):
    try:
        client = await _connect(modules)
        entity = await _resolve(client, value)
        if getattr(entity, "bot", None) is not None or hasattr(entity, "first_name"):
            entity_type = "Telegram Profile"
        elif (
            isinstance(entity, TLChat)
            or getattr(entity, "megagroup", False)
            or getattr(entity, "gigagroup", False)
        ):
            entity_type = "Telegram Group"
        elif hasattr(entity, "title"):
            entity_type = "Telegram Channel"
        else:
            return TransformResult(
                content="Telegram returned an unsupported entity type"
            )
        username = getattr(entity, "username", None)
        return TransformResult(
            children=[
                _child(
                    _display_name(entity),
                    entity_type,
                    id=getattr(entity, "id", None),
                    username=username,
                    link=f"https://t.me/{username}" if username else None,
                    evidence=[f"https://t.me/{username}"] if username else [],
                )
            ]
        )
    except Exception as exc:
        return _error("Telegram public entity lookup", exc)


async def transform_linked_group(value, modules):
    return await _linked_group(value, modules)


async def transform_similar_channels(value, modules):
    return await _similar_channels(value, modules)


async def transform_authors(value, modules):
    return await _authors(value, modules)


async def transform_bot_referrals(value, modules):
    return await _bot_referrals(value, modules)


async def transform_forward_sources(value, modules):
    return await _forward_sources(value, modules)


async def transform_photos(value, modules):
    return await _media(value, modules, "photo")


async def transform_videos(value, modules):
    return await _media(value, modules, "video")


async def transform_circles(value, modules):
    return await _media(value, modules, "circle")


async def transform_raw_photos(value, modules):
    return await _media(value, modules, "raw_photo")


async def transform_sticker_sets(value, modules):
    return await _sticker_sets(value, modules)


async def transform_emoji_sets(value, modules):
    return await _sticker_sets(value, modules, custom_emoji=True)


async def transform_message_gaps(value, modules):
    return await _message_gaps(value, modules)


async def transform_group_admins(value, modules):
    return await _group_admins(value, modules)


async def transform_profile_details(value, modules):
    return await _profile_details(value, modules)


async def transform_public_entity(value, modules):
    return await _public_entity(value, modules)


__all__ = [
    "transform_authors",
    "transform_bot_referrals",
    "transform_circles",
    "transform_emoji_sets",
    "transform_forward_sources",
    "transform_group_admins",
    "transform_linked_group",
    "transform_message_gaps",
    "transform_photos",
    "transform_profile_details",
    "transform_public_entity",
    "transform_raw_photos",
    "transform_similar_channels",
    "transform_sticker_sets",
    "transform_videos",
]
