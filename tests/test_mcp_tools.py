"""Unit tests for the Reddit and merged-username MCP tools.

The archive engines are replaced with in-memory fakes so the suite stays
network free.
"""

import asyncio
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import requests

import src.skyfall_mcp_server as mcp_mod

EXPECTED_TOOL_COUNT = 184

NEW_TOOLS = [
    "skyfall_domain_whois_history",
    "skyfall_reverse_whois",
    "skyfall_domain_dns_history",
    "skyfall_domain_timeline",
    "skyfall_ip_security",
    "skyfall_username_merged",
    "skyfall_reddit_report",
    "skyfall_reddit_posts",
    "skyfall_reddit_comments",
    "skyfall_reddit_removed",
    "skyfall_reddit_identifiers",
    "skyfall_reddit_activity",
    "skyfall_reddit_affiliations",
    "skyfall_reddit_archive_search",
    "skyfall_graph_build",
    "skyfall_graph_layout",
    "skyfall_graph_find_duplicates",
    "skyfall_graph_merge_duplicates",
    "skyfall_mac_vendor",
    "skyfall_wifi_database_search",
    # Domain/IP extras
    "skyfall_domain_cookies",
    "skyfall_domain_cert_transparency",
    "skyfall_domain_hosts",
    "skyfall_ip_ip2location",
    "skyfall_reverse_whois_query",
    # Shodan
    "skyfall_shodan_info",
    "skyfall_shodan_my_ip",
    "skyfall_shodan_host",
    "skyfall_shodan_search",
    "skyfall_shodan_count",
    "skyfall_shodan_facets",
    "skyfall_shodan_filters",
    "skyfall_shodan_tokens",
    "skyfall_shodan_queries",
    "skyfall_shodan_domain_info",
    "skyfall_shodan_honeyscore",
    "skyfall_shodan_exploits",
    "skyfall_shodan_exploits_count",
    "skyfall_shodan_scan",
    "skyfall_shodan_scan_status",
    "skyfall_shodan_scans",
    "skyfall_shodan_alerts",
    "skyfall_shodan_create_alert",
    "skyfall_shodan_delete_alert",
    "skyfall_shodan_edit_alert",
    "skyfall_shodan_alert_triggers",
    "skyfall_shodan_add_alert_notifier",
    "skyfall_shodan_remove_alert_notifier",
    "skyfall_shodan_catalog",
    # Camera inventory / Wi-Fi map
    "skyfall_camera_inventory",
    "skyfall_wifi_map_search",
    "skyfall_wifi_map_bbox",
    "skyfall_wifi_map_ssid",
    "skyfall_wifi_map_world",
    # Social
    "skyfall_bluesky_profile",
    "skyfall_bluesky_search",
    "skyfall_mastodon_lookup",
    "skyfall_mastodon_search",
    # Leaks
    "skyfall_leakcheck",
    "skyfall_hibp",
    "skyfall_dehashed",
    # Geo / archive
    "skyfall_geo_report",
    "skyfall_archive_availability",
    "skyfall_archive_today",
    "skyfall_archive_check",
    # Telegram
    "skyfall_telegram_id_by_username",
    "skyfall_telegram_username_by_id",
    "skyfall_telegram_username_by_bot_token",
    "skyfall_telegram_analyzer_channels",
    "skyfall_telegram_analyzer_graph",
    "skyfall_telegram_analyzer_run",
    "skyfall_telegram_analyzer_start",
    "skyfall_telegram_downloader_run",
    "skyfall_telegram_downloader_start",
    "skyfall_telegram_avatars_run",
    "skyfall_telegram_avatars_start",
    "skyfall_telegram_jobs",
    "skyfall_telegram_job",
    "skyfall_telegram_job_cancel",
    # IP Logger
    "skyfall_ip_logger_templates",
    "skyfall_ip_logger_select_template",
    "skyfall_ip_logger_start",
    "skyfall_ip_logger_stop",
    "skyfall_ip_logger_status",
    "skyfall_ip_logger_hits",
    # Proxy / downloads
    "skyfall_proxy_list",
    "skyfall_proxy_get",
    "skyfall_proxy_save",
    "skyfall_system_proxy_get",
    "skyfall_download",
    # Metadata
    "skyfall_metadata_formats",
    "skyfall_metadata_remove",
    # Dorking
    "skyfall_dork_categories",
    "skyfall_dork_category",
    # Graph transforms
    "skyfall_graph_transforms",
    "skyfall_graph_run_transform",
    # Cases / settings
    "skyfall_case_create",
    "skyfall_case_save",
    "skyfall_case_read",
    "skyfall_case_current",
    "skyfall_case_open",
    "skyfall_case_results",
    "skyfall_case_search",
    "skyfall_case_note_add",
    "skyfall_case_notes",
    "skyfall_case_timeline",
    "skyfall_case_export",
    "skyfall_settings_get",
    "skyfall_settings_set",
]


class FakeReddit:
    def __init__(self, **kwargs):
        pass

    async def full_report(self, username, **kwargs):
        report = {
            "username": username,
            "items": [
                {"id": "1", "kind": "posts", "title": "hello"},
                {"id": "2", "kind": "comments", "text": "hi"},
            ],
            "totals": {"posts": 1, "comments": 1},
            "identifiers": ["email:a@b.com"],
            "top_subreddits": [{"subreddit": "python", "items": 1}],
        }
        return report, ["archive slow"]

    async def search_archive(self, **kwargs):
        return [{"id": "1", "title": "hit", "status": "live"}]


class McpToolRegistryTest(unittest.TestCase):
    def test_tool_count(self):
        tools = asyncio.run(mcp_mod.mcp.list_tools())
        self.assertEqual(len(tools), EXPECTED_TOOL_COUNT)

    def test_settings_api_exposes_optional_mcp_auth_preference(self):
        self.assertIn("mcp_auth_required", mcp_mod._SETTINGS_KEYS)
        self.assertTrue(mcp_mod._SETTINGS_DEFAULTS["mcp_auth_required"])
        settings = json.loads(mcp_mod.skyfall_settings_get())
        self.assertIsInstance(settings["mcp_auth_required"], bool)

    def test_authentication_is_enabled_by_default(self):
        self.assertIsNotNone(mcp_mod.mcp.settings.auth)
        self.assertTrue(mcp_mod.mcp.settings.auth.validate_token_resource)
        verifier = mcp_mod.mcp._token_verifier
        self.assertIsInstance(verifier, mcp_mod._StaticTokenVerifier)
        token = asyncio.run(verifier.verify_token(mcp_mod._MCP_TOKEN))
        self.assertIsNotNone(token)
        self.assertEqual(
            token.resource.rstrip("/"),
            str(mcp_mod.mcp.settings.auth.resource_server_url).rstrip("/"),
        )
        self.assertIsNone(asyncio.run(verifier.verify_token("invalid-token")))

    def test_authentication_can_be_disabled_and_reenabled(self):
        try:
            mcp_mod._configure_auth(False, "127.0.0.1", 9877)
            self.assertIsNone(mcp_mod.mcp.settings.auth)
            self.assertIsNone(mcp_mod.mcp._token_verifier)
        finally:
            mcp_mod._configure_auth(True, "127.0.0.1", 9877)
        self.assertIsNotNone(mcp_mod.mcp.settings.auth)
        self.assertIsInstance(mcp_mod.mcp._token_verifier, mcp_mod._StaticTokenVerifier)

    def test_no_auth_is_limited_to_loopback_hosts(self):
        for host in ("127.0.0.1", "::1", "localhost"):
            with self.subTest(host=host):
                self.assertTrue(mcp_mod._is_loopback_host(host))
        for host in ("0.0.0.0", "192.0.2.1", "example.com"):
            with self.subTest(host=host):
                self.assertFalse(mcp_mod._is_loopback_host(host))

    def test_new_tools_registered(self):
        names = {t.name for t in asyncio.run(mcp_mod.mcp.list_tools())}
        for name in NEW_TOOLS:
            self.assertIn(name, names)


class InvestigationPathTest(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        base = Path(self.temp_dir.name)
        self.case_root = base / "case"
        self.case_root.mkdir()
        (self.case_root / "evidence.txt").write_text("evidence", encoding="utf-8")
        self.outside_file = base / "outside.txt"
        self.outside_file.write_text("outside", encoding="utf-8")

        env_patch = patch.dict(
            os.environ,
            {"SKYFALL_MCP_INVESTIGATION_ROOT": str(self.case_root)},
        )
        env_patch.start()
        self.addCleanup(env_patch.stop)

    def test_accepts_regular_file_inside_root(self):
        resolved = mcp_mod._resolve_investigation_file("evidence.txt")
        self.assertEqual(resolved, (self.case_root / "evidence.txt").resolve())

    def test_rejects_relative_traversal(self):
        with self.assertRaises(PermissionError):
            mcp_mod._resolve_investigation_file("../outside.txt")

    def test_rejects_absolute_path_outside_root(self):
        with self.assertRaises(PermissionError):
            mcp_mod._resolve_investigation_file(str(self.outside_file))

    def test_rejects_symlink_escape(self):
        link = self.case_root / "escape.txt"
        try:
            link.symlink_to(self.outside_file)
        except (NotImplementedError, OSError) as exc:
            self.skipTest(f"Symlinks are unavailable: {exc}")

        with self.assertRaises(PermissionError):
            mcp_mod._resolve_investigation_file("escape.txt")


class RedditToolTest(unittest.TestCase):
    def setUp(self):
        mcp_mod._REDDIT_CACHE.clear()

    def tearDown(self):
        mcp_mod._REDDIT_CACHE.clear()

    def test_report_drops_raw_items(self):
        with patch("src.modules.reddit_osint.RedditOsint", FakeReddit):
            out = asyncio.run(mcp_mod.skyfall_reddit_report("alice"))
        data = json.loads(out)
        self.assertEqual(data["username"], "alice")
        self.assertNotIn("items", data)
        self.assertEqual(data["errors"], ["archive slow"])

    def test_posts_filter(self):
        with patch("src.modules.reddit_osint.RedditOsint", FakeReddit):
            out = asyncio.run(mcp_mod.skyfall_reddit_posts("alice"))
        data = json.loads(out)
        self.assertEqual(data["count"], 1)
        self.assertEqual(data["posts"][0]["id"], "1")

    def test_identifiers(self):
        with patch("src.modules.reddit_osint.RedditOsint", FakeReddit):
            out = asyncio.run(mcp_mod.skyfall_reddit_identifiers("alice"))
        data = json.loads(out)
        self.assertEqual(data["identifiers"], ["email:a@b.com"])

    def test_archive_search(self):
        with patch("src.modules.reddit_osint.RedditOsint", FakeReddit):
            out = asyncio.run(mcp_mod.skyfall_reddit_archive_search("python"))
        data = json.loads(out)
        self.assertEqual(data["count"], 1)
        self.assertEqual(data["results"][0]["title"], "hit")

    def test_cache_reuses_report(self):
        calls = {"n": 0}

        class CountingReddit(FakeReddit):
            async def full_report(self, username, **kwargs):
                calls["n"] += 1
                return await super().full_report(username, **kwargs)

        with patch("src.modules.reddit_osint.RedditOsint", CountingReddit):
            asyncio.run(mcp_mod.skyfall_reddit_report("alice"))
            asyncio.run(mcp_mod.skyfall_reddit_activity("alice"))
        self.assertEqual(calls["n"], 1)


class MergedUsernameToolTest(unittest.TestCase):
    def test_merges_both_engines(self):
        from src.modules.username_search import UsernameSearch as RealSherlock

        class Sherlock:
            Status = RealSherlock.Status

            async def acheck(self, username):
                return [
                    {
                        "site": "GitHub",
                        "url_user": "https://github.com/alice",
                        "status": self.Status.CLAIMED,
                    }
                ]

        class Maigret:
            async def search_and_report_structured(self, username):
                return "", [
                    {
                        "site": "GitHub",
                        "url_user": "https://github.com/alice",
                        "status": "Claimed",
                    }
                ]

        with (
            patch("src.modules.username_search.UsernameSearch", Sherlock),
            patch("src.modules.maigret_search.MaigretSearch", Maigret),
        ):
            out = asyncio.run(mcp_mod.skyfall_username_merged("alice"))
        data = json.loads(out)
        self.assertEqual(data["confirmed_count"], 1)
        self.assertEqual(data["confirmed"][0]["site"], "GitHub")


class UserDatabaseMcpToolTest(unittest.TestCase):
    def test_wifi_search_uses_configured_database_and_omits_password(self):
        class FakeWigleDb:
            def __init__(self, source):
                self.source = source
                self.error = None

            def by_bssid(self, query, limit=None):
                self.query = query
                self.limit = limit
                return [
                    {
                        "id": "row-1",
                        "ssid": "Office",
                        "bssid": query,
                        "password": "do-not-export",
                        "lat": 1.0,
                        "lng": 2.0,
                    }
                ]

            def by_ssid(self, query, limit=None):
                return []

        with (
            patch.dict(mcp_mod._settings, {"custom_db_wigle": "/tmp/wigle.csv"}),
            patch("src.modules.wigle_db.WigleDb", FakeWigleDb),
        ):
            data = json.loads(mcp_mod.skyfall_wifi_database_search("aa:bb:cc:dd:ee:ff"))

        self.assertEqual(data["count"], 1)
        self.assertEqual(data["source"], "configured_wigle_db")
        self.assertNotIn("password", data["hotspots"][0])

    def test_wifi_search_requires_configured_database(self):
        with patch.dict(mcp_mod._settings, {"custom_db_wigle": ""}):
            data = json.loads(mcp_mod.skyfall_wifi_database_search("aa:bb:cc:dd:ee:ff"))
        self.assertIn("error", data)

    def test_mac_vendor_normalizes_address(self):
        with patch(
            "requests.get",
            return_value=SimpleNamespace(
                text="Example Inc.", raise_for_status=lambda: None
            ),
        ) as get:
            data = json.loads(mcp_mod.skyfall_mac_vendor("AA-BB-CC-DD-EE-FF"))
        self.assertEqual(
            get.call_args.args[0], "https://api.macvendors.com/aa:bb:cc:dd:ee:ff"
        )
        self.assertEqual(data["mac"], "aa:bb:cc:dd:ee:ff")
        self.assertEqual(data["vendor"], "Example Inc.")

    def test_mac_vendor_rejects_invalid_address(self):
        with patch("requests.get") as get_vendor:
            data = json.loads(mcp_mod.skyfall_mac_vendor("not-a-mac"))
        self.assertIn("error", data)
        get_vendor.assert_not_called()

    def test_mac_vendor_reports_request_errors(self):
        with patch("requests.get", side_effect=requests.Timeout("offline")):
            data = json.loads(mcp_mod.skyfall_mac_vendor("aa:bb:cc:dd:ee:ff"))
        self.assertIn("error", data)

    def test_module_resource_lists_new_tools(self):
        data = mcp_mod.resource_modules()
        self.assertIn("skyfall_wifi_database_search", data)
        self.assertIn("skyfall_mac_vendor", data)
        self.assertIn("Domain/IP Analysis", data)
        self.assertIn("Shodan", data)
        self.assertIn("Telegram", data)


if __name__ == "__main__":
    unittest.main()
