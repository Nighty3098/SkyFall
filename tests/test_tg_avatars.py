import asyncio
import base64
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from src.modules import tg_avatars
from src.modules.tg_avatars import (
    AvatarTarget,
    clear_avatar_cache,
    extract_avatar_target,
    fetch_tme_avatar_bytes,
    normalize_web_proxy_url,
    parse_tme_og_image,
    proxy_url_for_modules,
    resolve_avatar_data_uri,
    schedule_avatar_fetch,
)

PNG_BYTES = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01"
    b"\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde"
)
PNG_B64 = base64.b64encode(PNG_BYTES).decode("ascii")


class FakeResponse:
    def __init__(self, text="", content=b"", status=200):
        self.text = text
        self.content = content
        self.status = status

    def raise_for_status(self):
        if self.status >= 400:
            raise RuntimeError(f"HTTP {self.status}")


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        return self.responses.pop(0)


class AvatarTargetExtractionTests(unittest.TestCase):
    def test_extracts_public_channel_and_group_usernames(self):
        channel = extract_avatar_target(
            "Telegram Channel",
            "Telegram News",
            "username: @telegram\nlink: https://t.me/telegram",
            ["https://t.me/telegram"],
        )
        self.assertEqual(channel, AvatarTarget("channel", "telegram"))

        group = extract_avatar_target(
            "Telegram Group",
            "Discussion",
            "link: https://t.me/s/discussion_chat/12",
            [],
        )
        self.assertEqual(group, AvatarTarget("group", "discussion_chat"))

        from_evidence = extract_avatar_target(
            "Telegram Group",
            "Group",
            "",
            ["https://t.me/group_handle"],
        )
        self.assertEqual(from_evidence, AvatarTarget("group", "group_handle"))

    def test_extracts_username_from_content_when_title_is_display_name(self):
        cases = [
            ("Telegram Channel", "Telegram News", "https://t.me/telegram"),
            ("Telegram Channel", "Telegram News", "@telegram"),
            ("Telegram Channel", "Telegram News", "telegram"),
            ("Telegram Channel", "Telegram News", "user: telegram"),
            ("Telegram Channel", "Telegram News", "channel: @telegram"),
            ("Telegram Channel", "Telegram News", "identifier: telegram"),
            ("Telegram Channel", "Telegram News", "tg_id: channel:telegram"),
            ("Telegram Group", "Discussion", "https://t.me/discussion_chat"),
            ("Telegram Group", "Discussion", "discussion_chat"),
        ]
        for entity_type, title, content in cases:
            with self.subTest(entity_type=entity_type, content=content):
                expected_kind = (
                    "group" if entity_type == "Telegram Group" else "channel"
                )
                self.assertEqual(
                    extract_avatar_target(entity_type, title, content, []),
                    AvatarTarget(expected_kind, "telegram")
                    if "telegram" in content
                    else AvatarTarget(expected_kind, "discussion_chat"),
                )

    def test_extracts_sticker_set_from_content_url_or_short_name(self):
        for content in (
            "https://t.me/addstickers/CutePack",
            "CutePack",
            "name: CutePack",
        ):
            with self.subTest(content=content):
                self.assertEqual(
                    extract_avatar_target(
                        "Telegram Sticker Set",
                        "Cute Pack",
                        content,
                        [],
                    ),
                    AvatarTarget("sticker", "CutePack"),
                )

    def test_extracts_sticker_and_emoji_set_names(self):
        sticker = extract_avatar_target(
            "Telegram Sticker Set",
            "CutePack",
            "short_name: CutePack\nlink: https://t.me/addstickers/CutePack",
            ["https://t.me/addstickers/CutePack"],
        )
        self.assertEqual(sticker, AvatarTarget("sticker", "CutePack"))

        emoji = extract_avatar_target(
            "Telegram Sticker Set",
            "emoji_pack",
            "link: https://t.me/addemoji/emoji_pack",
            [],
        )
        self.assertEqual(emoji, AvatarTarget("sticker", "emoji_pack"))

        manual = extract_avatar_target(
            "Telegram Sticker Set",
            "cute_pack",
            "",
            [],
        )
        self.assertEqual(manual, AvatarTarget("sticker", "cute_pack"))

    def test_ignores_non_avatar_links_and_reserved_paths(self):
        cases = [
            ("Telegram Channel", "x", "link: https://t.me/c/12345/7", []),
            ("Telegram Channel", "x", "link: https://t.me/+invite_hash", []),
            ("Telegram Channel", "x", "link: https://t.me/addstickers/CutePack", []),
            ("Telegram Channel", "x", "link: https://example.com/avatar.jpg", []),
            ("Telegram Channel", "Display Name", "title: Display Name", []),
            ("Telegram Sticker Set", "Display Name", "title: Display Name", []),
            ("Person", "telegram", "username: telegram", []),
        ]
        for entity_type, title, content, evidence in cases:
            with self.subTest(entity_type=entity_type, content=content):
                self.assertIsNone(
                    extract_avatar_target(entity_type, title, content, evidence)
                )

    def test_extracts_numeric_ids_for_private_channels_and_groups(self):
        channel = extract_avatar_target(
            "Telegram Channel",
            "Private News",
            "id: 1234567890\ntitle: Private News",
            [],
        )
        self.assertEqual(channel, AvatarTarget("channel", "1234567890"))

        group = extract_avatar_target(
            "Telegram Group",
            "Private Chat",
            "chat_id: -1009876543210\ntitle: Private Chat",
            [],
        )
        self.assertEqual(group, AvatarTarget("group", "-1009876543210"))

        self.assertFalse(AvatarTarget("channel", "1234567890").is_public_username)

        preferred = extract_avatar_target(
            "Telegram Channel",
            "Public News",
            "id: 1234567890\nusername: public_news",
            [],
        )
        self.assertEqual(preferred, AvatarTarget("channel", "public_news"))

        self.assertIsNone(
            extract_avatar_target(
                "Telegram Channel",
                "Broken",
                "id: not-a-number",
                [],
            )
        )

    def test_manual_channel_title_can_be_a_username_only_when_content_is_empty(self):
        self.assertEqual(
            extract_avatar_target("Telegram Channel", "@telegram", "", []),
            AvatarTarget("channel", "telegram"),
        )
        self.assertEqual(
            extract_avatar_target("Telegram Channel", "telegram", "", []),
            AvatarTarget("channel", "telegram"),
        )
        self.assertIsNone(
            extract_avatar_target("Telegram Channel", "telegram", "title: Telegram", [])
        )


class TmeAvatarFallbackTests(unittest.TestCase):
    def test_parses_og_image_and_rejects_telegram_placeholder(self):
        page = """
        <html><head>
        <meta name="twitter:image" content="https://cdn1.telesco.pe/twitter.jpg">
        <meta content="https://cdn1.telesco.pe/og.jpg?a=1&amp;b=2" property="og:image">
        </head></html>
        """
        self.assertEqual(
            parse_tme_og_image(page),
            "https://cdn1.telesco.pe/og.jpg?a=1&b=2",
        )
        self.assertIsNone(
            parse_tme_og_image(
                '<meta property="og:image" '
                'content="https://telegram.org/img/t_logo_2x.png">'
            )
        )
        self.assertIsNone(parse_tme_og_image("<html></html>"))

    def test_fetch_avatar_uses_configured_proxy_and_returns_image_bytes(self):
        session = FakeSession(
            [
                FakeResponse(
                    text=(
                        '<meta property="og:image" '
                        'content="https://cdn1.telesco.pe/file/avatar.jpg">'
                    )
                ),
                FakeResponse(content=PNG_BYTES),
            ]
        )
        data = fetch_tme_avatar_bytes(
            "telegram",
            "http://127.0.0.1:10808",
            session=session,
        )
        self.assertEqual(data, PNG_BYTES)
        self.assertEqual(
            [url for url, _ in session.calls],
            [
                "https://t.me/telegram",
                "https://cdn1.telesco.pe/file/avatar.jpg",
            ],
        )
        for _, kwargs in session.calls:
            self.assertEqual(
                kwargs["proxies"],
                {"http": "http://127.0.0.1:10808", "https": "http://127.0.0.1:10808"},
            )

    def test_fetch_avatar_rejects_placeholder_or_non_image_content(self):
        placeholder = FakeSession(
            [
                FakeResponse(
                    text=(
                        '<meta property="og:image" '
                        'content="https://telegram.org/img/t_logo_2x.png">'
                    )
                )
            ]
        )
        self.assertIsNone(
            fetch_tme_avatar_bytes("missing_channel", session=placeholder)
        )
        self.assertEqual(len(placeholder.calls), 1)

        not_image = FakeSession(
            [
                FakeResponse(
                    text=(
                        '<meta property="og:image" '
                        'content="https://cdn1.telesco.pe/file/avatar.jpg">'
                    )
                ),
                FakeResponse(content=b"<html>not an image</html>"),
            ]
        )
        self.assertIsNone(fetch_tme_avatar_bytes("telegram", session=not_image))

    def test_proxy_resolution_skips_mtproto_and_supports_settings_fallback(self):
        self.assertEqual(
            normalize_web_proxy_url(
                "t.me/proxy?server=example.com&port=443&secret=abcdef\n"
                "socks5://127.0.0.1:10808"
            ),
            "socks5://127.0.0.1:10808",
        )
        self.assertEqual(
            normalize_web_proxy_url("http://127.0.0.1:10808"),
            "http://127.0.0.1:10808",
        )
        proxy = SimpleNamespace(
            get_proxy_url=lambda: "http://127.0.0.1:10808",
            get_proxies_text=lambda: "",
            ui=None,
        )
        self.assertEqual(
            proxy_url_for_modules({"proxy": proxy}),
            "http://127.0.0.1:10808",
        )
        with patch(
            "src.modules.tg_avatars.proxy_url_from_settings",
            return_value="socks5://127.0.0.1:10808",
        ):
            self.assertEqual(
                proxy_url_for_modules({"settings": SimpleNamespace()}),
                "socks5://127.0.0.1:10808",
            )


class TgClientLookupTests(unittest.TestCase):
    def setUp(self):
        clear_avatar_cache()

    def tearDown(self):
        clear_avatar_cache()

    def test_unauthorized_client_is_rejected_and_failure_is_cached(self):
        class UnauthorizedEngine:
            def __init__(self):
                self.calls = 0
                self.client = SimpleNamespace(
                    is_user_authorized=AsyncMock(return_value=False)
                )

            async def get_client(self):
                self.calls += 1
                return self.client

        engine = UnauthorizedEngine()

        async def scenario():
            first = await tg_avatars._get_tg_client({"tg_osint": engine})
            second = await tg_avatars._get_tg_client({"tg_osint": engine})
            return first, second

        first, second = asyncio.run(scenario())
        self.assertIsNone(first)
        self.assertIsNone(second)
        self.assertEqual(engine.calls, 1)

    def test_concurrent_lookups_share_one_connection_attempt(self):
        class SlowEngine:
            def __init__(self):
                self.calls = 0
                self.client = SimpleNamespace(
                    is_user_authorized=AsyncMock(return_value=True)
                )

            async def get_client(self):
                self.calls += 1
                await asyncio.sleep(0.01)
                return self.client

        engine = SlowEngine()

        async def scenario():
            return await asyncio.gather(
                *(tg_avatars._get_tg_client({"tg_osint": engine}) for _ in range(5))
            )

        clients = asyncio.run(scenario())
        self.assertTrue(all(client is engine.client for client in clients))
        self.assertEqual(engine.calls, 1)

    def test_legacy_engine_uses_existing_authorized_client(self):
        client = SimpleNamespace(is_user_authorized=AsyncMock(return_value=True))
        engine = SimpleNamespace(client=client)
        result = asyncio.run(tg_avatars._get_tg_client({"tg_osint": engine}))
        self.assertIs(result, client)


class AvatarResolutionTests(unittest.TestCase):
    def setUp(self):
        clear_avatar_cache()

    def tearDown(self):
        clear_avatar_cache()

    def test_public_channel_uses_fast_fallback_with_proxy(self):
        proxy = SimpleNamespace(
            get_proxy_url=lambda: "http://127.0.0.1:10808",
            get_proxies_text=lambda: "",
            ui=None,
        )
        with (
            patch.object(
                tg_avatars,
                "fetch_tme_avatar_bytes",
                return_value=PNG_BYTES,
            ) as fetch,
            patch.object(tg_avatars, "_get_tg_client", new=AsyncMock()) as client,
        ):
            uri = asyncio.run(
                resolve_avatar_data_uri(
                    AvatarTarget("channel", "telegram"),
                    {"proxy": proxy},
                )
            )

        self.assertTrue(uri.startswith("data:image/png;base64,"))
        fetch.assert_called_once_with("telegram", "http://127.0.0.1:10808")
        client.assert_not_awaited()

    def test_channel_falls_back_to_mtproto_when_public_page_fails(self):
        expected_uri = "data:image/png;base64," + PNG_B64
        client = object()
        with (
            patch.object(tg_avatars, "fetch_tme_avatar_bytes", return_value=None),
            patch.object(
                tg_avatars, "_get_tg_client", new=AsyncMock(return_value=client)
            ),
            patch.object(
                tg_avatars,
                "_resolve_via_mtproto",
                new=AsyncMock(return_value=expected_uri),
            ) as mtproto,
        ):
            uri = asyncio.run(
                resolve_avatar_data_uri(AvatarTarget("group", "private_group"), {})
            )

        self.assertEqual(uri, expected_uri)
        mtproto.assert_awaited_once()
        called_client, called_target = mtproto.await_args.args
        self.assertIs(called_client, client)
        self.assertEqual(called_target, AvatarTarget("group", "private_group"))

    def test_numeric_entity_resolves_via_marked_channel_id(self):
        entity = SimpleNamespace(id=1234567890)
        calls = []

        class PrivateClient:
            async def get_entity(self, identifier):
                calls.append(identifier)
                if identifier == -1001234567890:
                    return entity
                raise ValueError("not found")

        target = extract_avatar_target(
            "Telegram Channel", "Private", "id: 1234567890", []
        )
        resolved = asyncio.run(tg_avatars._resolve_entity(PrivateClient(), target))

        self.assertIs(resolved, entity)
        self.assertEqual(calls, [-1001234567890])

    def test_positive_group_id_falls_back_to_basic_chat_marking(self):
        entity = SimpleNamespace(id=555)
        calls = []

        class GroupClient:
            async def get_entity(self, identifier):
                calls.append(identifier)
                if identifier == -555:
                    return entity
                raise ValueError("not found")

        target = AvatarTarget("group", "555")
        resolved = asyncio.run(tg_avatars._resolve_entity(GroupClient(), target))

        self.assertIs(resolved, entity)
        self.assertEqual(calls, [-100555, -555])

    def test_private_numeric_channel_skips_public_fallback(self):
        expected_uri = "data:image/png;base64," + PNG_B64
        with (
            patch.object(tg_avatars, "fetch_tme_avatar_bytes") as fetch,
            patch.object(
                tg_avatars, "_get_tg_client", new=AsyncMock(return_value=object())
            ),
            patch.object(
                tg_avatars,
                "_resolve_via_mtproto",
                new=AsyncMock(return_value=expected_uri),
            ),
        ):
            for identifier in ("1234567890", "-100123456"):
                with self.subTest(identifier=identifier):
                    uri = asyncio.run(
                        resolve_avatar_data_uri(AvatarTarget("channel", identifier), {})
                    )
                    self.assertEqual(uri, expected_uri)

        fetch.assert_not_called()

    def test_sticker_set_preview_uses_mtproto_thumbnail(self):
        client = object()
        with (
            patch.object(tg_avatars, "fetch_tme_avatar_bytes") as fetch,
            patch.object(
                tg_avatars, "_get_tg_client", new=AsyncMock(return_value=client)
            ),
            patch(
                "src.modules.tg_transforms.sticker_set_preview_b64",
                new=AsyncMock(return_value=PNG_B64),
            ) as preview,
        ):
            uri = asyncio.run(
                resolve_avatar_data_uri(AvatarTarget("sticker", "CutePack"), {})
            )

        self.assertTrue(uri.startswith("data:image/png;base64,"))
        fetch.assert_not_called()
        preview.assert_awaited_once_with(client, "CutePack")

    def test_schedule_deduplicates_in_flight_requests_and_caches_result(self):
        expected_uri = "data:image/png;base64," + PNG_B64
        target = AvatarTarget("channel", "telegram")
        calls = []

        async def fake_resolve(requested_target, modules):
            calls.append(requested_target)
            await asyncio.sleep(0)
            return expected_uri

        async def scenario():
            results = []
            with patch.object(tg_avatars, "resolve_avatar_data_uri", new=fake_resolve):
                self.assertTrue(schedule_avatar_fetch(target, {}, results.append))
                self.assertTrue(schedule_avatar_fetch(target, {}, results.append))
                await asyncio.sleep(0)
                await asyncio.sleep(0)
                self.assertEqual(results, [expected_uri, expected_uri])

                self.assertTrue(schedule_avatar_fetch(target, {}, results.append))
                await asyncio.sleep(0)
                self.assertEqual(results, [expected_uri, expected_uri, expected_uri])

        asyncio.run(scenario())
        self.assertEqual(calls, [target])

    def test_schedule_does_not_retry_negative_result_immediately(self):
        target = AvatarTarget("channel", "missing_channel")
        calls = []

        async def fake_resolve(requested_target, modules):
            calls.append(requested_target)
            return None

        async def scenario():
            with patch.object(tg_avatars, "resolve_avatar_data_uri", new=fake_resolve):
                self.assertTrue(schedule_avatar_fetch(target, {}, lambda uri: None))
                await asyncio.sleep(0)
                await asyncio.sleep(0)
                self.assertFalse(schedule_avatar_fetch(target, {}, lambda uri: None))

        asyncio.run(scenario())
        self.assertEqual(calls, [target])


if __name__ == "__main__":
    unittest.main()
