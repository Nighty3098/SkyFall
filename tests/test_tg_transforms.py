"""Offline tests for the ported Telegram graph transforms."""

import asyncio
import base64
import json
import logging
import unittest
from types import SimpleNamespace
from unittest import mock

from telethon.tl import functions
from telethon.tl.types import (
    Chat as TLChat,
)
from telethon.tl.types import (
    ChatParticipant,
    ChatParticipantAdmin,
    ChatParticipantCreator,
    DocumentAttributeAnimated,
    DocumentAttributeCustomEmoji,
    DocumentAttributeFilename,
    DocumentAttributeSticker,
    DocumentAttributeVideo,
    InputStickerSetShortName,
    InputStickerSetThumb,
    MessageEntityCustomEmoji,
    MessageEntityTextUrl,
    PeerChannel,
    PeerUser,
    StickerSet,
)

from src.controllers.graph_transform_controller import GraphTransformController
from src.libs.graph_lib import ENTITY_NAMES
from src.modules import tg_transforms as tg
from src.transforms import telegram_handlers as th
from src.transforms.builtin import build_builtin_registry
from src.transforms.helpers import _transform_input
from src.transforms.models import TransformDef

IOS_HEADER = bytes.fromhex("FFD8FFE000104A46494600010100000100010000FFDB004300090607")
PNG_BYTES = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01"
    b"\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde"
)


class FakeEngine:
    def __init__(self, client):
        self.client = client

    async def get_client(self):
        return self.client


class ChannelFake:
    def __init__(self, channel, messages=(), entities=None, media_bytes=None):
        self.channel = channel
        self.messages = list(messages)
        self.entities = dict(entities or {})
        self.media_bytes = media_bytes
        self.resolved = []
        self.downloads = []

    async def get_entity(self, identifier):
        self.resolved.append(identifier)
        if identifier is self.channel:
            return self.channel
        key = identifier
        if isinstance(identifier, PeerChannel):
            key = identifier.channel_id
        elif isinstance(identifier, PeerUser):
            key = identifier.user_id
        if key in self.entities:
            value = self.entities[key]
            if isinstance(value, Exception):
                raise value
            return value
        if identifier == self.channel.id or identifier == getattr(
            self.channel, "username", None
        ):
            return self.channel
        return None

    async def iter_messages(self, entity, limit=500, **kwargs):
        for message in self.messages:
            yield message

    async def download_media(self, target, **kwargs):
        self.downloads.append((target, kwargs))
        return self.media_bytes


class EmojiChannelClient(ChannelFake):
    def __init__(self, *args, documents, **kwargs):
        super().__init__(*args, **kwargs)
        self.documents = documents
        self.requests = []

    async def __call__(self, request):
        self.requests.append(request)
        return self.documents


class StickerClient:
    def __init__(self, response=None, users=None, inline_results=None):
        self.response = response
        self.users = dict(users or {})
        self.inline_results = list(inline_results or [])
        self.requests = []
        self.entity_calls = []
        self.inline_calls = []

    async def __call__(self, request):
        self.requests.append(request)
        return self.response

    async def get_entity(self, identifier):
        self.entity_calls.append(identifier)
        value = self.users.get(identifier)
        if isinstance(value, Exception):
            raise value
        return value

    async def inline_query(self, bot, query):
        self.inline_calls.append((bot, query))
        return self.inline_results


class StickerPreviewClient:
    def __init__(self, response, file_bytes=None, media_bytes=None):
        self.response = response
        self.file_bytes = file_bytes
        self.media_bytes = media_bytes
        self.requests = []
        self.file_downloads = []
        self.media_downloads = []

    async def __call__(self, request):
        self.requests.append(request)
        return self.response

    async def download_file(self, target, **kwargs):
        self.file_downloads.append((target, kwargs))
        return self.file_bytes

    async def download_media(self, target, **kwargs):
        self.media_downloads.append((target, kwargs))
        return self.media_bytes


class PhoneClient:
    def __init__(self, users, fail_delete=False):
        self.users = list(users)
        self.fail_delete = fail_delete
        self.requests = []

    async def __call__(self, request):
        self.requests.append(request)
        if isinstance(request, functions.contacts.ImportContactsRequest):
            return SimpleNamespace(users=list(self.users))
        if isinstance(request, functions.contacts.DeleteContactsRequest):
            if self.fail_delete:
                raise RuntimeError("cleanup failed")
            return True
        raise AssertionError(f"unexpected request {type(request).__name__}")


class FallbackPhoneClient:
    def __init__(self, user):
        self.user = user
        self.imported = []
        self.deleted = []

    async def import_contacts(self, contacts):
        self.imported.append(contacts)
        return SimpleNamespace(users=[self.user])

    async def delete_contacts(self, user_ids):
        self.deleted.append(user_ids)


class GroupClient:
    def __init__(self, chats=None, inline_results=None, dialog_messages=None):
        self.chats = dict(chats or {})
        self.inline_results = list(inline_results or [])
        self.dialog_messages = list(dialog_messages or [])
        self.resolved = []
        self.inline_calls = []
        self.sent = []

    async def get_entity(self, identifier):
        self.resolved.append(identifier)
        value = self.chats.get(identifier)
        if isinstance(value, Exception):
            raise value
        return value

    async def inline_query(self, bot, query):
        self.inline_calls.append((bot, query))
        return self.inline_results

    async def send_message(self, bot, text):
        self.sent.append((bot, text))
        return SimpleNamespace(id=1)

    async def iter_messages(self, bot, limit=5):
        for message in self.dialog_messages:
            yield message


class FakeConfig:
    def __init__(self, timeout=None):
        self.timeout = timeout


class FakeCalls:
    instances = []
    payload = None

    def __init__(self, client):
        self.client = client
        self.started = False
        self.played = []
        self.left = []
        self.executor = SimpleNamespace(
            shutdown=lambda **kwargs: self.shutdown_kwargs.append(kwargs)
        )
        self.shutdown_kwargs = []
        FakeCalls.instances.append(self)

    async def start(self):
        self.started = True

    async def play(self, peer_id, config=None):
        self.played.append((peer_id, config))
        if FakeCalls.payload is not None:
            logging.getLogger("ntgcalls").debug(
                "processSignalingData: " + json.dumps(FakeCalls.payload)
            )

    async def leave_call(self, peer_id):
        self.left.append(peer_id)


class ReferralParsingTests(unittest.TestCase):
    def test_extract_profile_id_from_referral_formats(self):
        cases = {
            "https://t.me/example_bot?start=invite_12345678": 12345678,
            "https://t.me/example_bot?start=12345678": 12345678,
            "https://t.me/example_bot?start=ref_987654321": 987654321,
            "https://t.me/example_bot?start=user_555666777": 555666777,
            "https://t.me/example_bot?start=id888999000": 888999000,
            "https://t.me/example_bot?start=c_111222333": 111222333,
            "https://t.me/example_bot/app?startapp=invite_12345678": 12345678,
            "tg://resolve?domain=example_bot&start=invite_12345678": (12345678),
            "invite-12345678": 12345678,
            "12345678": 12345678,
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(tg.extract_profile_id_from_referral(raw), expected)

    def test_extract_profile_id_from_referral_rejects_non_ids(self):
        for raw in (
            None,
            "",
            "https://t.me/example_bot?start=non_numeric_promo",
            "https://t.me/example_bot?start=promo_code",
            "https://t.me/example_bot?start=123",
        ):
            with self.subTest(raw=raw):
                self.assertIsNone(tg.extract_profile_id_from_referral(raw))

    def test_extract_profile_id_reads_content_fields_first(self):
        content = (
            "ID: 98765\nSource Referral: https://t.me/example_bot?start=invite_12345678"
        )
        self.assertEqual(tg.extract_profile_id_from_referral(content), 12345678)
        self.assertEqual(
            tg.extract_profile_id_from_referral(
                "source_referral: https://t.me/example_bot?start=12345678"
            ),
            12345678,
        )

    def test_extract_text_slice_handles_utf16_offsets(self):
        text = "\U0001f600 Launch the bot"
        self.assertEqual(tg.extract_text_slice(text, 3, 14), "Launch the bot")
        self.assertIsNone(tg.extract_text_slice("", 0, 5))
        self.assertIsNone(tg.extract_text_slice(None, 0, 5))
        self.assertIsNone(tg.extract_text_slice("test", -1, 2))
        self.assertIsNone(tg.extract_text_slice("test", 0, 0))

    def test_parse_bot_referral_canonicalizes_urls(self):
        match = tg.parse_bot_referral("https://t.me/example_bot?start=campaign_42")
        self.assertIsNotNone(match)
        self.assertEqual(match.url, "https://t.me/example_bot?start=campaign_42")
        self.assertEqual(match.bot_username, "example_bot")
        self.assertEqual(match.referral_param, "start")
        self.assertEqual(match.referral_code, "campaign_42")

        tg_match = tg.parse_bot_referral(
            "tg://resolve?domain=example_bot&start=ref_777"
        )
        self.assertIsNotNone(tg_match)
        self.assertEqual(tg_match.url, "https://t.me/example_bot?start=ref_777")

        app_match = tg.parse_bot_referral("t.me/example_bot/app?startapp=invite_99")
        self.assertIsNotNone(app_match)
        self.assertEqual(
            app_match.url,
            "https://t.me/example_bot/app?startapp=invite_99",
        )

        for raw in (
            None,
            "",
            "https://example.com/?start=x",
            "https://t.me/example_bot",
            "https://t.me/c/12345/2?start=x",
            "https://t.me/+invite?start=x",
        ):
            with self.subTest(raw=raw):
                self.assertIsNone(tg.parse_bot_referral(raw))

    def test_channel_referrals_reject_code_param_but_profile_lookup_accepts_it(self):
        raw = "https://t.me/example_bot?code=12345678"
        self.assertIsNone(tg.parse_bot_referral(raw))
        self.assertEqual(tg.extract_profile_id_from_referral(raw), 12345678)
        self.assertEqual(
            tg.extract_profile_id_from_referral(
                "https://t.me/example_bot?start=c_12345678"
            ),
            12345678,
        )

    def test_extract_username_from_text_handles_symbols_and_labels(self):
        self.assertEqual(
            tg.extract_username_from_text("👦🏻\u2063👦 @alice_123"), "alice_123"
        )
        self.assertEqual(
            tg.extract_username_from_text("Username: bob_user"), "bob_user"
        )
        self.assertEqual(
            tg.extract_username_from_text("see t.me/carol_user"),
            "carol_user",
        )
        self.assertIsNone(tg.extract_username_from_text("👤 user"))

    def test_extract_referrals_from_message_buttons_and_entities(self):
        url = "https://t.me/example_bot?start=promo_42"
        message = SimpleNamespace(
            reply_markup=SimpleNamespace(
                rows=[
                    SimpleNamespace(
                        buttons=[
                            SimpleNamespace(
                                url=url,
                                text="Open bot",
                                web_app=SimpleNamespace(
                                    url="https://t.me/web_bot?start=app_55"
                                ),
                            )
                        ]
                    )
                ]
            ),
            raw_text="\U0001f600 JOIN",
            entities=[
                MessageEntityTextUrl(offset=3, length=4, url=url),
            ],
            web_preview=None,
        )

        found = tg.extract_referrals_from_message(message, "news")

        self.assertEqual(len(found), 2)
        self.assertEqual(found[0].match.url, url)
        self.assertEqual(found[0].button_text, "Open bot")
        self.assertEqual(found[0].link_text, "JOIN")
        self.assertEqual(found[1].match.url, "https://t.me/web_bot?start=app_55")
        self.assertEqual(found[1].button_text, "Open bot")
        self.assertIsNone(found[1].link_text)

    def test_collect_bot_referrals_aggregates_mentions(self):
        url = "https://t.me/example_bot?start=campaign_42"
        messages = [
            SimpleNamespace(
                id=5,
                raw_text=url,
                entities=[],
                reply_markup=None,
                web_preview=None,
                fwd_from=None,
            ),
            SimpleNamespace(
                id=10,
                raw_text="See button",
                entities=[],
                reply_markup=SimpleNamespace(
                    rows=[
                        SimpleNamespace(
                            buttons=[
                                SimpleNamespace(
                                    url=url,
                                    text="Join",
                                    web_app=None,
                                )
                            ]
                        )
                    ]
                ),
                web_preview=None,
                fwd_from=SimpleNamespace(from_name="Source"),
            ),
            SimpleNamespace(
                id=8,
                raw_text=url,
                entities=[],
                reply_markup=SimpleNamespace(
                    rows=[
                        SimpleNamespace(
                            buttons=[
                                SimpleNamespace(
                                    url=url,
                                    text="Join",
                                    web_app=None,
                                )
                            ]
                        )
                    ]
                ),
                web_preview=SimpleNamespace(url=url, title="Campaign page"),
                fwd_from=None,
            ),
        ]
        channel = SimpleNamespace(id=1001, title="News", username="news")
        client = ChannelFake(channel, messages)

        items = asyncio.run(tg.collect_bot_referrals(client, "news", limit=100))

        self.assertEqual(len(items), 1)
        item = items[0]
        self.assertEqual(item.url, url)
        self.assertEqual(item.bot_username, "example_bot")
        self.assertEqual(item.referral_param, "start")
        self.assertEqual(item.referral_code, "campaign_42")
        self.assertEqual(item.first_post_id, 5)
        self.assertEqual(item.last_post_id, 10)
        self.assertEqual(item.mention_count, 3)
        self.assertEqual(
            item.post_urls,
            [
                "https://t.me/news/5",
                "https://t.me/news/10",
                "https://t.me/news/8",
            ],
        )
        self.assertEqual(item.button_texts, ["Join"])
        self.assertEqual(item.link_texts, ["Campaign page"])
        self.assertFalse(item.is_forwarded)

    def test_collect_bot_referrals_marks_non_anonymous_forwards(self):
        url = "https://t.me/example_bot?start=campaign_42"
        messages = [
            SimpleNamespace(
                id=5,
                raw_text=url,
                entities=[],
                reply_markup=None,
                fwd_from=SimpleNamespace(from_id=PeerChannel(99)),
            ),
        ]
        client = ChannelFake(
            SimpleNamespace(id=1001, title="News", username="news"),
            messages,
        )
        items = asyncio.run(tg.collect_bot_referrals(client, "news", limit=100))
        self.assertEqual(len(items), 1)
        self.assertTrue(items[0].is_forwarded)


class BotReferralProfileTests(unittest.TestCase):
    def test_resolves_direct_user_and_reports_fields(self):
        user = SimpleNamespace(
            id=12345678,
            username="sample_owner",
            first_name="Sample",
            last_name="Owner",
            bot=False,
        )
        client = StickerClient(users={12345678: user})
        url = "https://t.me/example_bot?start=invite_12345678"

        result = asyncio.run(
            tg.transform_bot_referral_profile(url, {"tg_osint": FakeEngine(client)})
        )

        self.assertEqual(len(result.children), 1)
        child = result.children[0]
        self.assertEqual(child.title, "Sample Owner")
        self.assertEqual(child.entity_type, "Telegram Profile")
        self.assertIn("ID: 12345678", child.content)
        self.assertIn("Username: @sample_owner", child.content)
        self.assertIn("Name: Sample Owner", child.content)
        self.assertIn("Extracted ID: 12345678", child.content)
        self.assertIn(f"Source Referral: {url}", child.content)
        self.assertIn("https://t.me/sample_owner", child.evidence)
        self.assertTrue(
            any(ev.startswith("data:image/png;base64,") for ev in child.evidence)
        )
        self.assertEqual(client.entity_calls, [12345678])

    def test_falls_back_to_minimal_profile(self):
        client = StickerClient()
        result = asyncio.run(
            tg.transform_bot_referral_profile(
                "https://t.me/example_bot?start=12345678",
                {"tg_osint": FakeEngine(client)},
            )
        )

        child = result.children[0]
        self.assertEqual(child.title, "User #12345678")
        self.assertEqual(child.entity_type, "Telegram Profile")
        self.assertIn("Name: User #12345678", child.content)
        self.assertIn("Extracted ID: 12345678", child.content)
        self.assertFalse(any(ev.startswith("https://") for ev in child.evidence))

    def test_inline_lookup_bot_resolves_username(self):
        user = SimpleNamespace(
            id=777,
            username="found_owner",
            first_name="Found",
            last_name="Owner",
            bot=False,
        )
        client = StickerClient(
            users={"found_owner": user},
            inline_results=[
                SimpleNamespace(
                    send_message=SimpleNamespace(message="Owner @found_owner"),
                    description="",
                    title="",
                )
            ],
        )
        modules = {
            "tg_osint": FakeEngine(client),
            "settings": SimpleNamespace(user_lookup_bot="usinfobot"),
        }

        result = asyncio.run(
            tg.transform_bot_referral_profile(
                "https://t.me/example_bot?start=12345678", modules
            )
        )

        child = result.children[0]
        self.assertEqual(child.title, "Found Owner")
        self.assertIn("Username: @found_owner", child.content)
        self.assertEqual(client.inline_calls, [("usinfobot", "12345678")])

    def test_invalid_or_empty_referral_returns_messages(self):
        result = asyncio.run(
            tg.transform_bot_referral_profile(
                "https://t.me/example_bot?start=non_numeric_promo", {}
            )
        )
        self.assertFalse(result.children)
        self.assertIn("No profile ID could be extracted", result.content)

        empty = asyncio.run(tg.transform_bot_referral_profile("   ", {}))
        self.assertFalse(empty.children)
        self.assertEqual(empty.content, "No URL or referral code specified")

    def test_default_lookup_bot_and_deleted_user_fallbacks(self):
        deleted = SimpleNamespace(
            id=12345678,
            username="deleted_user",
            first_name="Deleted",
            last_name=None,
            bot=False,
            deleted=True,
        )
        client = StickerClient(users={12345678: deleted})
        result = asyncio.run(
            tg.transform_bot_referral_profile(
                "https://t.me/example_bot?start=12345678",
                {"tg_osint": FakeEngine(client)},
            )
        )
        self.assertEqual(client.inline_calls, [("usinfobot", "12345678")])
        self.assertEqual(result.children[0].title, "User #12345678")

        resolved = SimpleNamespace(
            id=12345678,
            username="dialog_user",
            first_name="Dialog",
            last_name="User",
            bot=False,
        )
        dialog_client = GroupClient(
            chats={"dialog_user": resolved},
            dialog_messages=[
                SimpleNamespace(
                    id=2,
                    outgoing=False,
                    message="Username: @dialog_user",
                    entities=[],
                )
            ],
        )

        async def no_sleep(delay):
            return None

        with mock.patch("src.modules.tg_transforms.asyncio.sleep", no_sleep):
            dialog_result = asyncio.run(
                tg.transform_bot_referral_profile(
                    "https://t.me/example_bot?start=12345678",
                    {"tg_osint": FakeEngine(dialog_client)},
                )
            )
        self.assertEqual([bot for bot, _ in dialog_client.inline_calls], ["usinfobot"])
        self.assertEqual(dialog_client.sent, [("usinfobot", "12345678")])
        self.assertEqual(dialog_result.children[0].title, "Dialog User")


class ChannelTransformTests(unittest.TestCase):
    def test_deleted_posts_creates_links_for_missing_ids(self):
        channel = SimpleNamespace(id=1001, title="News", username="news")
        messages = [SimpleNamespace(id=message_id) for message_id in (9, 5, 1)]
        client = ChannelFake(channel, messages)
        result = asyncio.run(
            tg.transform_deleted_posts("news", {"tg_osint": FakeEngine(client)})
        )

        self.assertEqual(
            [child.title for child in result.children],
            [f"Deleted Post #{post_id}" for post_id in (2, 3, 4, 6, 7, 8)],
        )
        first = result.children[0]
        self.assertEqual(first.entity_type, "URL")
        self.assertIn("url: https://tgstat.ru/channel/news/2", first.content)
        self.assertIn("title: Deleted Post #2", first.content)
        self.assertIn("does not prove", first.content)
        self.assertEqual(first.evidence, ["https://tgstat.ru/channel/news/2"])
        self.assertIn("does not prove", result.content)
        self.assertEqual(tg.find_missing_ids([4, 2]), [3])
        self.assertEqual(tg.find_missing_ids([4]), [])

    def test_deleted_posts_private_channel_and_no_gaps(self):
        channel = SimpleNamespace(id=10012345, title="Private", username=None)
        messages = [SimpleNamespace(id=1), SimpleNamespace(id=3)]
        client = ChannelFake(channel, messages)
        result = asyncio.run(
            tg.transform_deleted_posts(
                "https://t.me/c/12345/1",
                {"tg_osint": FakeEngine(client)},
            )
        )
        self.assertEqual(len(result.children), 1)
        self.assertIn(
            "https://tgstat.ru/channel/-10012345/2",
            result.children[0].content,
        )

        no_gap_client = ChannelFake(
            channel, [SimpleNamespace(id=3), SimpleNamespace(id=2)]
        )
        no_gap = asyncio.run(
            tg.transform_deleted_posts("news", {"tg_osint": FakeEngine(no_gap_client)})
        )
        self.assertFalse(no_gap.children)
        self.assertEqual(no_gap.content, "No message ID gaps in the scanned range")

    def test_forwarded_channels_deduplicates_and_skips_current(self):
        channel = SimpleNamespace(id=1001, title="News", username="news")
        messages = [
            SimpleNamespace(
                id=1,
                fwd_from=SimpleNamespace(from_id=PeerChannel(200)),
            ),
            SimpleNamespace(
                id=2,
                fwd_from=SimpleNamespace(from_id=PeerChannel(200)),
            ),
            SimpleNamespace(
                id=3,
                fwd_from=SimpleNamespace(from_id=PeerChannel(1001)),
            ),
            SimpleNamespace(
                id=4,
                fwd_from=SimpleNamespace(from_id=PeerUser(42)),
            ),
            SimpleNamespace(
                id=5,
                fwd_from=SimpleNamespace(
                    from_id=PeerChannel(300),
                    chat=SimpleNamespace(
                        id=300, title="Inline Source", username="inline_src"
                    ),
                ),
            ),
            SimpleNamespace(
                id=6,
                fwd_from=SimpleNamespace(from_id=PeerChannel(400)),
            ),
            SimpleNamespace(id=7),
        ]
        entities = {
            200: SimpleNamespace(id=200, title="Source Channel", username="source_chan")
        }
        client = ChannelFake(channel, messages, entities)
        result = asyncio.run(
            th.transform_forwarded_channels("news", {"tg_osint": FakeEngine(client)})
        )

        self.assertEqual(
            [child.title for child in result.children],
            ["Source Channel", "Inline Source", "Channel #400"],
        )
        source = result.children[0]
        self.assertEqual(source.entity_type, "Telegram Channel")
        self.assertIn("id: 200", source.content)
        self.assertIn("username: source_chan", source.content)
        self.assertIn("source_post_id: 1", source.content)
        self.assertIn("https://t.me/source_chan", source.evidence)
        self.assertTrue(
            any(ev.startswith("data:image/png;base64,") for ev in source.evidence)
        )
        self.assertIn("source_post_id: 5", result.children[1].content)
        self.assertIn("id: 400", result.children[2].content)
        self.assertIn("source_post_id: 6", result.children[2].content)
        self.assertEqual(result.children[2].evidence, [])

    def test_forwarded_channels_empty_result(self):
        channel = SimpleNamespace(id=1001, title="News", username="news")
        client = ChannelFake(channel, [SimpleNamespace(id=1)])
        result = asyncio.run(
            th.transform_forwarded_channels("news", {"tg_osint": FakeEngine(client)})
        )
        self.assertFalse(result.children)
        self.assertEqual(result.content, "No forwarded channels found")

    def test_authors_preserve_order_and_only_skip_other_chat_forwards(self):
        channel = SimpleNamespace(id=1001, title="News", username="news")
        messages = [
            SimpleNamespace(id=1, post_author="Zed"),
            SimpleNamespace(id=2, post_author="Amy"),
            SimpleNamespace(
                id=3,
                post_author="Other Chat",
                fwd_from=SimpleNamespace(from_id=PeerChannel(99)),
            ),
            SimpleNamespace(
                id=4,
                post_author="Hidden",
                fwd_from=SimpleNamespace(from_name="Source"),
            ),
            SimpleNamespace(
                id=5,
                post_author="Self Forward",
                fwd_from=SimpleNamespace(
                    from_id=PeerChannel(1001),
                    chat=SimpleNamespace(id=1001, title="News", username="news"),
                ),
            ),
            SimpleNamespace(id=6, post_author="Zed"),
        ]
        client = ChannelFake(channel, messages)
        result = asyncio.run(
            th.transform_authors("news", {"tg_osint": FakeEngine(client)})
        )
        self.assertEqual(
            [child.title for child in result.children],
            ["Zed", "Amy", "Hidden", "Self Forward"],
        )

    def test_media_filters_exclude_video_notes_animations_and_non_images(self):
        channel = SimpleNamespace(id=7000, title="Videos", username="vids")
        video_doc = SimpleNamespace(
            id=1,
            mime_type="video/mp4",
            attributes=[
                DocumentAttributeVideo(
                    duration=12.6, w=1920, h=1080, round_message=False
                ),
                DocumentAttributeFilename(file_name="clip.mp4"),
            ],
        )
        round_doc = SimpleNamespace(
            id=2,
            mime_type="video/mp4",
            attributes=[
                DocumentAttributeVideo(duration=5.4, w=240, h=240, round_message=True)
            ],
        )
        animated_doc = SimpleNamespace(
            id=3,
            mime_type="video/mp4",
            attributes=[
                DocumentAttributeVideo(duration=3.0, w=320, h=240, round_message=False),
                DocumentAttributeAnimated(),
            ],
        )
        messages = [
            SimpleNamespace(
                id=10,
                message="A clip",
                media=SimpleNamespace(document=video_doc, photo=None),
            ),
            SimpleNamespace(
                id=11,
                message="A circle",
                media=SimpleNamespace(document=round_doc, photo=None),
            ),
            SimpleNamespace(
                id=12,
                message="An animation",
                media=SimpleNamespace(document=animated_doc, photo=None),
            ),
            SimpleNamespace(
                id=13,
                message="Forwarded",
                media=SimpleNamespace(document=video_doc, photo=None),
                fwd_from=SimpleNamespace(from_id=PeerChannel(99)),
            ),
            SimpleNamespace(
                id=14,
                message="Forwarded circle",
                media=SimpleNamespace(document=round_doc, photo=None),
                fwd_from=SimpleNamespace(from_id=PeerChannel(99)),
            ),
        ]
        client = ChannelFake(channel, messages, media_bytes=PNG_BYTES)
        videos = asyncio.run(
            th.transform_videos("vids", {"tg_osint": FakeEngine(client)})
        )
        self.assertEqual([child.title for child in videos.children], ["clip.mp4"])
        video = videos.children[0]
        self.assertEqual(video.entity_type, "Telegram Video")
        self.assertIn("duration_seconds: 13", video.content)
        self.assertIn("width: 1920", video.content)
        self.assertIn("height: 1080", video.content)

        circles = asyncio.run(
            th.transform_circles("vids", {"tg_osint": FakeEngine(client)})
        )
        self.assertEqual(
            [child.title for child in circles.children],
            [
                "https://t.me/vids/11",
                "https://t.me/vids/14",
            ],
        )
        self.assertEqual(circles.children[0].entity_type, "Telegram Circle")

        raw_channel = SimpleNamespace(id=7001, title="Raw", username="rawchan")
        image_doc = SimpleNamespace(id=20, mime_type="image/jpeg", attributes=[])
        pdf_doc = SimpleNamespace(id=21, mime_type="application/pdf", attributes=[])
        raw_messages = [
            SimpleNamespace(
                id=20,
                message="",
                media=SimpleNamespace(document=image_doc, photo=None),
            ),
            SimpleNamespace(
                id=21,
                message="",
                media=SimpleNamespace(document=pdf_doc, photo=None),
            ),
            SimpleNamespace(
                id=22,
                message="web",
                media=SimpleNamespace(
                    document=None,
                    photo=None,
                    webpage=SimpleNamespace(url="https://example.com"),
                ),
            ),
        ]
        raw_client = ChannelFake(raw_channel, raw_messages, media_bytes=PNG_BYTES)
        raws = asyncio.run(
            th.transform_raw_photos("rawchan", {"tg_osint": FakeEngine(raw_client)})
        )
        self.assertEqual(len(raws.children), 1)
        self.assertEqual(raws.children[0].title, "raw_photo.jpg")
        self.assertEqual(raws.children[0].entity_type, "Telegram Raw Photo")

    def test_group_admins_filters_basic_chat_participants(self):
        chat = TLChat(
            id=10,
            title="Basic Group",
            photo=None,
            participants_count=3,
            date=None,
            version=1,
        )
        creator = SimpleNamespace(
            id=1,
            username="creator",
            first_name="Group",
            last_name="Creator",
            bot=False,
            participant=ChatParticipantCreator(user_id=1),
        )
        admin = SimpleNamespace(
            id=2,
            username="admin",
            first_name="Group",
            last_name="Admin",
            bot=False,
            participant=ChatParticipantAdmin(user_id=2, inviter_id=1, date=None),
        )
        member = SimpleNamespace(
            id=3,
            username="member",
            first_name="Group",
            last_name="Member",
            bot=False,
            participant=ChatParticipant(user_id=3, inviter_id=1, date=None),
        )

        class BasicChatClient(ChannelFake):
            async def get_entity(self, identifier):
                self.resolved.append(identifier)
                return chat

            async def iter_participants(self, entity, **kwargs):
                self.iter_kwargs = kwargs
                for user in (creator, admin, member):
                    yield user

        client = BasicChatClient(chat)
        result = asyncio.run(
            th.transform_group_admins("basic", {"tg_osint": FakeEngine(client)})
        )
        self.assertEqual(
            [child.title for child in result.children],
            ["Group Creator", "Group Admin"],
        )
        self.assertNotIn("filter", client.iter_kwargs)

    def test_forwarded_users_collects_profiles_and_authors(self):
        channel = SimpleNamespace(id=2000, title="Mirror", username="mirror")
        alice = SimpleNamespace(
            id=42,
            username="alice",
            first_name="Alice",
            last_name="Smith",
            bot=False,
        )
        messages = [
            SimpleNamespace(id=1, fwd_from=SimpleNamespace(from_id=PeerUser(42))),
            SimpleNamespace(id=2, fwd_from=SimpleNamespace(from_id=PeerUser(42))),
            SimpleNamespace(id=3, fwd_from=SimpleNamespace(from_id=PeerUser(43))),
            SimpleNamespace(
                id=4, fwd_from=SimpleNamespace(from_name="Anonymous Sender")
            ),
            SimpleNamespace(
                id=5, fwd_from=SimpleNamespace(from_name="Anonymous Sender")
            ),
            SimpleNamespace(
                id=6,
                fwd_from=SimpleNamespace(
                    from_id=PeerUser(42), from_name="Forwarded Author"
                ),
            ),
        ]
        client = ChannelFake(channel, messages, {42: alice})
        result = asyncio.run(
            tg.transform_forwarded_users(
                "channel: mirror", {"tg_osint": FakeEngine(client)}
            )
        )

        self.assertEqual(
            [child.title for child in result.children],
            ["Anonymous Sender", "Alice Smith", "User #43"],
        )
        self.assertEqual(
            [child.entity_type for child in result.children],
            [
                "Telegram Author",
                "Telegram Profile",
                "Telegram Profile",
            ],
        )
        self.assertIn("source_post_id: 4", result.children[0].content)
        self.assertIn("kind: forwarded sender name", result.children[0].content)
        self.assertIn("Source: forwarded message", result.children[1].content)
        self.assertNotIn(
            "Forwarded Author",
            [child.title for child in result.children],
        )
        self.assertEqual(client.resolved.count(42), 1)
        self.assertIn(43, client.resolved)

    def test_forwarded_users_empty_result(self):
        channel = SimpleNamespace(id=2000, title="Mirror", username="mirror")
        client = ChannelFake(channel, [SimpleNamespace(id=1)])
        result = asyncio.run(
            tg.transform_forwarded_users("mirror", {"tg_osint": FakeEngine(client)})
        )
        self.assertFalse(result.children)
        self.assertEqual(result.content, "No forwarded users or sender names found")

    def test_compressed_images_emits_preview_and_feeds_os_transform(self):
        channel = SimpleNamespace(id=3000, title="Media", username="media")
        messages = [
            SimpleNamespace(
                id=10,
                message="A" * 150,
                media=SimpleNamespace(photo=object()),
            ),
            SimpleNamespace(
                id=11,
                message="Forwarded",
                media=SimpleNamespace(photo=object()),
                fwd_from=SimpleNamespace(from_id=PeerChannel(99)),
            ),
            SimpleNamespace(id=12, message="No photo", media=None),
            SimpleNamespace(
                id=13,
                message="",
                media=SimpleNamespace(photo=object()),
            ),
        ]
        client = ChannelFake(channel, messages, media_bytes=IOS_HEADER)
        result = asyncio.run(
            th.transform_compressed_images("media", {"tg_osint": FakeEngine(client)})
        )

        self.assertEqual(len(result.children), 2)
        first = result.children[0]
        self.assertEqual(first.title, "A" * 120)
        self.assertEqual(first.entity_type, "Photo")
        self.assertIn("url: https://t.me/media/10", first.content)
        self.assertIn("post_id: 10", first.content)
        self.assertIn(f"description: {'A' * 120}", first.content)
        expected_uri = tg.data_uri_from_b64(
            base64.b64encode(IOS_HEADER).decode("ascii")
        )
        self.assertTrue(expected_uri.startswith("data:image/jpeg;base64,"))
        self.assertIn(f"base64: {expected_uri}", first.content)
        self.assertEqual(first.evidence, ["https://t.me/media/10", expected_uri])
        self.assertEqual(result.children[1].title, "Photo #13")

        os_result = asyncio.run(tg.transform_compressed_image_os(first.content, {}))
        self.assertEqual(os_result.children[0].title, "iOS")
        self.assertEqual(os_result.children[0].entity_type, "Device")

    def test_sticker_sets_emits_data_uri_preview(self):
        channel = SimpleNamespace(id=4000, title="Sticker Hub", username="hub")
        attribute = DocumentAttributeSticker(
            alt="x",
            stickerset=InputStickerSetShortName(short_name="cute_pack"),
        )
        sticker = SimpleNamespace(attributes=[attribute], thumbs=[])
        messages = [
            SimpleNamespace(
                id=1,
                message="",
                sticker=sticker,
                media=SimpleNamespace(document=sticker),
            ),
            SimpleNamespace(
                id=2,
                message="",
                sticker=sticker,
                media=SimpleNamespace(document=sticker),
            ),
            SimpleNamespace(id=3, message="", sticker=None, media=None),
        ]
        client = ChannelFake(channel, messages, media_bytes=PNG_BYTES)
        result = asyncio.run(
            th.transform_sticker_sets("hub", {"tg_osint": FakeEngine(client)})
        )

        self.assertEqual(len(result.children), 1)
        child = result.children[0]
        self.assertEqual(child.title, "cute_pack")
        self.assertEqual(child.entity_type, "Telegram Sticker Set")
        self.assertIn("short_name: cute_pack", child.content)
        self.assertIn("kind: sticker", child.content)
        self.assertIn("channel: Sticker Hub", child.content)
        self.assertIn("link: https://t.me/addstickers/cute_pack", child.content)
        self.assertEqual(child.evidence[0], "https://t.me/addstickers/cute_pack")
        self.assertTrue(child.evidence[1].startswith("data:image/png;base64,"))

    def test_emoji_sets_collects_reactions_and_message_entities(self):
        channel = SimpleNamespace(
            id=5000,
            title="Emoji Hub",
            username="emojihub",
            available_reactions=SimpleNamespace(
                reactions=[SimpleNamespace(custom_emoji_id=222)]
            ),
        )
        messages = [
            SimpleNamespace(
                id=1,
                message="hi",
                entities=[
                    MessageEntityCustomEmoji(offset=0, length=2, document_id=111)
                ],
            ),
            SimpleNamespace(
                id=2,
                message="hidden forward",
                entities=[
                    MessageEntityCustomEmoji(offset=0, length=2, document_id=333)
                ],
                fwd_from=SimpleNamespace(from_name="Source"),
            ),
            SimpleNamespace(
                id=3,
                message="other chat forward",
                entities=[
                    MessageEntityCustomEmoji(offset=0, length=2, document_id=444)
                ],
                fwd_from=SimpleNamespace(from_id=PeerChannel(99)),
            ),
        ]
        docs = [
            SimpleNamespace(
                id=111,
                attributes=[
                    DocumentAttributeCustomEmoji(
                        alt="\U0001f600",
                        stickerset=InputStickerSetShortName(
                            short_name="emoji_pack_one"
                        ),
                    )
                ],
                thumbs=[],
            ),
            SimpleNamespace(
                id=222,
                attributes=[
                    DocumentAttributeCustomEmoji(
                        alt="\U0001f601",
                        stickerset=InputStickerSetShortName(
                            short_name="emoji_pack_two"
                        ),
                    )
                ],
                thumbs=[],
            ),
        ]
        client = EmojiChannelClient(
            channel, messages, media_bytes=PNG_BYTES, documents=docs
        )

        result = asyncio.run(
            th.transform_emoji_sets("emojihub", {"tg_osint": FakeEngine(client)})
        )

        self.assertEqual(len(client.requests), 1)
        request = client.requests[0]
        self.assertIsInstance(
            request, functions.messages.GetCustomEmojiDocumentsRequest
        )
        self.assertEqual(request.document_id, [111, 222, 333])
        self.assertEqual(
            [child.title for child in result.children],
            ["emoji_pack_one", "emoji_pack_two"],
        )
        child = result.children[0]
        self.assertEqual(child.entity_type, "Telegram Sticker Set")
        self.assertIn("kind: custom emoji", child.content)
        self.assertIn("channel: Emoji Hub", child.content)
        self.assertEqual(child.evidence[0], "https://t.me/addemoji/emoji_pack_one")
        self.assertTrue(child.evidence[1].startswith("data:image/png;base64,"))

    def test_photos_transform_skips_forwarded_and_previews(self):
        channel = SimpleNamespace(id=6000, title="Media", username="media")
        messages = [
            SimpleNamespace(
                id=1,
                message="Hello",
                media=SimpleNamespace(photo=object(), document=None),
            ),
            SimpleNamespace(
                id=2,
                message=None,
                media=SimpleNamespace(photo=object(), document=None),
            ),
            SimpleNamespace(
                id=3,
                message="Forwarded",
                media=SimpleNamespace(photo=object(), document=None),
                fwd_from=SimpleNamespace(from_id=PeerChannel(99)),
            ),
        ]
        client = ChannelFake(channel, messages, media_bytes=PNG_BYTES)
        result = asyncio.run(
            th.transform_photos("media", {"tg_osint": FakeEngine(client)})
        )

        self.assertEqual(
            [child.title for child in result.children], ["Hello", "Photo #2"]
        )
        first = result.children[0]
        self.assertEqual(first.entity_type, "Telegram Photo")
        self.assertIn("caption: Hello", first.content)
        self.assertIn("url: https://t.me/media/1", first.content)
        self.assertIn("base64: data:image/png;base64,", first.content)
        self.assertTrue(first.evidence[1].startswith("data:image/png;base64,"))

    def test_raw_photos_transform_flattens_exif_and_previews(self):
        channel = SimpleNamespace(id=7000, title="Media", username="media")
        document = SimpleNamespace(
            mime_type="image/jpeg",
            size=123,
            attributes=[
                DocumentAttributeFilename(file_name="raw.jpg"),
            ],
        )
        messages = [
            SimpleNamespace(
                id=5,
                message="Raw caption",
                media=SimpleNamespace(document=document, photo=None),
            ),
            SimpleNamespace(
                id=6,
                message="PDF",
                media=SimpleNamespace(
                    document=SimpleNamespace(
                        mime_type="application/pdf", attributes=[]
                    ),
                    photo=None,
                ),
            ),
            SimpleNamespace(
                id=7,
                message="Forwarded",
                media=SimpleNamespace(document=document, photo=None),
                fwd_from=SimpleNamespace(from_id=PeerChannel(99)),
            ),
        ]
        client = ChannelFake(channel, messages, media_bytes=PNG_BYTES)
        with mock.patch(
            "src.modules.tg_transforms.extract_exif",
            return_value={"GPS": {"GPSLatitude": "55.0"}},
        ):
            result = asyncio.run(
                th.transform_raw_photos("media", {"tg_osint": FakeEngine(client)})
            )

        self.assertEqual(len(result.children), 1)
        child = result.children[0]
        self.assertEqual(child.title, "raw.jpg")
        self.assertEqual(child.entity_type, "Telegram Raw Photo")
        self.assertIn("size: 123", child.content)
        self.assertIn("mime_type: image/jpeg", child.content)
        self.assertIn("exif.GPS.GPSLatitude: 55.0", child.content)
        self.assertIn("base64: data:image/png;base64,", child.content)
        self.assertEqual(
            tg.flatten_exif({"GPS": {"Lat": "55"}, "Make": "Test"}),
            {"GPS.Lat": "55", "Make": "Test"},
        )
        self.assertEqual(tg.extract_exif(b"not an image"), {})


class CompressedImageOSTests(unittest.TestCase):
    EXPECTED_SIGNATURES = [
        (
            "FFD8FFE000104A46494600010100000100010000FFDB004300090607",
            "iOS",
            "maltego.Smartphone",
        ),
        (
            "FFD8FFE000104A46494600010101004800480000FFE201D84943435F50524F46494C45",
            "Android",
            "maltego.Smartphone",
        ),
        (
            "FFD8FFE000104A464946000101010078",
            "Desktop Windows/Linux",
            "maltego.DesktopComputer",
        ),
        (
            "FFD8FFE000104A464946000101010060",
            "Desktop (Alternative)",
            "maltego.DesktopComputer",
        ),
        (
            "FFD8FFE000104A46494600010101004800480000FFE201DB",
            "Desktop (ICC Profile)",
            "maltego.DesktopComputer",
        ),
        (
            "FFD8FFE000104A46494600010101004800480000FFDB00",
            "iOS, Desktop",
            "maltego.DesktopComputer",
        ),
        (
            "FFD8FFE000104A46494600010101004800480000FFE202",
            "Android (Legacy)",
            "maltego.Smartphone",
        ),
        (
            "FFD8FFE000104A4649460001010101",
            "Desktop macOS",
            "maltego.DesktopComputer",
        ),
        (
            "FFD8FFE000104A46494600010101009000900000FFE201DB",
            "Desktop macOS (High-DPI)",
            "maltego.DesktopComputer",
        ),
        (
            "FFD8FFE000104A46494600010100000100010000FFDB004300090606",
            "macOS (Preview)",
            "maltego.DesktopComputer",
        ),
        (
            "FFD8FFE000104A46494600010100000100010000FFDB004300080606",
            "macOS (Export)",
            "maltego.DesktopComputer",
        ),
        (
            "FFD8FFE000104A46494600010101009000900000FFDB004300",
            "macOS (Retina)",
            "maltego.DesktopComputer",
        ),
    ]

    def test_all_known_signatures_map_to_os_and_device_kind(self):
        self.assertEqual(len(tg.SIGNATURES), 12)
        for prefix_hex, os_name, device_type in self.EXPECTED_SIGNATURES:
            with self.subTest(os_name=os_name):
                data = bytes.fromhex(prefix_hex) + b"\x00" * 8
                signature = tg.identify_device(data)
                self.assertIsNotNone(signature)
                self.assertEqual(signature.os_name, os_name)
                self.assertEqual(signature.device_type, device_type)

                encoded = base64.b64encode(data).decode("ascii")
                content = f"url: https://t.me/news/1\nbase64: {encoded}"
                result = asyncio.run(tg.transform_compressed_image_os(content, {}))
                self.assertEqual(len(result.children), 1)
                child = result.children[0]
                self.assertEqual(child.title, os_name)
                self.assertEqual(child.entity_type, "Device")
                self.assertIn(f"os: {os_name}", child.content)
                self.assertIn(f"device: {device_type}", child.content)
                expected_kind = (
                    "smartphone" if device_type == tg.SMARTPHONE else "desktop"
                )
                self.assertIn(f"device_kind: {expected_kind}", child.content)

    def test_accepts_data_uri_and_reports_invalid_input(self):
        data = IOS_HEADER + b"\x00" * 8
        uri = tg.data_uri_from_b64(base64.b64encode(data).decode("ascii"))
        self.assertTrue(uri.startswith("data:image/jpeg;base64,"))
        self.assertEqual(
            tg.data_uri_to_b64(uri),
            base64.b64encode(data).decode("ascii"),
        )
        self.assertEqual(tg.data_uri_to_b64("abc"), "abc")
        result = asyncio.run(tg.transform_compressed_image_os(f"base64: {uri}", {}))
        self.assertEqual(result.children[0].title, "iOS")

        no_data = asyncio.run(tg.transform_compressed_image_os("just text", {}))
        self.assertEqual(no_data.content, "No base64 image data found")
        self.assertFalse(no_data.children)

        unknown = asyncio.run(
            tg.transform_compressed_image_os(
                "base64: " + base64.b64encode(b"\x00" * 20).decode("ascii"),
                {},
            )
        )
        self.assertEqual(unknown.content, "Unknown compression signature")
        self.assertFalse(unknown.children)

        invalid_labeled = asyncio.run(
            tg.transform_compressed_image_os("base64: !!!not-base64!!!", {})
        )
        self.assertFalse(invalid_labeled.children)
        self.assertTrue(
            invalid_labeled.content.startswith("Error analyzing image compression:")
        )


class PhoneToProfileTests(unittest.TestCase):
    def test_imports_contact_resolves_user_and_cleans_up(self):
        user = SimpleNamespace(
            id=777,
            access_hash=888,
            username="phone_user",
            first_name="Phone",
            last_name="User",
            bot=False,
        )
        client = PhoneClient([user])
        result = asyncio.run(
            tg.transform_phone_to_profile(
                "+1 (234) 567-8900", {"tg_osint": FakeEngine(client)}
            )
        )

        self.assertEqual(len(client.requests), 2)
        import_request, delete_request = client.requests
        self.assertIsInstance(import_request, functions.contacts.ImportContactsRequest)
        contact = import_request.contacts[0]
        self.assertEqual(contact.client_id, 0)
        self.assertEqual(contact.phone, "+12345678900")
        self.assertEqual(contact.first_name, "TargetProfile")
        self.assertEqual(contact.last_name, "")
        self.assertIsInstance(delete_request, functions.contacts.DeleteContactsRequest)
        self.assertEqual(delete_request.id[0].user_id, 777)
        self.assertEqual(delete_request.id[0].access_hash, 888)

        child = result.children[0]
        self.assertEqual(child.title, "Phone User")
        self.assertEqual(child.entity_type, "Telegram Profile")
        self.assertIn("Phone: +12345678900", child.content)
        self.assertIn("ID: 777", child.content)
        self.assertIn("Username: @phone_user", child.content)
        self.assertTrue(
            any(ev.startswith("data:image/png;base64,") for ev in child.evidence)
        )

    def test_no_match_and_missing_phone_messages(self):
        client = PhoneClient([])
        no_match = asyncio.run(
            tg.transform_phone_to_profile(
                "phone: +1 555 000 1111", {"tg_osint": FakeEngine(client)}
            )
        )
        self.assertFalse(no_match.children)
        self.assertEqual(
            no_match.content, "No Telegram account found for this phone number"
        )
        self.assertEqual(len(client.requests), 1)

        missing = asyncio.run(tg.transform_phone_to_profile("  ", {}))
        self.assertFalse(missing.children)
        self.assertEqual(missing.content, "No phone number specified")

    def test_cleanup_failure_and_fallback_methods_still_resolve(self):
        user = SimpleNamespace(
            id=777,
            access_hash=888,
            username="phone_user",
            first_name="Phone",
            last_name="User",
            bot=False,
        )
        failing = PhoneClient([user], fail_delete=True)
        result = asyncio.run(
            tg.transform_phone_to_profile(
                "+12345678900", {"tg_osint": FakeEngine(failing)}
            )
        )
        self.assertEqual(result.children[0].title, "Phone User")

        fallback = FallbackPhoneClient(user)
        result = asyncio.run(
            tg.transform_phone_to_profile(
                "phone: +12345678900",
                {"tg_osint": FakeEngine(fallback)},
            )
        )
        self.assertEqual(result.children[0].title, "Phone User")
        self.assertEqual(len(fallback.imported), 1)
        self.assertEqual(fallback.imported[0][0].phone, "+12345678900")
        self.assertEqual(fallback.deleted, [[777]])

    def test_import_failure_is_reported_as_no_account(self):
        class FailingClient:
            async def __call__(self, request):
                raise RuntimeError("import failed")

        result = asyncio.run(
            tg.transform_phone_to_profile(
                "+12345678900",
                {"tg_osint": FakeEngine(FailingClient())},
            )
        )
        self.assertFalse(result.children)
        self.assertEqual(
            result.content, "No Telegram account found for this phone number"
        )


class TgScanAndGroupsTests(unittest.TestCase):
    PROD_URL = "https://api.tgdev.io/tgscan/v1/search"
    TEST_URL = "https://api.tgdev.io/tgscan/v1/test/search"

    def test_tgscan_credentials_resolution(self):
        default_url, default_key, default_test = tg._tgscan_credentials()
        self.assertEqual(
            (default_url, default_key, default_test),
            (
                self.PROD_URL,
                "",
                False,
            ),
        )
        self.assertEqual(
            tg._tgscan_credentials(
                modules={"tgscan_api_key": "prod", "tgscan_api_key_test": "test"}
            ),
            (self.PROD_URL, "prod", False),
        )
        self.assertEqual(
            tg._tgscan_credentials(modules={"tgscan_api_key_test": "test"}),
            (self.TEST_URL, "test", True),
        )
        self.assertEqual(
            tg._tgscan_credentials(
                modules={
                    "tgscan_api_key_test": "test",
                    "tgscan_test_mode": False,
                }
            ),
            (self.PROD_URL, "", False),
        )
        self.assertEqual(
            tg._tgscan_credentials(
                modules={
                    "tgscan_api_key_test": "test",
                    "tgscan_test_mode": "true",
                }
            ),
            (self.TEST_URL, "test", True),
        )
        self.assertEqual(
            tg._tgscan_credentials(
                modules={
                    "TGSCAN_URL_PROD": "https://custom.test/prod",
                    "TGSCAN_URL_TEST": "https://custom.test/test",
                    "TGSCAN_API_KEY_PROD": "upper-prod",
                    "TGSCAN_API_KEY_TEST": "upper-test",
                    "TGSCAN_TEST_MODE": "yes",
                }
            ),
            ("https://custom.test/test", "upper-test", True),
        )
        settings = SimpleNamespace(
            tgscan_api_key_prod="prod-key",
            tgscan_api_key_test="test-key",
            tgscan_url_prod="https://custom.test/prod",
            tgscan_url_test="https://custom.test/test",
            tgscan_test_mode="1",
        )
        self.assertEqual(
            tg._tgscan_credentials(settings=settings),
            ("https://custom.test/test", "test-key", True),
        )

    def test_query_tgscan_posts_form_and_parses_groups(self):
        payload = {
            "status": "ok",
            "result": {
                "user": {"id": 5, "username": "testuser"},
                "meta": {"num_groups": 2},
                "groups": [
                    {
                        "id": -1001111111111,
                        "title": "Prod Group 1",
                        "username": "@prod_group1",
                        "date_updated": "2024-01-01",
                    },
                    {
                        "id": -1002222222222,
                        "title": "Prod Group 2",
                        "username": None,
                        "date_updated": "2024-01-02",
                    },
                    {"id": "invalid", "title": "Broken"},
                ],
            },
        }
        calls = []

        class FakeUrlOpen:
            def __init__(self, raw):
                self.raw = raw

            def __call__(self, request, timeout=None):
                calls.append((request, timeout))
                return self

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def read(self):
                return self.raw

        fake = FakeUrlOpen(json.dumps(payload).encode("utf-8"))
        with mock.patch("src.modules.tg_transforms.urllib.request.urlopen", fake):
            result = tg.query_tgscan("testuser", api_key="my_prod_key", test_mode=False)

        self.assertIsNotNone(result)
        self.assertFalse(result.is_test)
        self.assertEqual(result.user, {"id": 5, "username": "testuser"})
        self.assertEqual(result.meta, {"num_groups": 2})
        self.assertEqual(len(result.groups), 2)
        self.assertEqual(result.groups[0].identifier, "prod_group1")
        self.assertEqual(result.groups[0].title, "Prod Group 1")
        self.assertEqual(result.groups[1].identifier, "-1002222222222")
        self.assertEqual(result.groups[1].title, "Prod Group 2")
        request, timeout = calls[0]
        self.assertEqual(request.full_url, self.PROD_URL)
        self.assertEqual(request.get_method(), "POST")
        self.assertEqual(request.data, b"query=testuser")
        self.assertEqual(request.get_header("Api-key"), "my_prod_key")
        self.assertEqual(timeout, 15.0)

        calls.clear()
        test_payload = {
            "status": "ok",
            "result": {
                "groups": [
                    {
                        "id": -1009999999999,
                        "title": "Test Group",
                        "username": "test_grp",
                    }
                ]
            },
        }
        fake_test = FakeUrlOpen(json.dumps(test_payload).encode("utf-8"))
        with mock.patch("src.modules.tg_transforms.urllib.request.urlopen", fake_test):
            test_result = tg.query_tgscan(
                "sample_target", api_key="my_test_key", test_mode=True
            )
        self.assertTrue(test_result.is_test)
        self.assertEqual(test_result.groups[0].identifier, "test_grp")
        self.assertEqual(calls[0][0].full_url, self.TEST_URL)
        self.assertEqual(calls[0][0].get_header("Api-key"), "my_test_key")

    def test_query_tgscan_handles_errors_and_missing_key(self):
        bad_status = json.dumps(
            {"status": "error", "result": {"message": "Invalid API key"}}
        ).encode("utf-8")

        class FakeUrlOpen:
            def __init__(self, action):
                self.action = action

            def __call__(self, request, timeout=None):
                if isinstance(self.action, Exception):
                    raise self.action
                return self

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def read(self):
                return self.action

        with mock.patch(
            "src.modules.tg_transforms.urllib.request.urlopen",
            FakeUrlOpen(bad_status),
        ):
            self.assertIsNone(tg.query_tgscan("testuser", api_key="bad"))
        with mock.patch(
            "src.modules.tg_transforms.urllib.request.urlopen",
            FakeUrlOpen(OSError("offline")),
        ):
            self.assertIsNone(tg.query_tgscan("testuser", api_key="key"))
        with mock.patch("src.modules.tg_transforms.urllib.request.urlopen") as urlopen:
            self.assertIsNone(tg.query_tgscan("testuser"))
            self.assertIsNone(tg.query_tgscan("   ", api_key="key"))
            urlopen.assert_not_called()

    def test_transform_profile_to_group_resolves_and_caps_groups(self):
        groups = [
            tg.TgScanGroup(
                id=-1001000 - index,
                title=f"Group {index}",
                username=f"group_{index}",
                date_updated=f"2024-01-{index + 1:02d}",
            )
            for index in range(16)
        ]
        groups.insert(
            1,
            tg.TgScanGroup(
                id=-1001000,
                title="Duplicate",
                username="GROUP_0",
            ),
        )
        scan_result = tg.TgScanResult(
            user={"id": 5},
            groups=groups,
            meta={},
            is_test=False,
        )
        chats = {}
        for index in range(16):
            username = f"group_{index}"
            if index in (1, 15):
                continue
            chats[username] = SimpleNamespace(
                id=2000 + index,
                title=f"Resolved Group {index}",
                username=username,
                participants_count=50 + index,
                description=f"Description {index}",
                photo=None,
            )
        chats[3000] = SimpleNamespace(
            id=3000,
            title="Resolved Numeric",
            username=None,
            participants_count=10,
            description=None,
            photo=None,
        )
        client = GroupClient(chats=chats)
        calls = []

        def fake_query(
            query,
            api_key=None,
            test_mode=None,
            timeout=None,
            settings=None,
            modules=None,
        ):
            calls.append((query, api_key, test_mode))
            return scan_result

        modules = {
            "tg_osint": FakeEngine(client),
            "settings": SimpleNamespace(
                tgscan_api_key="prod-key", tgscan_test_mode="false"
            ),
        }
        content = "ID: 5\nUsername: @target_user"
        with mock.patch(
            "src.modules.tg_transforms.query_tgscan", side_effect=fake_query
        ):
            result = asyncio.run(tg.transform_profile_to_group(content, modules))

        self.assertEqual(calls, [("target_user", "prod-key", False)])
        self.assertEqual(len(result.children), 15)
        first = result.children[0]
        self.assertEqual(first.title, "Resolved Group 0")
        self.assertEqual(first.entity_type, "Telegram Group")
        self.assertIn("identifier: group_0", first.content)
        self.assertIn("id: 2000", first.content)
        self.assertIn("username: group_0", first.content)
        self.assertIn("members_count: 50", first.content)
        self.assertIn("description: Description 0", first.content)
        self.assertIn("source: tgscan_prod", first.content)
        self.assertIn("date_updated: 2024-01-01", first.content)
        self.assertIn("https://t.me/group_0", first.evidence)
        self.assertTrue(
            any(ev.startswith("data:image/png;base64,") for ev in first.evidence)
        )
        unresolved = result.children[1]
        self.assertEqual(unresolved.title, "Group 1")
        self.assertIn("id: -1001001", unresolved.content)
        self.assertIn("date_updated: 2024-01-02", unresolved.content)
        self.assertNotIn("members_count:", unresolved.content)
        self.assertEqual(unresolved.evidence, [])

    def test_profile_to_group_empty_and_missing_input(self):
        client = GroupClient()
        modules = {"tg_osint": FakeEngine(client)}

        async def no_sleep(delay):
            return None

        with (
            mock.patch("src.modules.tg_transforms.query_tgscan", return_value=None),
            mock.patch("src.modules.tg_transforms.asyncio.sleep", no_sleep),
        ):
            result = asyncio.run(tg.transform_profile_to_group("target_user", modules))
        self.assertFalse(result.children)
        self.assertEqual(result.content, "No associated groups found")

        missing = asyncio.run(
            tg.transform_profile_to_group("  ", {"tg_osint": FakeEngine(client)})
        )
        self.assertFalse(missing.children)
        self.assertEqual(missing.content, "No username or ID specified")

        failed = asyncio.run(tg.transform_profile_to_group("target", {}))
        self.assertFalse(failed.children)
        self.assertIn("Profile group lookup failed", failed.content)

    def test_profile_to_group_uses_inline_bot_fallback(self):
        chats = {
            "inline_group": SimpleNamespace(
                id=9001,
                title="Inline Group",
                username="inline_group",
                participants_count=12,
                description=None,
                photo=None,
            ),
            "mirror_group": SimpleNamespace(
                id=9002,
                title="Mirror Group",
                username="mirror_group",
                participants_count=8,
                description=None,
                photo=None,
            ),
        }
        inline_results = [
            SimpleNamespace(
                send_message=SimpleNamespace(message="Group: @inline_group"),
                description="mirror https://t.me/mirror_group",
                title="",
            )
        ]
        client = GroupClient(chats=chats, inline_results=inline_results)
        modules = {
            "tg_osint": FakeEngine(client),
            "settings": SimpleNamespace(group_search_bot="groupbot"),
        }
        with mock.patch("src.modules.tg_transforms.query_tgscan", return_value=None):
            result = asyncio.run(tg.transform_profile_to_group("target_user", modules))

        self.assertEqual(
            [child.title for child in result.children],
            ["Inline Group"],
        )
        self.assertTrue(
            all("source: mtproto_bot" in child.content for child in result.children)
        )
        self.assertEqual(client.inline_calls, [("groupbot", "target_user")])

    def test_profile_to_group_uses_bot_dialog_fallback(self):
        reply = SimpleNamespace(
            id=2,
            outgoing=False,
            message="Found: https://t.me/dialog_group",
            entities=[],
        )
        chats = {
            "dialog_group": SimpleNamespace(
                id=9100,
                title="Dialog Group",
                username="dialog_group",
                participants_count=3,
                description=None,
                photo=None,
            )
        }
        client = GroupClient(chats=chats, dialog_messages=[reply])
        modules = {
            "tg_osint": FakeEngine(client),
            "settings": SimpleNamespace(group_search_bot="dialog_bot"),
        }

        async def no_sleep(delay):
            return None

        with (
            mock.patch("src.modules.tg_transforms.query_tgscan", return_value=None),
            mock.patch("src.modules.tg_transforms.asyncio.sleep", no_sleep),
        ):
            result = asyncio.run(tg.transform_profile_to_group("target_user", modules))

        self.assertEqual(len(result.children), 1)
        self.assertEqual(result.children[0].title, "Dialog Group")
        self.assertIn("source: mtproto_bot", result.children[0].content)
        self.assertEqual(client.sent, [("dialog_bot", "@target_user")])


class ProfileToIPTests(unittest.TestCase):
    def test_register_webrtc_teardown_is_idempotent(self):
        registered = []
        with (
            mock.patch.object(tg, "_webrtc_cleanup_registered", False),
            mock.patch.object(tg.atexit, "register", side_effect=registered.append),
        ):
            tg._register_webrtc_teardown()
            tg._register_webrtc_teardown()
            self.assertEqual(len(registered), 1)
            self.assertTrue(tg._webrtc_cleanup_registered)

        out = mock.Mock()
        err = mock.Mock()
        with (
            mock.patch.object(tg.sys, "platform", "linux"),
            mock.patch.object(tg.sys, "stdout", out),
            mock.patch.object(tg.sys, "stderr", err),
            mock.patch.object(tg.os, "_exit") as exit_mock,
        ):
            registered[0]()
        out.flush.assert_called_once_with()
        err.flush.assert_called_once_with()
        exit_mock.assert_called_once_with(0)

    def test_parse_candidate_accepts_valid_shapes(self):
        srflx = tg.parse_candidate(
            "a=candidate:0 1 UDP 2122252543 93.184.216.34 54321 typ srflx"
        )
        self.assertIsNotNone(srflx)
        self.assertEqual(srflx.address, "93.184.216.34")
        self.assertEqual(srflx.port, 54321)
        self.assertEqual(srflx.protocol, "udp")
        self.assertEqual(srflx.kind, "srflx")
        self.assertTrue(srflx.is_global)
        self.assertFalse(srflx.is_ipv6)

        private = tg.parse_candidate(
            "candidate:1 1 UDP 2122252543 192.168.1.50 54321 typ host"
        )
        self.assertIsNotNone(private)
        self.assertFalse(private.is_global)

        relay = tg.parse_candidate(
            "candidate:2 1 UDP 2122252543 149.154.167.91 54321 typ relay"
        )
        self.assertIsNotNone(relay)
        self.assertEqual(relay.kind, "relay")

        ipv6 = tg.parse_candidate(
            "a=candidate:3 1 tcp 123 [2001:4860:4860::8888] 443 typ host"
        )
        self.assertIsNotNone(ipv6)
        self.assertTrue(ipv6.is_ipv6)
        self.assertEqual(ipv6.protocol, "tcp")
        self.assertEqual(ipv6.port, 443)

    def test_parse_candidate_rejects_invalid_shapes(self):
        invalid = [
            None,
            123,
            "invalid candidate string",
            "a=candidate:0 1 sctp 1 93.184.216.34 5000 typ srflx",
            "a=candidate:0 1 UDP 1 93.184.216.34 5000 typ unknown",
            "a=candidate:0 1 UDP 1 0.0.0.0 5000 typ host",
            "a=candidate:0 1 UDP 1 224.0.0.1 5000 typ host",
            "a=candidate:0 1 UDP 1 93.184.216.34 0 typ host",
            "a=candidate:0 1 UDP 1 93.184.216.34 70000 typ host",
            "a=candidate:0 1 UDP 1 not-an-ip 5000 typ host",
        ]
        for raw in invalid:
            with self.subTest(raw=raw):
                self.assertIsNone(tg.parse_candidate(raw))

    def test_candidate_handler_parses_log_records(self):
        captured = []
        handler = tg.CandidateHandler(captured.append)
        payload = {
            "@type": "Candidates",
            "candidates": [
                {"sdpString": ("a=candidate:0 1 UDP 1 93.184.216.34 54321 typ srflx")},
                {"sdpString": "invalid"},
                {"sdpString": ("candidate:2 1 UDP 1 149.154.167.91 3478 typ relay")},
            ],
        }
        record = logging.LogRecord(
            name="ntgcalls",
            level=logging.DEBUG,
            pathname="",
            lineno=0,
            msg="processSignalingData: " + json.dumps(payload),
            args=(),
            exc_info=None,
        )
        handler.emit(record)
        self.assertEqual(
            [(item.address, item.kind) for item in captured],
            [("93.184.216.34", "srflx"), ("149.154.167.91", "relay")],
        )

        ignored = logging.LogRecord(
            name="ntgcalls",
            level=logging.DEBUG,
            pathname="",
            lineno=0,
            msg='processSignalingData: {"@type":"Other","candidates":[]}',
            args=(),
            exc_info=None,
        )
        handler.emit(ignored)
        malformed = logging.LogRecord(
            name="ntgcalls",
            level=logging.DEBUG,
            pathname="",
            lineno=0,
            msg="processSignalingData: not-json",
            args=(),
            exc_info=None,
        )
        handler.emit(malformed)
        self.assertEqual(len(captured), 2)

        native_handler = tg.CandidateHandler(captured.append)
        native_handler.emit_bytes(
            json.dumps(
                {
                    "@type": "Candidates",
                    "candidates": [
                        {
                            "sdpString": (
                                "candidate:9 1 UDP 1 93.184.216.34 55555 typ prflx"
                            )
                        }
                    ],
                }
            ).encode()
        )
        self.assertEqual(captured[-1].address, "93.184.216.34")
        self.assertEqual(captured[-1].kind, "prflx")

    def test_fetch_profile_ip_prioritizes_global_candidates(self):
        peer = SimpleNamespace(id=42, bot=False)
        me = SimpleNamespace(id=1, bot=False)

        class PeerClient:
            async def get_entity(self, identifier):
                return peer

            async def get_me(self):
                return me

        candidates = [
            {"sdpString": ("candidate:0 1 UDP 1 93.184.216.34 5000 typ host")},
            {"sdpString": ("candidate:1 1 UDP 2 93.184.216.34 5001 typ srflx")},
            {"sdpString": ("candidate:2 1 UDP 3 93.184.216.34 5002 typ prflx")},
            {"sdpString": ("candidate:3 1 UDP 4 149.154.167.91 3478 typ relay")},
            {"sdpString": ("candidate:4 1 UDP 5 192.168.1.10 6000 typ host")},
            {"sdpString": "candidate:5 1 UDP 6 8.8.8.8 6001 typ host"},
        ]
        FakeCalls.instances = []
        FakeCalls.payload = {"@type": "Candidates", "candidates": candidates}
        client = PeerClient()
        with (
            mock.patch.object(tg, "_register_webrtc_teardown"),
            mock.patch.object(tg, "PyTgCalls", FakeCalls),
            mock.patch.object(tg, "CallConfig", FakeConfig),
        ):
            found = asyncio.run(
                tg.fetch_profile_ip("target", timeout=15, client=client)
            )

        by_address = {item.address: item for item in found}
        self.assertEqual(set(by_address), {"93.184.216.34", "8.8.8.8"})
        self.assertEqual(by_address["93.184.216.34"].kind, "srflx")
        self.assertEqual(by_address["93.184.216.34"].port, 5001)
        self.assertEqual(by_address["8.8.8.8"].kind, "host")
        self.assertEqual(by_address["8.8.8.8"].port, 6001)

        instance = FakeCalls.instances[0]
        self.assertTrue(instance.started)
        self.assertEqual(instance.played[0][0], 42)
        self.assertEqual(instance.played[0][1].timeout, 15)
        self.assertEqual(instance.left, [42])
        self.assertEqual(len(instance.shutdown_kwargs), 1)

    def test_fetch_profile_ip_skips_bots_and_self(self):
        FakeCalls.instances = []
        FakeCalls.payload = None

        class BotClient:
            async def get_entity(self, identifier):
                return SimpleNamespace(id=42, bot=True)

            async def get_me(self):
                return SimpleNamespace(id=1, bot=False)

        with (
            mock.patch.object(tg, "_register_webrtc_teardown"),
            mock.patch.object(tg, "PyTgCalls", FakeCalls),
        ):
            self.assertEqual(
                asyncio.run(tg.fetch_profile_ip("target", client=BotClient())),
                [],
            )
        self.assertEqual(FakeCalls.instances, [])

        class SelfClient:
            async def get_entity(self, identifier):
                return SimpleNamespace(id=1, bot=False)

            async def get_me(self):
                return SimpleNamespace(id=1, bot=False)

        with (
            mock.patch.object(tg, "_register_webrtc_teardown"),
            mock.patch.object(tg, "PyTgCalls", FakeCalls),
        ):
            self.assertEqual(
                asyncio.run(tg.fetch_profile_ip("target", client=SelfClient())),
                [],
            )
        self.assertEqual(FakeCalls.instances, [])

    def test_transform_profile_to_ip_unavailable_and_results(self):
        client = ChannelFake(SimpleNamespace(id=1))
        modules = {"tg_osint": FakeEngine(client)}
        with mock.patch.object(tg, "PyTgCalls", None):
            unavailable = asyncio.run(tg.transform_profile_to_ip("alice", modules))
        self.assertFalse(unavailable.children)
        self.assertEqual(
            unavailable.content,
            "No public IP address discovered: P2P capture is unavailable "
            "because optional pytgcalls is not installed",
        )

        candidates = [
            tg.Candidate("93.184.216.34", 54321, "udp", "srflx"),
            tg.Candidate("2001:4860:4860::8888", 443, "tcp", "prflx"),
        ]
        calls = []

        async def fake_fetch(identifier, timeout=None, *, client=None, modules=None):
            calls.append(identifier)
            return candidates

        with (
            mock.patch.object(tg, "PyTgCalls", object()),
            mock.patch.object(tg, "fetch_profile_ip", fake_fetch),
        ):
            result = asyncio.run(
                tg.transform_profile_to_ip("Username: @alice", modules)
            )
        self.assertEqual(calls, ["alice"])
        self.assertEqual(
            [child.title for child in result.children],
            ["93.184.216.34", "2001:4860:4860::8888"],
        )
        first = result.children[0]
        self.assertEqual(first.entity_type, "IP")
        self.assertIn("port: 54321", first.content)
        self.assertIn("protocol: UDP", first.content)
        self.assertIn("type: srflx", first.content)
        self.assertIn("version: IPv4", first.content)
        second = result.children[1]
        self.assertIn("version: IPv6", second.content)

        async def empty_fetch(*args, **kwargs):
            return []

        with (
            mock.patch.object(tg, "PyTgCalls", object()),
            mock.patch.object(tg, "fetch_profile_ip", empty_fetch),
        ):
            empty = asyncio.run(tg.transform_profile_to_ip("alice", modules))
        self.assertEqual(empty.content, "No public IP address discovered for profile")

        async def unavailable_fetch(*args, **kwargs):
            raise tg.P2PUnavailableError("optional pytgcalls is not installed")

        with (
            mock.patch.object(tg, "PyTgCalls", object()),
            mock.patch.object(tg, "fetch_profile_ip", unavailable_fetch),
        ):
            p2p_error = asyncio.run(tg.transform_profile_to_ip("alice", modules))
        self.assertEqual(
            p2p_error.content,
            "No public IP address discovered: optional pytgcalls is not installed",
        )

        async def broken_fetch(*args, **kwargs):
            raise RuntimeError("boom")

        with (
            mock.patch.object(tg, "PyTgCalls", object()),
            mock.patch.object(tg, "fetch_profile_ip", broken_fetch),
        ):
            broken = asyncio.run(tg.transform_profile_to_ip("alice", modules))
        self.assertEqual(broken.content, "Error resolving profile IP: boom")

        missing = asyncio.run(tg.transform_profile_to_ip("  ", modules))
        self.assertEqual(missing.content, "No user profile specified")

        class UserPrivacyRestrictedError(Exception):
            pass

        class UserIsBotError(Exception):
            pass

        class UsernameNotOccupiedError(Exception):
            pass

        async def privacy_fetch(*args, **kwargs):
            raise UserPrivacyRestrictedError("privacy")

        async def bot_fetch(*args, **kwargs):
            raise UserIsBotError("bot")

        async def missing_fetch(*args, **kwargs):
            raise UsernameNotOccupiedError("missing")

        cases = [
            (
                privacy_fetch,
                "Target user's Telegram privacy settings restrict incoming calls",
            ),
            (
                bot_fetch,
                "Target account is inactive or a bot; calls are not supported",
            ),
            (
                missing_fetch,
                "Telegram profile 'alice' not found",
            ),
        ]
        for fetch, expected in cases:
            with (
                mock.patch.object(tg, "PyTgCalls", object()),
                mock.patch.object(tg, "fetch_profile_ip", fetch),
            ):
                error_result = asyncio.run(tg.transform_profile_to_ip("alice", modules))
            self.assertEqual(error_result.content, expected)


class StickerSetOwnerTests(unittest.TestCase):
    def test_resolves_owner_from_pack_id(self):
        owner_id = 123
        response = SimpleNamespace(set=SimpleNamespace(id=owner_id << 32))
        owner = SimpleNamespace(
            id=owner_id,
            username="owner",
            first_name="Pack",
            last_name="Owner",
            bot=False,
        )
        client = StickerClient(response=response, users={owner_id: owner})

        result = asyncio.run(
            tg.transform_sticker_set_owner(
                "https://t.me/addstickers/CutePack",
                {"tg_osint": FakeEngine(client)},
            )
        )

        self.assertEqual(len(client.requests), 1)
        request = client.requests[0]
        self.assertIsInstance(request, functions.messages.GetStickerSetRequest)
        self.assertEqual(request.stickerset.short_name, "CutePack")
        child = result.children[0]
        self.assertEqual(child.title, "Pack Owner")
        self.assertEqual(child.entity_type, "Telegram Profile")
        self.assertIn("ID: 123", child.content)
        self.assertIn("Username: @owner", child.content)
        self.assertIn("Extracted Owner ID: 123", child.content)
        self.assertIn("Sticker Set: CutePack", child.content)
        self.assertIn("https://t.me/owner", child.evidence)
        self.assertTrue(
            any(ev.startswith("data:image/png;base64,") for ev in child.evidence)
        )
        self.assertEqual(client.entity_calls, [owner_id])

    def test_reads_short_name_content_field(self):
        owner_id = 555
        client = StickerClient(
            response=SimpleNamespace(set=SimpleNamespace(id=owner_id << 32)),
            users={
                owner_id: SimpleNamespace(
                    id=owner_id,
                    username=None,
                    first_name="Owner",
                    last_name=None,
                    bot=False,
                )
            },
        )
        result = asyncio.run(
            tg.transform_sticker_set_owner(
                "short_name: pack_name\nlink: https://t.me/addstickers/pack_name",
                {"tg_osint": FakeEngine(client)},
            )
        )
        self.assertEqual(result.children[0].title, "Owner")
        self.assertEqual(client.requests[0].stickerset.short_name, "pack_name")

    def test_missing_pack_and_missing_input(self):
        client = StickerClient(response=SimpleNamespace(set=None))
        missing_pack = asyncio.run(
            tg.transform_sticker_set_owner(
                "missing_pack", {"tg_osint": FakeEngine(client)}
            )
        )
        self.assertFalse(missing_pack.children)
        self.assertIn("Sticker pack 'missing_pack' not found", missing_pack.content)

        empty = asyncio.run(tg.transform_sticker_set_owner("  ", {}))
        self.assertFalse(empty.children)
        self.assertEqual(empty.content, "No sticker set short name specified")

    def test_minimal_and_inline_bot_owner_fallbacks(self):
        owner_id = 777
        response = SimpleNamespace(set=SimpleNamespace(id=owner_id << 32))
        minimal_client = StickerClient(response=response)
        minimal = asyncio.run(
            tg.transform_sticker_set_owner(
                "pack_name", {"tg_osint": FakeEngine(minimal_client)}
            )
        )
        child = minimal.children[0]
        self.assertEqual(child.title, "User #777")
        self.assertIn("Extracted Owner ID: 777", child.content)
        self.assertFalse(any(ev.startswith("https://") for ev in child.evidence))

        resolved = SimpleNamespace(
            id=owner_id,
            username="looked_up",
            first_name="Looked",
            last_name="Up",
            bot=False,
        )
        inline_client = StickerClient(
            response=response,
            users={"looked_up": resolved},
            inline_results=[
                SimpleNamespace(
                    send_message=SimpleNamespace(message="Owner @looked_up"),
                    description="",
                    title="",
                )
            ],
        )
        modules = {
            "tg_osint": FakeEngine(inline_client),
            "settings": SimpleNamespace(user_lookup_bot="usinfobot"),
        }
        inline = asyncio.run(tg.transform_sticker_set_owner("pack_name", modules))
        self.assertEqual(inline.children[0].title, "Looked Up")
        self.assertEqual(inline_client.inline_calls, [("usinfobot", str(owner_id))])

        deleted_owner = SimpleNamespace(
            id=owner_id,
            username="deleted_owner",
            first_name="Deleted",
            last_name=None,
            bot=False,
            deleted=True,
        )
        deleted_client = StickerClient(
            response=response, users={owner_id: deleted_owner}
        )
        deleted = asyncio.run(
            tg.transform_sticker_set_owner(
                "pack_name", {"tg_osint": FakeEngine(deleted_client)}
            )
        )
        self.assertEqual(deleted.children[0].title, "User #777")
        self.assertEqual(deleted_client.inline_calls, [("usinfobot", str(owner_id))])


class StickerSetPreviewTests(unittest.TestCase):
    @staticmethod
    def _set_info(*, thumbs, thumb_version):
        return StickerSet(
            id=42,
            access_hash=99,
            title="Cute Pack",
            short_name="cute_pack",
            count=1,
            hash=0,
            thumbs=thumbs,
            thumb_version=thumb_version,
        )

    def test_uses_sticker_set_thumb_request(self):
        set_info = self._set_info(thumbs=[SimpleNamespace()], thumb_version=7)
        client = StickerPreviewClient(
            SimpleNamespace(set=set_info, documents=[]),
            file_bytes=PNG_BYTES,
        )

        preview = asyncio.run(tg.sticker_set_preview_b64(client, "cute_pack"))

        self.assertEqual(base64.b64decode(preview), PNG_BYTES)
        self.assertEqual(len(client.requests), 1)
        self.assertIsInstance(
            client.requests[0], functions.messages.GetStickerSetRequest
        )
        self.assertEqual(client.requests[0].stickerset.short_name, "cute_pack")
        self.assertEqual(client.media_downloads, [])
        self.assertEqual(len(client.file_downloads), 1)
        thumb_ref = client.file_downloads[0][0]
        self.assertIsInstance(thumb_ref, InputStickerSetThumb)
        self.assertEqual(thumb_ref.stickerset.short_name, "cute_pack")
        self.assertEqual(thumb_ref.thumb_version, 7)

    def test_falls_back_to_first_document_thumbnail(self):
        set_info = self._set_info(thumbs=[], thumb_version=None)
        document_thumb = SimpleNamespace()
        document = SimpleNamespace(thumbs=[document_thumb])
        client = StickerPreviewClient(
            SimpleNamespace(set=set_info, documents=[document]),
            media_bytes=PNG_BYTES,
        )

        preview = asyncio.run(tg.sticker_set_preview_b64(client, "cute_pack"))

        self.assertEqual(base64.b64decode(preview), PNG_BYTES)
        self.assertEqual(client.file_downloads, [])
        self.assertEqual(client.media_downloads[0][0], document_thumb)

    def test_falls_back_to_document_when_set_thumbnail_download_fails(self):
        set_thumb = SimpleNamespace()
        document_thumb = SimpleNamespace()
        document = SimpleNamespace(thumbs=[document_thumb])
        set_info = self._set_info(thumbs=[set_thumb], thumb_version=None)

        class FallbackClient(StickerPreviewClient):
            async def download_media(self, target, **kwargs):
                self.media_downloads.append((target, kwargs))
                if target is document_thumb or target is document:
                    return PNG_BYTES
                return None

        client = FallbackClient(SimpleNamespace(set=set_info, documents=[document]))

        preview = asyncio.run(tg.sticker_set_preview_b64(client, "cute_pack"))

        self.assertEqual(base64.b64decode(preview), PNG_BYTES)
        self.assertEqual(client.file_downloads, [])
        self.assertEqual(client.media_downloads[0][0], set_thumb)
        self.assertEqual(client.media_downloads[-1][0], document_thumb)


class RegistryAndControllerWiringTests(unittest.TestCase):
    def test_new_transform_registry_entries_and_content_flags(self):
        registry = build_builtin_registry()
        group_names = {item.name for item in registry["Telegram Group"]}
        self.assertIn("Group Administrators", group_names)
        self.assertIn("Active Participants", group_names)
        self.assertIn("Photos", group_names)
        self.assertIn("Videos", group_names)
        self.assertIn("To Forwarded Groups", group_names)
        self.assertNotIn("Similar Channels", group_names)
        self.assertNotIn("Linked Discussion Group", group_names)
        self.assertNotIn("To Authors", group_names)

        def by_name(entity_type):
            return {item.name: item for item in registry[entity_type]}

        channel = by_name("Telegram Channel")
        self.assertEqual(
            channel["To Forwarded Channels"].output_type, "Telegram Channel"
        )
        self.assertEqual(channel["To Forwarded Users"].output_type, "Telegram Profile")
        self.assertEqual(channel["To Compressed Images"].output_type, "Photo")
        self.assertEqual(channel["To Deleted Posts"].output_type, "URL")
        self.assertFalse(channel["To Deleted Posts"].use_content)

        for entity_type in ("URL", "Telegram Referral"):
            transform = by_name(entity_type)["To Telegram Profile"]
            self.assertEqual(transform.output_type, "Telegram Profile")
            self.assertFalse(transform.use_content)
        phone = by_name("Phone")["To Telegram Profile"]
        self.assertEqual(phone.output_type, "Telegram Profile")

        for entity_type in ("Photo", "Telegram Photo"):
            transform = by_name(entity_type)["To OS"]
            self.assertEqual(transform.output_type, "Device")
            self.assertTrue(transform.use_content)

        profile = by_name("Telegram Profile")
        self.assertIn("Owned Gifts", profile)
        self.assertEqual(profile["Owned Gifts"].output_type, "Telegram Gift")
        self.assertTrue(profile["Owned Gifts"].use_content)
        self.assertEqual(profile["To Groups"].output_type, "Telegram Group")
        self.assertTrue(profile["To Groups"].use_content)
        self.assertEqual(profile["To IP"].output_type, "IP")
        self.assertTrue(profile["To IP"].use_content)

        stickers = by_name("Telegram Sticker Set")
        self.assertEqual(
            stickers["To Sticker Set Owner"].output_type, "Telegram Profile"
        )
        self.assertTrue(stickers["To Sticker Set Owner"].use_content)
        for entity_type in (
            "URL",
            "Telegram Referral",
            "Phone",
            "Photo",
            "Telegram Photo",
            "Telegram Profile",
            "Telegram Sticker Set",
        ):
            self.assertIn(entity_type, ENTITY_NAMES)

    def test_after_transform_normalization_would_reject_photo_content(self):
        node = SimpleNamespace(
            entity_type="Photo",
            title="telegram-photo",
            content="base64: abc",
            evidence=[],
        )
        self.assertEqual(
            _transform_input(node, "Photo", node.title, node.content, "New Photo"),
            "",
        )

    def test_controller_passes_content_to_new_use_content_handlers(self):
        controller = GraphTransformController(None, {}, plugin_dir=None)
        captured = []

        def fake_apply(node, transform_def, result, created=None, report=True):
            captured.append((transform_def.name, result))
            return len(result.children)

        controller.apply_result = fake_apply
        ios_b64 = base64.b64encode(IOS_HEADER + b"\x00" * 8).decode("ascii")

        photo_node = SimpleNamespace(
            entity_type="Photo",
            title="telegram-photo",
            content=f"base64: {ios_b64}",
            evidence=[],
        )
        photo_transform = next(
            item
            for item in controller.get_transforms(photo_node)
            if item.name == "To OS"
        )
        count = asyncio.run(controller._execute_async(photo_node, photo_transform))
        self.assertEqual(count, 1)
        self.assertEqual(captured[-1][1].children[0].title, "iOS")

        telegram_photo = SimpleNamespace(
            entity_type="Telegram Photo",
            title="image.jpg",
            content=f"base64: {ios_b64}",
            evidence=[],
        )
        telegram_transform = next(
            item
            for item in controller.get_transforms(telegram_photo)
            if item.name == "To OS"
        )
        count = asyncio.run(
            controller._execute_async(telegram_photo, telegram_transform)
        )
        self.assertEqual(count, 1)
        self.assertEqual(captured[-1][1].children[0].title, "iOS")

        owner_client = StickerClient(
            response=SimpleNamespace(set=SimpleNamespace(id=123 << 32)),
            users={
                123: SimpleNamespace(
                    id=123,
                    username="owner",
                    first_name="Pack",
                    last_name="Owner",
                    bot=False,
                )
            },
        )
        sticker_controller = GraphTransformController(
            None,
            {"tg_osint": FakeEngine(owner_client)},
            plugin_dir=None,
        )
        sticker_controller.apply_result = fake_apply
        sticker_node = SimpleNamespace(
            entity_type="Telegram Sticker Set",
            title="sticker-pack",
            content="short_name: CutePack",
            evidence=[],
        )
        sticker_transform = next(
            item
            for item in sticker_controller.get_transforms(sticker_node)
            if item.name == "To Sticker Set Owner"
        )
        count = asyncio.run(
            sticker_controller._execute_async(sticker_node, sticker_transform)
        )
        self.assertEqual(count, 1)
        self.assertEqual(captured[-1][1].children[0].title, "Pack Owner")
        self.assertEqual(owner_client.requests[0].stickerset.short_name, "CutePack")

        group_client = GroupClient()
        group_controller = GraphTransformController(
            None,
            {
                "tg_osint": FakeEngine(group_client),
                "settings": SimpleNamespace(),
            },
            plugin_dir=None,
        )
        group_controller.apply_result = fake_apply
        profile_node = SimpleNamespace(
            entity_type="Telegram Profile",
            title="Placeholder",
            content="Username: @target_user",
            evidence=[],
        )
        group_transform = next(
            item
            for item in group_controller.get_transforms(profile_node)
            if item.name == "To Groups"
        )
        calls = []

        def fake_query(
            query,
            api_key=None,
            test_mode=None,
            timeout=None,
            settings=None,
            modules=None,
        ):
            calls.append(query)
            return None

        async def no_sleep(delay):
            return None

        with (
            mock.patch(
                "src.modules.tg_transforms.query_tgscan", side_effect=fake_query
            ),
            mock.patch("src.modules.tg_transforms.asyncio.sleep", no_sleep),
        ):
            asyncio.run(group_controller._execute_async(profile_node, group_transform))
        self.assertEqual(calls, ["target_user"])
        self.assertEqual(captured[-1][1].content, "No associated groups found")

        ip_client = ChannelFake(SimpleNamespace(id=1))
        ip_controller = GraphTransformController(
            None,
            {"tg_osint": FakeEngine(ip_client)},
            plugin_dir=None,
        )
        ip_controller.apply_result = fake_apply
        ip_node = SimpleNamespace(
            entity_type="Telegram Profile",
            title="Placeholder",
            content="Username: @target_user",
            evidence=[],
        )
        ip_transform = next(
            item
            for item in ip_controller.get_transforms(ip_node)
            if item.name == "To IP"
        )
        identifiers = []

        async def fake_fetch_ip(identifier, timeout=None, *, client=None, modules=None):
            identifiers.append(identifier)
            return [tg.Candidate("93.184.216.34", 54321, "udp", "srflx")]

        with (
            mock.patch.object(tg, "PyTgCalls", object()),
            mock.patch.object(tg, "fetch_profile_ip", fake_fetch_ip),
        ):
            asyncio.run(ip_controller._execute_async(ip_node, ip_transform))
        self.assertEqual(identifiers, ["target_user"])
        self.assertEqual(captured[-1][1].children[0].title, "93.184.216.34")

    def test_controller_can_still_run_plain_transform_definitions(self):
        controller = GraphTransformController(None, {}, plugin_dir=None)
        inputs = []

        async def handler(value, modules):
            inputs.append(value)
            return tg.TransformResult(content="ok")

        transform = TransformDef(
            name="Test content handler",
            description="",
            input_types=["Custom"],
            output_type="Custom",
            handler=handler,
            use_content=True,
        )
        transformed = []

        def fake_apply(node, transform_def, result, created=None, report=True):
            transformed.append(result.content)
            return 0

        controller.apply_result = fake_apply
        node = SimpleNamespace(
            entity_type="Custom",
            title="Title",
            content="Full content",
            evidence=[],
        )
        asyncio.run(controller._execute_async(node, transform))
        self.assertEqual(inputs, ["Full content"])
        self.assertEqual(transformed, ["ok"])


if __name__ == "__main__":
    unittest.main()
