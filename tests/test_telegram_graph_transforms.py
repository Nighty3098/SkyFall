import asyncio
import unittest

from src.libs.graph_lib import ENTITY_COLORS, ENTITY_NAMES, ENTITY_SYMBOLS
from src.transforms.builtin import build_builtin_registry
from src.transforms.telegram_handlers import (
    _normalize_target,
    _referral_matches,
    _resolve,
    transform_authors,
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
        self.assertEqual(
            [item.name for item in registry["Telegram Group"]],
            ["Group Administrators"],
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
