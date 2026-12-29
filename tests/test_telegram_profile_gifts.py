import asyncio
import unittest
from datetime import UTC, datetime
from types import SimpleNamespace

from telethon.tl.types import PeerUser

from src.transforms.telegram_handlers import transform_profile_gifts


class FakeTelegramClient:
    def __init__(self, profile, pages, users):
        self.profile = profile
        self.pages = pages
        self.users = users
        self.page_calls = []

    async def get_entity(self, identifier):
        if identifier in ("recipient", self.profile.id):
            return self.profile
        user_id = getattr(identifier, "user_id", identifier)
        return self.users.get(user_id)

    async def get_saved_star_gifts(self, peer, offset, limit):
        self.page_calls.append((peer.id, offset, limit))
        return self.pages[offset]


class FakeTelegramEngine:
    def __init__(self, client):
        self.client = client

    async def get_client(self):
        return self.client


class TelegramProfileGiftTests(unittest.TestCase):
    def _profile(self):
        return SimpleNamespace(
            id=99,
            username="recipient",
            first_name="Gift",
            last_name="Recipient",
            bot=False,
        )

    def test_reads_all_pages_giver_accounts_comments_and_gift_metadata(self):
        profile = self._profile()
        first_sender = SimpleNamespace(
            id=55,
            username="first_giver",
            first_name="First",
            last_name="Giver",
            bot=False,
        )
        second_sender = SimpleNamespace(
            id=66,
            username="second_giver",
            first_name="Second",
            last_name="Giver",
            bot=False,
        )
        first_saved_gift = SimpleNamespace(
            gift=SimpleNamespace(
                id=10,
                title="Cherry",
                stars=25,
                convert_stars=10,
                limited=True,
                sticker=SimpleNamespace(attributes=[SimpleNamespace(alt="🍒")]),
            ),
            from_id=PeerUser(55),
            name_hidden=False,
            message=SimpleNamespace(
                text="Thanks for the gift!",
                entities=[SimpleNamespace(offset=0, length=6)],
            ),
            date=datetime(2026, 12, 1, tzinfo=UTC),
            msg_id=123,
            saved_id=1001,
            gift_num=7,
            can_upgrade=True,
            upgrade_stars=40,
            collection_id=[3, 5],
        )
        unique_saved_gift = SimpleNamespace(
            gift=SimpleNamespace(
                id=20,
                gift_id=2,
                title="Plush",
                slug="plush_42",
                num=42,
                availability_issued=100,
                availability_total=500,
                value_amount=15,
                value_currency="TON",
                resell_amount=[SimpleNamespace(amount=3, currency="TON")],
            ),
            from_id=PeerUser(66),
            name_hidden=False,
            message=SimpleNamespace(text="One of a kind"),
            date=datetime(2026, 12, 2, tzinfo=UTC),
            msg_id=124,
            saved_id=1002,
            gift_num=42,
        )
        pages = {
            "": SimpleNamespace(
                count=2,
                gifts=[first_saved_gift],
                users=[first_sender],
                next_offset="next-page",
            ),
            "next-page": SimpleNamespace(
                count=2,
                gifts=[unique_saved_gift],
                users=[second_sender],
                next_offset=None,
            ),
        }
        client = FakeTelegramClient(
            profile,
            pages,
            {first_sender.id: first_sender, second_sender.id: second_sender},
        )

        result = asyncio.run(
            transform_profile_gifts(
                "recipient",
                {"tg_osint": FakeTelegramEngine(client)},
            )
        )

        gifts = [
            child for child in result.children if child.entity_type == "Telegram Gift"
        ]
        self.assertEqual(len(result.children), 2)
        self.assertEqual({child.title for child in gifts}, {"Cherry #7", "Plush #42"})
        self.assertTrue(all(child.entity_type == "Telegram Gift" for child in gifts))
        self.assertEqual(
            client.page_calls,
            [(99, "", 100), (99, "next-page", 100)],
        )

        donors_by_gift = {
            gift.title: [
                (child.title, child.relationship, child.content)
                for child in gift.children
            ]
            for gift in gifts
        }
        self.assertEqual(
            {
                title: [(child[0], child[1]) for child in children]
                for title, children in donors_by_gift.items()
            },
            {
                "Cherry #7": [("First Giver", "gifted_by")],
                "Plush #42": [("Second Giver", "gifted_by")],
            },
        )
        self.assertIn("username: @first_giver", donors_by_gift["Cherry #7"][0][2])
        self.assertIn("gifted_to: Gift Recipient", donors_by_gift["Cherry #7"][0][2])

        cherry = next(child for child in gifts if child.title == "Cherry #7")
        self.assertIn("Comment: Thanks for the gift!", cherry.content)
        self.assertIn("Sender username: @first_giver", cherry.content)
        self.assertIn("Gift price (stars): 25", cherry.content)
        self.assertIn("Sticker alt: 🍒", cherry.content)
        self.assertIn("Upgrade cost (stars): 40", cherry.content)
        self.assertIn("Collections: 3; 5", cherry.content)

        plush = next(child for child in gifts if child.title == "Plush #42")
        self.assertIn("Gift kind: Unique Star Gift", plush.content)
        self.assertIn("Gift slug: plush_42", plush.content)
        self.assertIn("Resale amount: 3 TON", plush.content)
        self.assertIn("Value currency: TON", plush.content)
        self.assertIn("https://t.me/nft/plush_42", plush.evidence)
        self.assertIn("Found 2 visible gifts", result.content)

    def test_hidden_sender_is_not_resolved_or_emitted(self):
        profile = self._profile()
        private_sender = SimpleNamespace(
            id=77,
            username="should_not_be_exposed",
            first_name="Hidden",
            last_name="Sender",
            bot=False,
        )
        saved_gift = SimpleNamespace(
            gift=SimpleNamespace(id=30, title="Hidden gift", stars=5),
            from_id=PeerUser(77),
            name_hidden=True,
            message=SimpleNamespace(text="A private gift"),
            date=datetime(2026, 12, 3, tzinfo=UTC),
            msg_id=125,
            saved_id=1003,
        )
        client = FakeTelegramClient(
            profile,
            {"": SimpleNamespace(count=1, gifts=[saved_gift], users=[private_sender])},
            {private_sender.id: private_sender},
        )

        result = asyncio.run(
            transform_profile_gifts(
                "recipient",
                {"tg_osint": FakeTelegramEngine(client)},
            )
        )

        self.assertEqual(len(result.children), 1)
        self.assertEqual(result.children[0].entity_type, "Telegram Gift")
        self.assertEqual(result.children[0].children, [])
        self.assertIn("Sender visibility: hidden by sender", result.children[0].content)
        self.assertNotIn("should_not_be_exposed", result.children[0].content)


if __name__ == "__main__":
    unittest.main()
