import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from telethon.tl.types import PeerChannel

from src.libs.graph_lib import ENTITY_COLORS, ENTITY_NAMES, ENTITY_SYMBOLS
from src.transforms.builtin import build_builtin_registry
from src.transforms.telegram_handlers import (
    _normalize_target,
    _referral_matches,
    _resolve,
    transform_authors,
    transform_forwarded_channels,
    transform_forwarded_groups,
    transform_group_participants,
    transform_message_gaps,
    transform_public_entity,
)


class FakeTelegramClient:
    def __init__(self, messages):
        self.messages = messages
        self.resolved = []
        self.channel = type(
            "Channel", (), {"id": 1001, "title": "News", "username": "news"}
        )()

    async def get_entity(self, identifier):
        self.resolved.append(identifier)
        return self.channel

    async def iter_messages(self, entity, limit):
        for message in self.messages:
            yield message


class FakeTelegramEngine:
    def __init__(self, client):
        self.client = client

    async def get_client(self):
        return self.client


class TelegramTransformTests(unittest.TestCase):
    def test_channel_transforms_are_registered_for_typed_cards(self):
        registry = build_builtin_registry()
        names = {item.name for item in registry["Telegram Channel"]}
        self.assertIn("Linked Discussion Group", names)
        self.assertIn("Similar Channels", names)
        self.assertIn("Bot Referral Links", names)
        self.assertIn("Message ID Gaps", names)
        username_names = {item.name for item in registry["Username"]}
        self.assertIn("Telegram Public Entity", username_names)
        group_transforms = registry["Telegram Group"]
        self.assertTrue(all(transform.use_content for transform in group_transforms))
        self.assertEqual(
            {item.name for item in group_transforms},
            {
                "Active Participants",
                "Group Administrators",
                "Bot Referral Links",
                "Forward Sources",
                "To Forwarded Groups",
                "To Forwarded Channels",
                "To Forwarded Users",
                "Photos",
                "Videos",
                "Video Notes",
                "Raw Photo Documents",
                "Sticker Sets",
                "Custom Emoji Sets",
                "Message ID Gaps",
                "To Compressed Images",
            },
        )

    def test_channel_identifier_normalization(self):
        self.assertEqual(_normalize_target("@news"), "news")
        self.assertEqual(_normalize_target("https://t.me/news/123"), "news")
        self.assertEqual(_normalize_target("https://t.me/c/12345/678"), "-10012345")
        self.assertEqual(_normalize_target("https://t.me/s/news/123"), "news")
        self.assertEqual(_normalize_target("news"), "news")

    def test_numeric_peer_ids_are_resolved_as_ids_not_usernames(self):
        client = FakeTelegramClient([])
        asyncio.run(_resolve(client, "-10012345"))
        self.assertEqual(client.resolved, [-10012345])

    def test_telegram_graph_card_types_have_distinct_visual_identity(self):
        types = (
            "Telegram Channel",
            "Telegram Group",
            "Telegram Profile",
            "Telegram Gift",
            "Telegram Author",
            "Telegram Referral",
            "Telegram Photo",
            "Telegram Video",
            "Telegram Circle",
            "Telegram Raw Photo",
            "Telegram Sticker Set",
            "Telegram Message Gap",
        )
        self.assertTrue(all(entity_type in ENTITY_NAMES for entity_type in types))
        self.assertEqual(len({ENTITY_COLORS[item] for item in types}), len(types))
        self.assertEqual(len({ENTITY_SYMBOLS[item] for item in types}), len(types))

    def test_referral_parser_recognizes_supported_links(self):
        matches = list(
            _referral_matches("Visit https://t.me/example_bot?start=campaign_42")
        )
        self.assertEqual(
            matches,
            [
                (
                    "https://t.me/example_bot?start=campaign_42",
                    "example_bot",
                    "start",
                    "campaign_42",
                )
            ],
        )
        self.assertEqual(
            list(_referral_matches("https://example.com/?start=x")),
            [],
        )

    def test_author_transform_deduplicates_visible_signatures(self):
        messages = [
            type("Message", (), {"post_author": "Editor"})(),
            type("Message", (), {"post_author": "Editor"})(),
            type("Message", (), {"post_author": None})(),
        ]
        result = asyncio.run(
            transform_authors(
                "news",
                {"tg_osint": FakeTelegramEngine(FakeTelegramClient(messages))},
            )
        )
        self.assertEqual([child.title for child in result.children], ["Editor"])
        self.assertEqual(result.children[0].entity_type, "Telegram Author")

    def test_group_active_participants_deduplicate_and_count_messages(self):
        alice = SimpleNamespace(
            id=1, first_name="Alice", last_name=None, username="alice", bot=False
        )
        bob = SimpleNamespace(
            id=2, first_name="Bob", last_name=None, username="bob", bot=False
        )
        messages = [
            SimpleNamespace(id=11, sender=alice, sender_id=1),
            SimpleNamespace(id=12, sender=bob, sender_id=2),
            SimpleNamespace(id=13, sender=alice, sender_id=1),
        ]
        client = FakeTelegramClient(messages)

        async def make_child(_client, user, *, extra_fields=None, **_kwargs):
            return SimpleNamespace(
                title=user.first_name,
                entity_type="Telegram Profile",
                content=extra_fields,
            )

        with patch(
            "src.transforms.telegram_handlers._profile_child",
            new=AsyncMock(side_effect=make_child),
        ):
            result = asyncio.run(
                transform_group_participants(
                    "group",
                    {"tg_osint": FakeTelegramEngine(client)},
                )
            )

        self.assertEqual([child.title for child in result.children], ["Alice", "Bob"])
        self.assertEqual(
            [child.content["messages_in_sample"] for child in result.children],
            [2, 1],
        )
        self.assertTrue(
            all(child.entity_type == "Telegram Profile" for child in result.children)
        )

    def test_group_forward_transform_resolves_and_types_source_chat(self):
        source_group = SimpleNamespace(
            id=202, title="Source group", username="source_group", megagroup=True
        )
        message = SimpleNamespace(
            id=77,
            fwd_from=SimpleNamespace(
                from_id=PeerChannel(202),
                chat=source_group,
            ),
        )

        class GroupClient(FakeTelegramClient):
            async def get_entity(self, identifier):
                self.resolved.append(identifier)
                if isinstance(identifier, PeerChannel):
                    return source_group
                return self.channel

        client = GroupClient([message])
        with patch(
            "src.transforms.telegram_handlers._avatar_evidence",
            new=AsyncMock(return_value=[]),
        ):
            result = asyncio.run(
                transform_forwarded_groups(
                    "group",
                    {"tg_osint": FakeTelegramEngine(client)},
                )
            )

        self.assertEqual(len(result.children), 1)
        self.assertEqual(result.children[0].title, "Source group")
        self.assertEqual(result.children[0].entity_type, "Telegram Group")
        self.assertIn("source_message_id: 77", result.children[0].content)

        channels_result = asyncio.run(
            transform_forwarded_channels(
                "group",
                {"tg_osint": FakeTelegramEngine(client)},
            )
        )
        self.assertEqual(channels_result.children, [])

    def test_public_username_creates_a_typed_graph_entity(self):
        client = FakeTelegramClient([])
        result = asyncio.run(
            transform_public_entity("news", {"tg_osint": FakeTelegramEngine(client)})
        )
        self.assertEqual(len(result.children), 1)
        self.assertEqual(result.children[0].title, "News")
        self.assertEqual(result.children[0].entity_type, "Telegram Channel")
        self.assertEqual(client.resolved, ["news"])

    def test_message_id_gaps_are_not_claimed_as_deleted_posts(self):
        messages = [
            type("Message", (), {"id": message_id})() for message_id in (9, 5, 1)
        ]
        result = asyncio.run(
            transform_message_gaps(
                "news",
                {"tg_osint": FakeTelegramEngine(FakeTelegramClient(messages))},
            )
        )
        self.assertEqual(
            [(child.title, child.entity_type) for child in result.children],
            [("IDs 2–4", "Telegram Message Gap"), ("IDs 6–8", "Telegram Message Gap")],
        )
        self.assertIn("not establish", result.content)


if __name__ == "__main__":
    unittest.main()
