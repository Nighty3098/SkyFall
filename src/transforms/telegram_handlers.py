"""Telethon-backed graph transforms for public Telegram channel data."""

from __future__ import annotations

import asyncio
import re
from urllib.parse import parse_qs, urlparse

from telethon import functions
from telethon.tl.types import (
    Channel as TLChannel,
)
from telethon.tl.types import (
    ChannelParticipantsAdmins,
    ChatParticipantAdmin,
    ChatParticipantCreator,
    DocumentAttributeAnimated,
    DocumentAttributeCustomEmoji,
    DocumentAttributeFilename,
    DocumentAttributeSticker,
    DocumentAttributeVideo,
    MessageEntityCustomEmoji,
    PeerChannel,
    PeerChat,
    PeerUser,
)
from telethon.tl.types import (
    Chat as TLChat,
)

from src.modules.tg_transforms import (
    _call_maybe_async,
    _concurrency,
    _data_uri_from_b64,
    _fetch_custom_emoji_documents,
    _field_lines,
    _first_field,
    _forward_header,
    _forwarded_channel_source,
    _forwarded_user_source,
    _get_user,
    _invoke_request,
    _is_forwarded_from_another_chat,
    _message_url,
    _profile_child,
    _scan_limit,
    collect_bot_referrals,
    custom_emoji_preview_b64,
    download_avatar_b64,
    flatten_exif,
    media_preview_data_uri,
    raw_photo_details,
    sticker_set_preview_b64,
)
from src.modules.tg_transforms import (
    transform_bot_referral_profile as _transform_bot_referral_profile,
)
from src.modules.tg_transforms import (
    transform_compressed_image_os as _transform_compressed_image_os,
)
from src.modules.tg_transforms import (
    transform_deleted_posts as _transform_deleted_posts,
)
from src.modules.tg_transforms import (
    transform_forwarded_users as _transform_forwarded_users,
)
from src.modules.tg_transforms import (
    transform_phone_to_profile as _transform_phone_to_profile,
)
from src.modules.tg_transforms import (
    transform_profile_to_group as _transform_profile_to_group,
)
from src.modules.tg_transforms import (
    transform_profile_to_ip as _transform_profile_to_ip,
)
from src.modules.tg_transforms import (
    transform_sticker_set_owner as _transform_sticker_set_owner,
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
_MESSAGE_LIMIT = 100
_MAX_DESCRIPTION_LEN = 120


def _normalize_target(value: str) -> str:
    value = str(value or "").strip()
    if "\n" in value:
        field = _first_field(
            value,
            ("channel", "channel_id", "username", "link", "url", "id"),
        )
        if field:
            value = field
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


def _child(node_title: str, entity_type: str, **fields) -> ChildNodeDef:
    evidence = fields.pop("evidence", [])
    relationship = fields.pop("relationship", None)
    children = fields.pop("children", [])
    return ChildNodeDef(
        title=str(node_title),
        entity_type=entity_type,
        content=_field_lines(fields),
        evidence=[str(item) for item in evidence if item],
        children=children,
        relationship=relationship,
    )


def _display_name(entity) -> str:
    title = getattr(entity, "title", None)
    if title:
        return str(title)
    first = getattr(entity, "first_name", None) or ""
    last = getattr(entity, "last_name", None) or ""
    full_name = " ".join(part for part in (first, last) if part)
    if full_name:
        return full_name
    username = getattr(entity, "username", None)
    if username:
        return str(username)
    return str(getattr(entity, "id", "") or "")


def _avatar_uri(avatar_b64: str | None) -> str | None:
    if not avatar_b64:
        return None
    data = str(avatar_b64).strip()
    if not data:
        return None
    if data.startswith("data:"):
        return data
    return _data_uri_from_b64(data)


async def _avatar_evidence(client, entity, extra: list[str] | None = None) -> list[str]:
    evidence = list(extra or [])
    avatar_b64 = await download_avatar_b64(client, entity)
    uri = _avatar_uri(avatar_b64)
    if uri:
        evidence.append(uri)
    return evidence


def _entity_username(entity) -> str | None:
    username = getattr(entity, "username", None)
    if username:
        return str(username)
    usernames = getattr(entity, "usernames", None)
    if usernames:
        first = usernames[0]
        value = getattr(first, "username", first)
        if value:
            return str(value)
    return None


def _entity_link(entity) -> str | None:
    username = _entity_username(entity)
    if username:
        return f"https://t.me/{username}"
    return None


async def _connect(modules):
    engine = modules.get("tg_osint")
    if engine is None:
        raise RuntimeError("Telegram OSINT module is unavailable")
    try:
        from src.modules.tg.proxy import refresh_engine_proxy

        refresh_engine_proxy(engine, modules.get("proxy"))
    except Exception:  # noqa: BLE001 - proxy refresh must not block lookups
        pass
    client = None
    getter = getattr(engine, "get_client", None)
    if callable(getter):
        try:
            client = await _call_maybe_async(getter)
        except Exception:  # noqa: BLE001 - fall back to an already built client
            client = None
    if client is None:
        client = getattr(engine, "client", None)
    if client is None:
        raise RuntimeError("Telegram is not authorized. Sign in from the Telegram tab.")
    return client


async def _resolve(client, value):
    target = _normalize_target(value)
    if target.lstrip("-").isdigit():
        target = int(target)
    return await _call_maybe_async(client.get_entity, target)


def _error(label: str, exc: Exception) -> TransformResult:
    return TransformResult(content=f"{label} failed: {exc}")


async def _linked_group(value, modules):
    try:
        client = await _connect(modules)
        channel = await _resolve(client, value)
        full = await _invoke_request(
            client,
            functions.channels.GetFullChannelRequest(channel),
        )
        linked_id = getattr(full.full_chat, "linked_chat_id", None)
        if not linked_id:
            return TransformResult(content="No linked group found for this channel")
        group = await _call_maybe_async(client.get_entity, PeerChannel(linked_id))
        username = _entity_username(group)
        link = f"https://t.me/{username}" if username else None
        evidence = await _avatar_evidence(client, group, [link] if link else [])
        return TransformResult(
            children=[
                _child(
                    _display_name(group),
                    "Telegram Group",
                    id=getattr(group, "id", linked_id),
                    title=getattr(group, "title", None),
                    username=username,
                    link=link,
                    evidence=evidence,
                )
            ]
        )
    except Exception as exc:  # noqa: BLE001
        return _error("Linked discussion group lookup", exc)


async def _similar_channels(value, modules):
    try:
        client = await _connect(modules)
        channel = await _resolve(client, value)
        clean_target = _normalize_target(value)
        response = await _invoke_request(
            client,
            functions.channels.GetChannelRecommendationsRequest(channel),
            fallback_name="get_similar_channels",
            fallback_args=(clean_target,),
        )
        items = list(getattr(response, "chats", None) or [])
        sem = asyncio.Semaphore(_concurrency(modules))

        async def _similar_child(item):
            username = _entity_username(item)
            link = f"https://t.me/{username}" if username else None
            members = getattr(item, "participants_count", None) or getattr(
                item, "members_count", None
            )
            async with sem:
                evidence = await _avatar_evidence(client, item, [link] if link else [])
            return _child(
                _display_name(item),
                "Telegram Channel",
                id=getattr(item, "id", None),
                title=getattr(item, "title", None),
                username=username,
                members=members,
                link=link,
                evidence=evidence,
            )

        children = (
            list(await asyncio.gather(*(_similar_child(item) for item in items)))
            if items
            else []
        )
        return TransformResult(
            children=children,
            content="No similar channels returned" if not children else "",
        )
    except Exception as exc:  # noqa: BLE001
        return _error("Similar channel lookup", exc)


async def _authors(value, modules):
    try:
        client = await _connect(modules)
        channel = await _resolve(client, value)
        clean_id = _normalize_target(value)
        found: list[str] = []
        seen: set[str] = set()
        async for message in client.iter_messages(channel, limit=_scan_limit(modules)):
            if _is_forwarded_from_another_chat(message, channel, clean_id):
                continue
            signature = (getattr(message, "post_author", None) or "").strip()
            if signature and signature not in seen:
                seen.add(signature)
                found.append(signature)
        return TransformResult(
            children=[
                _child(
                    name,
                    "Telegram Author",
                    channel=_display_name(channel),
                )
                for name in found
            ]
        )
    except Exception as exc:  # noqa: BLE001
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
        referrals = await collect_bot_referrals(
            client, _normalize_target(value), limit=_scan_limit(modules)
        )
        if not referrals:
            return TransformResult(
                content=f"No bot referral links found in {_display_name(channel)}"
            )
        children = []
        for ref in referrals:
            context_label = (
                ref.button_texts[0]
                if ref.button_texts
                else (ref.link_texts[0] if ref.link_texts else None)
            )
            title = f"@{ref.bot_username} ({ref.referral_code})"
            if context_label:
                title += f" - {context_label[:30]}"
            fields = {
                "url": ref.url,
                "title": title,
                "bot": f"@{ref.bot_username}",
                "parameter": ref.referral_param,
                "code": ref.referral_code,
                "mentions": ref.mention_count,
                "first_post_id": ref.first_post_id,
                "last_post_id": ref.last_post_id,
                "post_url": ref.post_urls[0] if ref.post_urls else None,
                "button_text": " | ".join(ref.button_texts) or None,
                "link_text": " | ".join(ref.link_texts) or None,
                "forwarded": "true" if ref.is_forwarded else None,
            }
            children.append(
                _child(
                    ref.url,
                    "Telegram Referral",
                    **fields,
                    evidence=list(ref.post_urls[:5]),
                )
            )
        return TransformResult(children=children)
    except Exception as exc:  # noqa: BLE001
        return _error("Bot referral scan", exc)


def _forward_peer(message):
    forwarded = _forward_header(message)
    if forwarded is None:
        return None, None
    uid, _sender, _name = _forwarded_user_source(message)
    if uid is not None:
        return PeerUser(uid), "Telegram Profile"
    channel_id, peer, chat = _forwarded_channel_source(message)
    if channel_id is None and peer is None and chat is None:
        return None, None
    if isinstance(peer, PeerChat):
        chat_id = getattr(peer, "chat_id", None) or abs(int(channel_id or 0))
        return PeerChat(chat_id), "Telegram Group"
    if isinstance(peer, PeerChannel):
        if isinstance(chat, TLChat) or (
            not getattr(chat, "broadcast", False)
            and (getattr(chat, "megagroup", False) or getattr(chat, "gigagroup", False))
        ):
            return peer, "Telegram Group"
        return peer, "Telegram Channel"
    if peer is not None and not isinstance(peer, int):
        return peer, "Telegram Channel"
    if (
        isinstance(chat, TLChat)
        or hasattr(chat, "participants_count")
        and not getattr(chat, "broadcast", False)
        and not getattr(chat, "username", None)
    ):
        return (
            PeerChat(abs(int(getattr(chat, "id", channel_id) or channel_id))),
            "Telegram Group",
        )
    if channel_id is None:
        return None, None
    if channel_id < 0:
        entity_type = "Telegram Group"
    else:
        entity_type = "Telegram Channel"
    if chat is not None and (
        getattr(chat, "megagroup", False) or getattr(chat, "gigagroup", False)
    ):
        entity_type = "Telegram Group"
    return PeerChannel(abs(int(channel_id))), entity_type


def _fallback_forward_child(peer, entity_type, post_id):
    if isinstance(peer, PeerUser):
        label = f"User #{peer.user_id}"
        peer_id = peer.user_id
    elif isinstance(peer, PeerChannel):
        label = f"Channel #{peer.channel_id}"
        peer_id = peer.channel_id
    elif isinstance(peer, PeerChat):
        label = f"Group #{peer.chat_id}"
        peer_id = peer.chat_id
    else:
        label = str(peer)
        peer_id = None
    entity_type = (
        "Telegram Group"
        if entity_type == "Telegram Channel" and isinstance(peer, PeerChat)
        else entity_type
    )
    return _child(
        label,
        entity_type,
        id=peer_id,
        source_post_id=post_id,
    )


async def _forward_sources(value, modules):
    try:
        client = await _connect(modules)
        channel = await _resolve(client, value)
        found = {}
        async for message in client.iter_messages(channel, limit=_scan_limit(modules)):
            peer, entity_type = _forward_peer(message)
            if peer is None:
                continue
            key = (
                entity_type,
                peer.user_id
                if isinstance(peer, PeerUser)
                else peer.channel_id
                if isinstance(peer, PeerChannel)
                else peer.chat_id
                if isinstance(peer, PeerChat)
                else str(peer),
            )
            if key in found:
                continue
            try:
                entity = await _call_maybe_async(client.get_entity, peer)
            except Exception:  # noqa: BLE001 - keep minimal forward source
                entity = None
            if entity is None:
                found[key] = _fallback_forward_child(
                    peer, entity_type, getattr(message, "id", None)
                )
                continue
            username = _entity_username(entity)
            link = _entity_link(entity)
            evidence = await _avatar_evidence(client, entity, [link] if link else [])
            found[key] = _child(
                _display_name(entity),
                entity_type,
                id=getattr(entity, "id", None),
                username=username,
                source_post_id=getattr(message, "id", None),
                link=link,
                evidence=evidence,
            )
        return TransformResult(children=list(found.values()))
    except Exception as exc:  # noqa: BLE001
        return _error("Forward source lookup", exc)


async def _forwarded_groups(value, modules):
    try:
        client = await _connect(modules)
        group = await _resolve(client, value)
        found = {}
        async for message in client.iter_messages(group, limit=_scan_limit(modules)):
            peer, entity_type = _forward_peer(message)
            if peer is None or entity_type != "Telegram Group":
                continue
            peer_id = (
                peer.channel_id
                if isinstance(peer, PeerChannel)
                else peer.chat_id
                if isinstance(peer, PeerChat)
                else str(peer)
            )
            key = (entity_type, peer_id)
            if key in found:
                continue
            try:
                entity = await _call_maybe_async(client.get_entity, peer)
            except Exception:  # noqa: BLE001 - preserve a minimal source node
                entity = None
            if entity is None:
                found[key] = _fallback_forward_child(
                    peer, entity_type, getattr(message, "id", None)
                )
                continue
            username = _entity_username(entity)
            link = _entity_link(entity)
            evidence = await _avatar_evidence(client, entity, [link] if link else [])
            found[key] = _child(
                _display_name(entity),
                "Telegram Group",
                id=getattr(entity, "id", peer_id),
                username=username,
                source_message_id=getattr(message, "id", None),
                link=link,
                evidence=evidence,
            )
        children = list(found.values())
        return TransformResult(
            children=children,
            content="No forwarded groups found" if not children else "",
        )
    except Exception as exc:  # noqa: BLE001
        return _error("Forwarded group lookup", exc)


async def _forwarded_channels(value, modules):
    try:
        client = await _connect(modules)
        channel = await _resolve(client, value)
        current_id = getattr(channel, "id", None)
        clean_id = _normalize_target(value)
        entries = []
        seen_ids = set()
        async for message in client.iter_messages(channel, limit=_scan_limit(modules)):
            if _forward_peer(message)[1] != "Telegram Channel":
                continue
            if not _is_forwarded_from_another_chat(message, channel, clean_id):
                continue
            source_id, peer, chat = _forwarded_channel_source(message)
            if source_id is None:
                continue
            channel_id = source_id
            if channel_id == current_id or channel_id in seen_ids:
                continue
            seen_ids.add(channel_id)
            entity = (
                chat
                if chat is not None and getattr(chat, "title", None) is not None
                else None
            )
            entries.append((channel_id, message.id, peer, entity))

        sem = asyncio.Semaphore(_concurrency(modules))

        async def _forwarded_child(entry):
            channel_id, message_id, peer, entity = entry
            async with sem:
                if entity is None:
                    ref = peer if peer is not None else PeerChannel(channel_id)
                    try:
                        entity = await _call_maybe_async(client.get_entity, ref)
                    except Exception:  # noqa: BLE001 - minimal fallback below
                        entity = None
                if entity is None:
                    return _child(
                        f"Channel #{channel_id}",
                        "Telegram Channel",
                        id=channel_id,
                        source_post_id=message_id,
                    )
                username = _entity_username(entity)
                link = _entity_link(entity)
                evidence = await _avatar_evidence(
                    client, entity, [link] if link else []
                )
                return _child(
                    _display_name(entity),
                    "Telegram Channel",
                    id=getattr(entity, "id", channel_id),
                    title=getattr(entity, "title", None),
                    username=username,
                    source_post_id=message_id,
                    link=link,
                    evidence=evidence,
                )

        children = (
            list(await asyncio.gather(*(_forwarded_child(e) for e in entries)))
            if entries
            else []
        )
        return TransformResult(
            children=children,
            content="No forwarded channels found" if not children else "",
        )
    except Exception as exc:  # noqa: BLE001
        return _error("Forwarded channel lookup", exc)


def _read_document(message, attr_type, *, allow_message_attr=False):
    media = getattr(message, "media", None)
    document = getattr(media, "document", None)
    if document is None and allow_message_attr:
        document = getattr(message, attr_type, None)
    return document


def _media_attr(document, cls):
    for attr in getattr(document, "attributes", []) or []:
        if isinstance(attr, cls):
            return attr
    return None


async def _media(value, modules, media_kind: str):
    try:
        client = await _connect(modules)
        channel = await _resolve(client, value)
        clean_id = _normalize_target(value)
        children = []
        async for message in client.iter_messages(channel, limit=_scan_limit(modules)):
            if media_kind in {"photo", "video", "raw_photo"} and (
                _is_forwarded_from_another_chat(message, channel, clean_id)
            ):
                continue
            media = getattr(message, "media", None)
            document = getattr(media, "document", None) if media is not None else None
            photo = getattr(media, "photo", None) if media is not None else None
            if media_kind == "photo":
                if photo is None:
                    continue
            else:
                if document is None:
                    continue
            attrs = getattr(document, "attributes", []) or []
            video_attr = _media_attr(document, DocumentAttributeVideo)
            filename_attr = _media_attr(document, DocumentAttributeFilename)
            is_round = bool(
                video_attr is not None and getattr(video_attr, "round_message", False)
            )
            is_animated = _media_attr(document, DocumentAttributeAnimated) is not None
            is_circle = video_attr is not None and is_round
            is_video = video_attr is not None and not is_round and not is_animated
            filename = getattr(filename_attr, "file_name", None)
            if filename is None:
                filename = next(
                    (
                        attr.file_name
                        for attr in attrs
                        if isinstance(attr, DocumentAttributeFilename)
                    ),
                    None,
                )
            file_unique_id = getattr(document, "file_unique_id", None)
            if not filename and media_kind == "video" and file_unique_id:
                filename = f"video_{file_unique_id}.mp4"
            if not filename and media_kind == "raw_photo":
                filename = "raw_photo.jpg"
            mime = getattr(document, "mime_type", "") if document else "image/jpeg"
            if media_kind == "video" and not is_video:
                continue
            if media_kind == "circle" and not is_circle:
                continue
            if media_kind == "raw_photo" and not str(mime).startswith("image/"):
                continue
            entity_type = {
                "photo": "Telegram Photo",
                "video": "Telegram Video",
                "circle": "Telegram Circle",
                "raw_photo": "Telegram Raw Photo",
            }[media_kind]
            url = _message_url(channel, message)
            caption = getattr(message, "message", None) or getattr(
                message, "raw_text", None
            )
            caption = caption or ""
            fields = {
                "post_id": message.id,
                "mime_type": mime,
                "size": getattr(document, "size", None) if document else None,
                "document_id": getattr(document, "id", None) if document else None,
                "date": getattr(document, "date", None) if document else None,
                "file_name": filename,
                "caption": caption[:300] or None,
                "url": url,
            }
            if media_kind in {"video", "circle"} and video_attr is not None:
                duration = getattr(video_attr, "duration", None)
                if duration is not None:
                    try:
                        duration = round(float(duration))
                    except (TypeError, ValueError):
                        pass
                fields["duration_seconds"] = duration
                width = getattr(video_attr, "w", None)
                if width is None:
                    width = getattr(video_attr, "width", None)
                if width is not None:
                    fields["width"] = width
                height = getattr(video_attr, "h", None)
                if height is None:
                    height = getattr(video_attr, "height", None)
                if height is not None:
                    fields["height"] = height
                if is_circle:
                    fields["length"] = (
                        getattr(video_attr, "w", None)
                        or getattr(video_attr, "width", None)
                        or getattr(video_attr, "length", None)
                    )
            preview = None
            if media_kind == "raw_photo":
                metadata, preview = await raw_photo_details(client, message, document)
                for key, value in flatten_exif(metadata).items():
                    fields[f"exif.{key}"] = value
            else:
                preview = await media_preview_data_uri(
                    client,
                    message,
                    photo if media_kind == "photo" else document,
                )
            if preview:
                fields["base64"] = preview
            evidence = [url]
            if preview:
                evidence.append(preview)
            if media_kind in {"circle"}:
                title = url
            else:
                title = (
                    filename or (caption or f"{media_kind.title()} #{message.id}")[:80]
                )
            children.append(
                _child(
                    title,
                    entity_type,
                    **fields,
                    evidence=evidence,
                )
            )
        return TransformResult(children=children)
    except Exception as exc:  # noqa: BLE001
        return _error(f"Telegram {media_kind} scan", exc)


async def _compressed_images(value, modules):
    try:
        client = await _connect(modules)
        channel = await _resolve(client, value)
        clean_id = _normalize_target(value)
        children = []
        async for message in client.iter_messages(channel, limit=_scan_limit(modules)):
            if _is_forwarded_from_another_chat(message, channel, clean_id):
                continue
            media = getattr(message, "media", None)
            photo = getattr(media, "photo", None) if media is not None else None
            if photo is None:
                continue
            url = _message_url(channel, message)
            caption = getattr(message, "message", None) or getattr(
                message, "raw_text", None
            )
            description = (caption or f"Photo #{message.id}")[:_MAX_DESCRIPTION_LEN]
            preview = await media_preview_data_uri(client, message, photo)
            evidence = [url]
            if preview:
                evidence.append(preview)
            children.append(
                _child(
                    description or url,
                    "Photo",
                    url=url,
                    post_id=message.id,
                    description=description,
                    base64=preview,
                    evidence=evidence,
                )
            )
        return TransformResult(children=children)
    except Exception as exc:  # noqa: BLE001
        return _error("Compressed photo scan", exc)


def _sticker_set_name(document, *, custom: bool = False) -> str | None:
    if document is None:
        return None
    direct = getattr(document, "set_name", None)
    if direct:
        return str(direct)
    sticker_set = getattr(document, "stickerset", None)
    short_name = getattr(sticker_set, "short_name", None)
    if short_name:
        return str(short_name)
    attribute_cls = DocumentAttributeCustomEmoji if custom else DocumentAttributeSticker
    for attr in getattr(document, "attributes", []) or []:
        if not isinstance(attr, attribute_cls):
            continue
        sticker_set = getattr(attr, "stickerset", None)
        short_name = getattr(sticker_set, "short_name", None)
        if short_name:
            return str(short_name)
    return None


def _reaction_emoji_ids(entity) -> set[int]:
    ids: set[int] = set()
    available = getattr(entity, "available_reactions", None)
    reactions = getattr(available, "reactions", None)
    if reactions is None and isinstance(available, (list, tuple)):
        reactions = available
    for reaction in reactions or []:
        emoji_id = getattr(reaction, "custom_emoji_id", None) or getattr(
            reaction, "document_id", None
        )
        if emoji_id:
            ids.add(int(emoji_id))
    return ids


def _message_emoji_ids(message) -> set[int]:
    ids: set[int] = set()
    for attr in ("entities", "caption_entities"):
        for entity in getattr(message, attr, None) or []:
            if isinstance(entity, MessageEntityCustomEmoji):
                emoji_id = getattr(entity, "document_id", None)
            else:
                emoji_id = getattr(entity, "custom_emoji_id", None) or getattr(
                    entity, "document_id", None
                )
            if emoji_id:
                ids.add(int(emoji_id))
    return ids


async def _sticker_sets(value, modules, *, custom_emoji=False):
    try:
        client = await _connect(modules)
        channel = await _resolve(client, value)
        clean_id = _normalize_target(value)
        if custom_emoji:
            full_chat = None
            if isinstance(channel, (TLChannel, TLChat)):
                try:
                    if isinstance(channel, TLChannel):
                        full = await _invoke_request(
                            client,
                            functions.channels.GetFullChannelRequest(channel),
                        )
                    else:
                        full = await _invoke_request(
                            client,
                            functions.messages.GetFullChatRequest(
                                getattr(channel, "id", None)
                            ),
                            fallback_name="get_full_chat",
                            fallback_args=(getattr(channel, "id", None),),
                        )
                    full_chat = getattr(full, "full_chat", None) or full
                except Exception:  # noqa: BLE001 - best-effort reaction metadata
                    full_chat = None
            emoji_ids = _reaction_emoji_ids(
                full_chat if full_chat is not None else channel
            )
            async for message in client.iter_messages(
                channel, limit=_scan_limit(modules)
            ):
                if _is_forwarded_from_another_chat(message, channel, clean_id):
                    continue
                emoji_ids.update(_message_emoji_ids(message))
            documents = await _collect_custom_emoji_documents(client, sorted(emoji_ids))
            sets: dict[str, object] = {}
            for document in documents:
                set_name = _sticker_set_name(document, custom=True)
                if not set_name:
                    attribute = _media_attr(document, DocumentAttributeCustomEmoji)
                    set_name = _sticker_set_name(
                        getattr(attribute, "stickerset", None), custom=False
                    ) or getattr(document, "set_name", None)
                if set_name and set_name not in sets:
                    sets[set_name] = document
            sem = asyncio.Semaphore(_concurrency(modules))

            async def _emoji_child(item):
                set_name, document = item
                async with sem:
                    preview_b64 = await custom_emoji_preview_b64(client, document)
                    if not preview_b64:
                        preview_b64 = await sticker_set_preview_b64(client, set_name)
                link = f"https://t.me/addemoji/{set_name}"
                evidence = [link]
                if preview_b64:
                    evidence.append(_avatar_uri(preview_b64))
                return _child(
                    set_name,
                    "Telegram Sticker Set",
                    title=set_name,
                    short_name=set_name,
                    kind="custom emoji",
                    channel=_display_name(channel),
                    link=link,
                    base64=(_avatar_uri(preview_b64) if preview_b64 else None),
                    evidence=evidence,
                )

            children = (
                list(
                    await asyncio.gather(*(_emoji_child(item) for item in sets.items()))
                )
                if sets
                else []
            )
            return TransformResult(children=children)

        sticker_sets: dict[str, object] = {}
        async for message in client.iter_messages(channel, limit=_scan_limit(modules)):
            media_document = _read_document(message, "sticker", allow_message_attr=True)
            sticker = getattr(message, "sticker", None)
            candidates = [sticker, media_document]
            for candidate in candidates:
                set_name = _sticker_set_name(candidate, custom=False)
                if set_name and set_name not in sticker_sets:
                    sticker_sets[set_name] = candidate
        sem = asyncio.Semaphore(_concurrency(modules))

        async def _sticker_child(item):
            set_name, sticker = item
            async with sem:
                preview_b64 = None
                if sticker is not None:
                    preview_b64 = await custom_emoji_preview_b64(client, sticker)
                if not preview_b64:
                    preview_b64 = await sticker_set_preview_b64(client, set_name)
            link = f"https://t.me/addstickers/{set_name}"
            evidence = [link]
            if preview_b64:
                evidence.append(_avatar_uri(preview_b64))
            return _child(
                set_name,
                "Telegram Sticker Set",
                title=set_name,
                short_name=set_name,
                kind="sticker",
                channel=_display_name(channel),
                link=link,
                base64=(_avatar_uri(preview_b64) if preview_b64 else None),
                evidence=evidence,
            )

        children = (
            list(
                await asyncio.gather(
                    *(_sticker_child(item) for item in sticker_sets.items())
                )
            )
            if sticker_sets
            else []
        )
        return TransformResult(children=children)
    except Exception as exc:  # noqa: BLE001
        label = "Custom emoji" if custom_emoji else "Sticker set"
        return _error(f"{label} scan", exc)


async def _collect_custom_emoji_documents(client, emoji_ids: list[int]):
    documents = []
    batch_size = 150
    for index in range(0, len(emoji_ids), batch_size):
        batch = emoji_ids[index : index + batch_size]
        try:
            documents.extend(await _fetch_custom_emoji_documents(client, batch))
        except Exception:  # noqa: BLE001 - skip failed batches
            continue
    return documents


async def _message_gaps(value, modules):
    try:
        client = await _connect(modules)
        channel = await _resolve(client, value)
        ids = sorted(
            {
                int(message.id)
                async for message in client.iter_messages(
                    channel, limit=_scan_limit(modules)
                )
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
    except Exception as exc:  # noqa: BLE001
        return _error("Message ID gap scan", exc)


async def _group_admins(value, modules):
    try:
        client = await _connect(modules)
        group = await _resolve(client, value)
        children = []
        is_basic_chat = isinstance(group, TLChat)
        participant_filter = None if is_basic_chat else ChannelParticipantsAdmins()
        if participant_filter is None:
            participants = client.iter_participants(group)
        else:
            participants = client.iter_participants(group, filter=participant_filter)
        selected_users = []
        async for user in participants:
            selected = getattr(user, "user", user)
            if is_basic_chat:
                participant = getattr(selected, "participant", None)
                if participant is not None and not isinstance(
                    participant,
                    (ChatParticipantAdmin, ChatParticipantCreator),
                ):
                    continue
            selected_users.append(selected)
        sem = asyncio.Semaphore(_concurrency(modules))

        async def _admin_child(selected):
            async with sem:
                return await _profile_child(
                    client,
                    selected,
                    extra_fields={"group": _display_name(group)},
                )

        if selected_users:
            children = list(
                await asyncio.gather(*(_admin_child(user) for user in selected_users))
            )
        return TransformResult(children=children)
    except Exception as exc:  # noqa: BLE001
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
        user = await _get_user(client, target)
        if user is None:
            return TransformResult(content="Telegram profile not found")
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
    except Exception as exc:  # noqa: BLE001
        return _error("Public profile lookup", exc)


PROFILE_GIFT_PAGE_SIZE = 100
PROFILE_GIFT_MAX_PAGES = 100


def _profile_gift_user_id(peer):
    if peer is None:
        return None
    value = getattr(peer, "user_id", None)
    if value is None and isinstance(peer, int) and peer > 0:
        value = peer
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _profile_gift_peer_text(peer):
    if peer is None:
        return None
    for kind in ("user", "channel", "chat"):
        peer_id = getattr(peer, f"{kind}_id", None)
        if peer_id is not None:
            return f"{kind}:{peer_id}"
    return str(peer) if isinstance(peer, int) else None


def _profile_gift_value(value):
    if value is None:
        return None
    if hasattr(value, "isoformat"):
        try:
            return value.isoformat()
        except Exception:  # noqa: BLE001 - handle TL date-like values
            pass
    if isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, (list, tuple, set)):
        parts = [_profile_gift_value(item) for item in value]
        return "; ".join(str(part) for part in parts if part is not None)
    amount = getattr(value, "amount", None)
    currency = getattr(value, "currency", None)
    if amount is not None and currency:
        return f"{amount} {currency}"
    return str(value)


def _profile_gift_comment(value):
    if value is None:
        return None, None
    text = getattr(value, "text", None)
    if text is None:
        text = str(value)
    entities = getattr(value, "entities", None) or []
    entity_summary = "; ".join(
        f"{type(entity).__name__} offset={getattr(entity, 'offset', '?')} "
        f"length={getattr(entity, 'length', '?')}"
        for entity in entities
    )
    return str(text).strip() or None, entity_summary or None


def _profile_gift_attributes(gift):
    summaries = []
    original_details = []
    for attribute in getattr(gift, "attributes", None) or []:
        name = getattr(attribute, "name", None)
        rarity = getattr(attribute, "rarity", None)
        rarity_name = getattr(rarity, "value", None) or (
            type(rarity).__name__ if rarity is not None else None
        )
        if type(attribute).__name__ == "StarGiftAttributeOriginalDetails":
            comment, _ = _profile_gift_comment(getattr(attribute, "message", None))
            fields = {
                "Original recipient ID": _profile_gift_user_id(
                    getattr(attribute, "recipient_id", None)
                ),
                "Original sender ID": _profile_gift_user_id(
                    getattr(attribute, "sender_id", None)
                ),
                "Original date": _profile_gift_value(getattr(attribute, "date", None)),
                "Original comment": comment,
            }
            original_details.append(_field_lines(fields))
            continue
        parts = [type(attribute).__name__.removeprefix("StarGiftAttribute")]
        if name:
            parts.append(str(name))
        if rarity_name:
            parts.append(f"rarity={rarity_name}")
        document = getattr(attribute, "document", None)
        document_id = getattr(document, "id", None)
        if document_id is not None:
            parts.append(f"document_id={document_id}")
        for field in (
            "backdrop_id",
            "center_color",
            "edge_color",
            "pattern_color",
            "text_color",
        ):
            value = getattr(attribute, field, None)
            if value is not None:
                parts.append(f"{field}={value}")
        summaries.append(" / ".join(parts))
    return "; ".join(summaries) or None, original_details


def _profile_gift_metadata(saved_gift, sender=None):
    gift = getattr(saved_gift, "gift", None)
    unique = hasattr(gift, "slug") and hasattr(gift, "num")
    comment, comment_entities = _profile_gift_comment(
        getattr(saved_gift, "message", None)
    )
    sender_hidden = bool(getattr(saved_gift, "name_hidden", False))
    sender_id = (
        None
        if sender_hidden
        else _profile_gift_user_id(getattr(saved_gift, "from_id", None))
    )
    sender_username = _entity_username(sender) if sender is not None else None
    sender_name = _display_name(sender) if sender is not None else None
    gift_id = getattr(gift, "id", None)
    gift_title = getattr(gift, "title", None)
    sticker = getattr(gift, "sticker", None)
    sticker_alt = None
    for attribute in getattr(sticker, "attributes", None) or []:
        sticker_alt = getattr(attribute, "alt", None)
        if sticker_alt:
            break
    if not gift_title:
        gift_title = sticker_alt
    gift_title = gift_title or (f"Star Gift {gift_id}" if gift_id else "Star Gift")
    gift_number = getattr(saved_gift, "gift_num", None) or getattr(gift, "num", None)
    title = (
        f"{gift_title} #{gift_number}" if gift_number is not None else str(gift_title)
    )

    fields = {
        "Gift kind": "Unique Star Gift" if unique else "Star Gift",
        "Gift ID": gift_id,
        "Gift title": gift_title,
        "Gift slug": getattr(gift, "slug", None),
        "Gift number": gift_number,
        "Sticker alt": sticker_alt,
        "Sticker document ID": getattr(sticker, "id", None),
        "Released by": _profile_gift_peer_text(getattr(gift, "released_by", None)),
        "Comment": comment,
        "Comment entities": comment_entities,
        "Sender ID": sender_id,
        "Sender username": f"@{sender_username}" if sender_username else None,
        "Sender name": sender_name,
        "Sender hidden": sender_hidden,
        "Gift date": _profile_gift_value(getattr(saved_gift, "date", None)),
        "Message ID": getattr(saved_gift, "msg_id", None),
        "Saved gift ID": getattr(saved_gift, "saved_id", None),
        "Refunded": getattr(saved_gift, "refunded", None),
        "Unsaved": getattr(saved_gift, "unsaved", None),
        "Can upgrade": getattr(saved_gift, "can_upgrade", None),
        "Pinned to profile": getattr(saved_gift, "pinned_to_top", None),
        "Separate upgrade": getattr(saved_gift, "upgrade_separate", None),
        "Conversion value (stars)": _profile_gift_value(
            getattr(saved_gift, "convert_stars", None)
            or getattr(gift, "convert_stars", None)
        ),
        "Upgrade cost (stars)": _profile_gift_value(
            getattr(saved_gift, "upgrade_stars", None)
            or getattr(gift, "upgrade_stars", None)
        ),
        "Transfer cost (stars)": _profile_gift_value(
            getattr(saved_gift, "transfer_stars", None)
        ),
        "Export available at": _profile_gift_value(
            getattr(saved_gift, "can_export_at", None)
        ),
        "Transfer available at": _profile_gift_value(
            getattr(saved_gift, "can_transfer_at", None)
        ),
        "Resale available at": _profile_gift_value(
            getattr(saved_gift, "can_resell_at", None)
        ),
        "Craft available at": _profile_gift_value(
            getattr(saved_gift, "can_craft_at", None)
        ),
        "Drop original details cost (stars)": _profile_gift_value(
            getattr(saved_gift, "drop_original_details_stars", None)
        ),
        "Collections": _profile_gift_value(getattr(saved_gift, "collection_id", None)),
    }

    if gift is not None:
        field_map = (
            ("Gift price (stars)", "stars"),
            ("Limited", "limited"),
            ("Sold out", "sold_out"),
            ("Birthday gift", "birthday"),
            ("Premium required", "require_premium"),
            ("Limited per user", "limited_per_user"),
            ("Availability remaining", "availability_remains"),
            ("Availability total", "availability_total"),
            ("Resale availability", "availability_resale"),
            ("First sale date", "first_sale_date"),
            ("Last sale date", "last_sale_date"),
            ("Minimum resale price (stars)", "resell_min_stars"),
            ("Per-user total", "per_user_total"),
            ("Per-user remaining", "per_user_remains"),
            ("Locked until", "locked_until_date"),
            ("Auction slug", "auction_slug"),
            ("Gifts per round", "gifts_per_round"),
            ("Auction start", "auction_start_date"),
            ("Upgrade variants", "upgrade_variants"),
            ("Unique gift base ID", "gift_id"),
            ("Issued number", "num"),
            ("Issued total", "availability_issued"),
            ("Resale TON only", "resale_ton_only"),
            ("Theme available", "theme_available"),
            ("Burned", "burned"),
            ("Crafted", "crafted"),
            ("Owner name", "owner_name"),
            ("Owner address", "owner_address"),
            ("Gift address", "gift_address"),
            ("Resale amount", "resell_amount"),
            ("Value amount", "value_amount"),
            ("Value currency", "value_currency"),
            ("Value USD amount", "value_usd_amount"),
            ("Minimum offer (stars)", "offer_min_stars"),
            ("Craft chance (permille)", "craft_chance_permille"),
        )
        for label, attr_name in field_map:
            value = _profile_gift_value(getattr(gift, attr_name, None))
            if value is not None:
                fields[label] = value
        attributes, original_details = _profile_gift_attributes(gift)
        if attributes:
            fields["Gift attributes"] = attributes
        if original_details:
            fields["Original gift details"] = " | ".join(original_details)

    evidence = []
    slug = getattr(gift, "slug", None)
    if unique and slug:
        evidence.append(f"https://t.me/nft/{slug}")
    return title, fields, evidence, sender_id, sender_username


async def _profile_gifts(value, modules):
    try:
        client = await _connect(modules)
        profile = await _resolve(client, value)
        offset = ""
        seen_offsets = set()
        seen_gifts = set()
        gifts = []
        users = {}
        total_count = None
        truncated = False

        for _page_index in range(PROFILE_GIFT_MAX_PAGES):
            response = await _invoke_request(
                client,
                functions.payments.GetSavedStarGiftsRequest(
                    profile, offset, PROFILE_GIFT_PAGE_SIZE
                ),
                fallback_name="get_saved_star_gifts",
                fallback_args=(profile, offset, PROFILE_GIFT_PAGE_SIZE),
            )
            if total_count is None:
                total_count = getattr(response, "count", None)
            for user in getattr(response, "users", None) or []:
                user_id = getattr(user, "id", None)
                if user_id is not None:
                    users[int(user_id)] = user
            for saved_gift in getattr(response, "gifts", None) or []:
                sender_id = _profile_gift_user_id(getattr(saved_gift, "from_id", None))
                if getattr(saved_gift, "name_hidden", False):
                    sender_id = None
                gift = getattr(saved_gift, "gift", None)
                key = getattr(saved_gift, "saved_id", None) or getattr(
                    saved_gift, "msg_id", None
                )
                if key is None:
                    key = (
                        getattr(gift, "id", None),
                        getattr(gift, "num", None),
                        getattr(saved_gift, "gift_num", None),
                        _profile_gift_value(getattr(saved_gift, "date", None)),
                        sender_id,
                    )
                if key in seen_gifts:
                    continue
                seen_gifts.add(key)
                gifts.append((saved_gift, sender_id))

            next_offset = getattr(response, "next_offset", None)
            if not next_offset or next_offset in seen_offsets:
                break
            if not getattr(response, "gifts", None):
                break
            seen_offsets.add(next_offset)
            offset = next_offset
        else:
            truncated = bool(offset)

        donor_counts = {}
        for _saved_gift, sender_id in gifts:
            if sender_id is not None:
                donor_counts[sender_id] = donor_counts.get(sender_id, 0) + 1
        donor_ids = set(donor_counts)
        donors = {user_id: users[user_id] for user_id in donor_ids if user_id in users}
        missing_donor_ids = donor_ids.difference(donors)
        sender_semaphore = asyncio.Semaphore(_concurrency(modules))

        async def _resolve_donor(user_id):
            async with sender_semaphore:
                try:
                    return user_id, await _get_user(client, user_id)
                except Exception:  # noqa: BLE001 - gift nodes still include the id
                    return user_id, None

        if missing_donor_ids:
            resolved_donors = await asyncio.gather(
                *(_resolve_donor(user_id) for user_id in missing_donor_ids)
            )
            donors.update(
                (user_id, sender)
                for user_id, sender in resolved_donors
                if sender is not None
            )

        gift_children = []
        recipient_name = _display_name(profile)
        for saved_gift, sender_id in gifts:
            hidden = bool(getattr(saved_gift, "name_hidden", False))
            sender = donors.get(sender_id) if sender_id is not None else None
            title, fields, evidence, metadata_sender_id, sender_username = (
                _profile_gift_metadata(saved_gift, sender)
            )
            if metadata_sender_id is not None and sender_username:
                fields["Sender profile"] = f"@{sender_username}"
            elif metadata_sender_id is not None:
                fields["Sender profile ID"] = metadata_sender_id
            elif hidden:
                fields["Sender visibility"] = "hidden by sender"
            gift_node = _child(title, "Telegram Gift", **fields, evidence=evidence)
            if sender is not None:
                username = _entity_username(sender)
                link = _entity_link(sender)
                gift_node.children.append(
                    _child(
                        _display_name(sender),
                        "Telegram Profile",
                        id=sender_id,
                        username=f"@{username}" if username else None,
                        gifts_sent_to_profile=donor_counts.get(sender_id, 0),
                        gifted_to=recipient_name,
                        link=link,
                        evidence=[link] if link else [],
                        relationship="gifted_by",
                    )
                )
            gift_children.append(gift_node)

        if not gift_children:
            return TransformResult(
                content="No gifts are visible on this Telegram profile"
            )
        details = [f"Found {len(gift_children)} visible gifts on {recipient_name}"]
        if total_count is not None:
            details.append(f"Telegram reports {total_count} gifts")
        if donors:
            details.append(f"Resolved {len(donors)} visible sender accounts")
        if truncated:
            details.append(
                f"Stopped after {PROFILE_GIFT_MAX_PAGES} pages; some gifts may remain"
            )
        return TransformResult(children=gift_children, content=". ".join(details))
    except Exception as exc:  # noqa: BLE001
        return _error("Profile gift lookup", exc)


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
        username = _entity_username(entity)
        link = f"https://t.me/{username}" if username else None
        evidence = await _avatar_evidence(client, entity, [link] if link else [])
        fields = {
            "id": getattr(entity, "id", None),
            "title": getattr(entity, "title", None),
            "username": username,
            "link": link,
            "members": getattr(entity, "participants_count", None)
            or getattr(entity, "members_count", None),
            "bot": getattr(entity, "bot", None),
            "verified": getattr(entity, "verified", None),
        }
        return TransformResult(
            children=[
                _child(
                    _display_name(entity),
                    entity_type,
                    **fields,
                    evidence=evidence,
                )
            ]
        )
    except Exception as exc:  # noqa: BLE001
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


async def transform_forwarded_channels(value, modules):
    return await _forwarded_channels(value, modules)


async def transform_forwarded_groups(value, modules):
    return await _forwarded_groups(value, modules)


async def transform_forwarded_users(value, modules):
    return await _transform_forwarded_users(value, modules)


async def transform_photos(value, modules):
    return await _media(value, modules, "photo")


async def transform_videos(value, modules):
    return await _media(value, modules, "video")


async def transform_circles(value, modules):
    return await _media(value, modules, "circle")


async def transform_raw_photos(value, modules):
    return await _media(value, modules, "raw_photo")


async def transform_compressed_images(value, modules):
    return await _compressed_images(value, modules)


async def transform_sticker_sets(value, modules):
    return await _sticker_sets(value, modules)


async def transform_emoji_sets(value, modules):
    return await _sticker_sets(value, modules, custom_emoji=True)


async def transform_message_gaps(value, modules):
    return await _message_gaps(value, modules)


async def transform_group_admins(value, modules):
    return await _group_admins(value, modules)


async def transform_group_participants(value, modules):
    try:
        client = await _connect(modules)
        group = await _resolve(client, value)
        participants = {}
        async for message in client.iter_messages(group, limit=_scan_limit(modules)):
            sender = getattr(message, "sender", None)
            sender_id = getattr(message, "sender_id", None)
            if sender is None and sender_id is not None:
                try:
                    sender = await _get_user(client, sender_id)
                except Exception:  # noqa: BLE001 - skip unresolved senders
                    sender = None
            if sender is None or getattr(sender, "id", None) is None:
                continue
            if not (hasattr(sender, "first_name") or hasattr(sender, "bot")):
                continue
            user_id = int(sender.id)
            entry = participants.setdefault(
                user_id,
                {"user": sender, "messages": 0, "last_message_id": None},
            )
            entry["messages"] += 1
            if entry["last_message_id"] is None:
                entry["last_message_id"] = getattr(message, "id", None)

        sem = asyncio.Semaphore(_concurrency(modules))

        async def _participant_child(entry):
            async with sem:
                return await _profile_child(
                    client,
                    entry["user"],
                    extra_fields={
                        "group": _display_name(group),
                        "messages_in_sample": entry["messages"],
                        "last_message_id": entry["last_message_id"],
                    },
                )

        ordered = sorted(
            participants.values(),
            key=lambda entry: (-entry["messages"], str(_display_name(entry["user"]))),
        )
        children = (
            list(
                await asyncio.gather(*(_participant_child(entry) for entry in ordered))
            )
            if ordered
            else []
        )
        return TransformResult(
            children=children,
            content=(
                "No visible user participants in the scanned group messages"
                if not children
                else (
                    f"Participants found in up to {_scan_limit(modules)} "
                    "recent messages"
                )
            ),
        )
    except Exception as exc:  # noqa: BLE001
        return _error("Group participant lookup", exc)


async def transform_profile_details(value, modules):
    return await _profile_details(value, modules)


async def transform_profile_gifts(value, modules):
    return await _profile_gifts(value, modules)


async def transform_public_entity(value, modules):
    return await _public_entity(value, modules)


async def transform_deleted_posts(value, modules):
    return await _transform_deleted_posts(value, modules)


async def transform_bot_referral_profile(value, modules):
    return await _transform_bot_referral_profile(value, modules)


async def transform_compressed_image_os(value, modules):
    return await _transform_compressed_image_os(value, modules)


async def transform_phone_to_profile(value, modules):
    return await _transform_phone_to_profile(value, modules)


async def transform_profile_to_group(value, modules):
    return await _transform_profile_to_group(value, modules)


async def transform_profile_to_ip(value, modules):
    return await _transform_profile_to_ip(value, modules)


async def transform_sticker_set_owner(value, modules):
    return await _transform_sticker_set_owner(value, modules)


__all__ = [
    "transform_authors",
    "transform_bot_referral_profile",
    "transform_bot_referrals",
    "transform_circles",
    "transform_compressed_image_os",
    "transform_compressed_images",
    "transform_deleted_posts",
    "transform_emoji_sets",
    "transform_forward_sources",
    "transform_forwarded_channels",
    "transform_forwarded_groups",
    "transform_forwarded_users",
    "transform_group_admins",
    "transform_group_participants",
    "transform_linked_group",
    "transform_message_gaps",
    "transform_phone_to_profile",
    "transform_photos",
    "transform_profile_details",
    "transform_profile_gifts",
    "transform_profile_to_group",
    "transform_profile_to_ip",
    "transform_public_entity",
    "transform_raw_photos",
    "transform_similar_channels",
    "transform_sticker_set_owner",
    "transform_sticker_sets",
    "transform_videos",
]
