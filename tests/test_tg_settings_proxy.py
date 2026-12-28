"""Offline tests for Telegram settings, login wiring and proxy handling."""

from __future__ import annotations

import asyncio
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtUiTools import QUiLoader
from PySide6.QtWidgets import QApplication

import main as main_module
import src.modules.tg.proxy as tg_proxy
import src.modules.tg_transforms as tg_transforms
from src.controllers import settings_controller
from src.controllers.proxy_controller import Proxy
from src.controllers.tg_downloader_controller import TgDownloaderController
from src.controllers.tg_login_controller import (
    TgLoginDialog,
    setup_tg_login_connectors,
    sync_login_context,
)
from src.modules.tg.session import session_file_path
from src.modules.tg_downloader import TgDownloader
from src.modules.tg_osint import TgOSINT
from src.ui.tg_settings_tab import (
    augment_settings_tabs,
    telegram_session_status_text,
    update_telegram_session_status,
)
from src.ui.theme import apply_theme

_app = QApplication.instance() or QApplication([])
ROOT = Path(__file__).resolve().parents[1]
UI_FILE = ROOT / "resources" / "form.ui"


def _load_ui():
    return QUiLoader().load(str(UI_FILE))


class FakeCheck:
    def __init__(self, checked=False):
        self._checked = checked

    def isChecked(self):  # noqa: N802 - mirrors the Qt API
        return self._checked

    def setChecked(self, checked):  # noqa: N802 - mirrors the Qt API
        self._checked = bool(checked)


class FakeLineEdit:
    def __init__(self, text=""):
        self._text = text

    def text(self):
        return self._text

    def setText(self, text):  # noqa: N802 - mirrors the Qt API
        self._text = text


class FakePlainText:
    def __init__(self, text=""):
        self._text = text

    def toPlainText(self):  # noqa: N802 - mirrors the Qt API
        return self._text

    def setPlainText(self, text):  # noqa: N802 - mirrors the Qt API
        self._text = text


class FakeValue:
    def __init__(self, value):
        self._value = value

    def value(self):
        return self._value


class TelegramSettingsTabTests(unittest.TestCase):
    def tearDown(self):
        apply_theme("dark", font_size=10, app=_app)

    def test_runtime_tab_moves_telegram_fields_without_renaming(self):
        ui = _load_ui()
        edit_names = (
            "tgApiKeyEdit",
            "telegramApiHashEdit",
            "telegramPhoneEdit",
        )
        label_names = (
            "label_tgApiKeyEdit",
            "label_telegramApiHashEdit",
            "label_telegramPhoneEdit",
        )
        originals = {
            name: getattr(ui, name) for name in (*edit_names, *label_names)
        }
        tabs = ui.settingsTabWidget
        original_tab_names = [tabs.tabText(i) for i in range(tabs.count())]

        tab = augment_settings_tabs(ui)

        self.assertIsNotNone(tab)
        self.assertIs(tab, ui.telegramSettingsTab)
        self.assertEqual(tab.objectName(), "telegramSettingsTab")
        self.assertEqual(tabs.count(), len(original_tab_names) + 1)
        self.assertEqual(tabs.tabText(tabs.indexOf(tab)), "Telegram")
        self.assertEqual(
            [tabs.tabText(i) for i in range(tabs.count() - 1)],
            original_tab_names,
        )

        for name, widget in originals.items():
            self.assertIs(getattr(ui, name), widget)
            self.assertTrue(tab.isAncestorOf(widget))
        self.assertEqual(originals["label_tgApiKeyEdit"].text(), "Telegram API ID")
        self.assertEqual(
            originals["label_telegramApiHashEdit"].text(), "Telegram API HASH"
        )
        self.assertEqual(
            originals["label_telegramPhoneEdit"].text(), "Telegram Phone Number"
        )

        old_layout = ui.apiKeysScrollContainer.layout()
        for name in edit_names:
            self.assertEqual(old_layout.indexOf(originals[name]), -1)
        self.assertIs(
            old_layout.itemAtPosition(0, 1).widget(),
            ui.label_intelligentXApiKeyEdit,
        )
        self.assertIs(
            old_layout.itemAtPosition(0, 2).widget(),
            ui.intelligentXApiKeyEdit,
        )
        self.assertIs(
            old_layout.itemAtPosition(24, 2).widget(),
            ui.redditClientSecretEdit,
        )
        self.assertIsNone(old_layout.itemAtPosition(27, 1))

        self.assertIsNotNone(ui.telegramSessionStatusLabel)
        self.assertIn("Session file:", ui.telegramSessionStatusLabel.text())
        self.assertIsNotNone(ui.telegramCreateSessionButton)
        self.assertEqual(
            ui.telegramCreateSessionButton.text(), "Create / sign in session"
        )

        self.assertIs(augment_settings_tabs(ui), tab)
        self.assertEqual(tabs.count(), len(original_tab_names) + 1)

    def test_settings_persist_moved_telegram_fields_and_proxy_checks(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        config_file = Path(temp_dir.name) / "settings.json"
        with (
            mock.patch.object(settings_controller, "CONFIG_FILE", config_file),
            mock.patch.object(settings_controller, "ensure_config_dir"),
            mock.patch.object(settings_controller, "restrict_file"),
            mock.patch.object(
                settings_controller,
                "encrypt_settings",
                side_effect=lambda data: data,
            ),
            mock.patch.object(
                settings_controller,
                "decrypt_settings",
                side_effect=lambda data: data,
            ),
        ):
            ui = _load_ui()
            augment_settings_tabs(ui)
            settings = settings_controller.Settings(ui)
            ui.tgApiKeyEdit.setText("12345")
            ui.telegramApiHashEdit.setText("telegram-hash")
            ui.telegramPhoneEdit.setText("+15551234567")
            ui.useSystemProxyCheck.setChecked(True)
            ui.telegramUseProxyCheck.setChecked(True)

            self.assertTrue(settings.save())

            saved = json.loads(config_file.read_text(encoding="utf-8"))
            self.assertEqual(saved["tg_api_key"], "12345")
            self.assertEqual(saved["telegram_api_hash"], "telegram-hash")
            self.assertEqual(saved["telegram_phone"], "+15551234567")
            self.assertTrue(saved["use_system_proxy"])
            self.assertTrue(saved["telegram_use_proxy"])

            reloaded_ui = _load_ui()
            reloaded_tab = augment_settings_tabs(reloaded_ui)
            reloaded = settings_controller.Settings(reloaded_ui)
            self.assertEqual(reloaded.tg_api_key, "12345")
            self.assertEqual(reloaded_ui.tgApiKeyEdit.text(), "12345")
            self.assertEqual(
                reloaded_ui.telegramApiHashEdit.text(), "telegram-hash"
            )
            self.assertEqual(
                reloaded_ui.telegramPhoneEdit.text(), "+15551234567"
            )
            self.assertTrue(reloaded_ui.useSystemProxyCheck.isChecked())
            self.assertTrue(reloaded_ui.telegramUseProxyCheck.isChecked())
            self.assertTrue(
                reloaded_tab.isAncestorOf(reloaded_ui.telegramPhoneEdit)
            )
            self.assertEqual(reloaded.telegram_phone, "+15551234567")

    def test_session_status_tracks_shared_session_file(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        engine = SimpleNamespace(session_path=temp_dir.name)
        path = Path(session_file_path(temp_dir.name))

        self.assertIn("not created yet", telegram_session_status_text(engine))
        ui = _load_ui()
        augment_settings_tabs(ui)
        update_telegram_session_status(ui, engine)
        self.assertIn(str(path), ui.telegramSessionStatusLabel.text())

        path.write_text("session", encoding="utf-8")
        self.assertIn("(saved)", telegram_session_status_text(engine))
        update_telegram_session_status(ui, engine)
        self.assertIn("(saved)", ui.telegramSessionStatusLabel.text())


class FakeLoginClient:
    async def get_me(self):
        return SimpleNamespace(username="alice", first_name="Alice")


class FakeLoginEngine:
    def __init__(self, session_path):
        self.session_path = session_path
        self.api_id = "old-id"
        self.api_hash = "old-hash"
        self.phone = "old-phone"
        self.config = {
            "proxy_list": "socks5://old:1080",
            "use_proxy": True,
        }
        self.set_proxy_calls = []
        self.requested = []
        self.completed = []
        self.client = None

    def set_proxy(self, proxy_url, use_proxy=True):
        self.set_proxy_calls.append((proxy_url, use_proxy))
        self.config = {
            "proxy_list": proxy_url or "",
            "use_proxy": bool(use_proxy and proxy_url),
        }

    async def request_login_code(self, phone):
        self.requested.append(phone)
        self.client = FakeLoginClient()
        return False

    async def complete_login(self, code, password=None):
        self.completed.append((code, password))
        self.client = FakeLoginClient()
        return await self.client.get_me()


class FakeProxy:
    def __init__(self, url="socks5://127.0.0.1:1080"):
        self.url = url

    def get_proxy_url(self):
        return self.url

    def get_first_proxy(self):
        return self.url


class TelegramLoginWiringTests(unittest.TestCase):
    def tearDown(self):
        apply_theme("dark", font_size=10, app=_app)

    def test_saved_credentials_prefill_and_session_creation_flow(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        ui = _load_ui()
        augment_settings_tabs(ui)
        ui.tgApiKeyEdit.setText("12345")
        ui.telegramApiHashEdit.setText("hash-value")
        ui.telegramPhoneEdit.setText("+15551234567")
        engine = FakeLoginEngine(temp_dir.name)
        proxy = FakeProxy("socks5://127.0.0.1:1080")
        settings = SimpleNamespace(
            tg_api_key="ignored",
            telegram_api_hash="ignored",
            telegram_phone="ignored",
        )

        button = setup_tg_login_connectors(
            ui, engine, proxy, settings=settings
        )

        self.assertIsNotNone(button)
        self.assertIs(ui.telegramLoginButton, button)
        self.assertEqual(button.text(), "Sign in to Telegram")
        self.assertIn("Session file:", ui.telegramSessionStatusLabel.text())

        ui.telegramCreateSessionButton.click()

        dialogs = ui.findChildren(TgLoginDialog)
        self.assertEqual(len(dialogs), 1)
        dialog = dialogs[0]
        self.assertEqual(dialog.phone.text(), "+15551234567")
        self.assertEqual(engine.api_id, "12345")
        self.assertEqual(engine.api_hash, "hash-value")
        self.assertEqual(engine.phone, "+15551234567")
        self.assertEqual(
            engine.set_proxy_calls, [("socks5://127.0.0.1:1080", True)]
        )

        asyncio.run(dialog._request_code())
        self.assertEqual(engine.requested, ["+15551234567"])
        self.assertTrue(dialog.code.isEnabled())
        self.assertTrue(dialog.sign_in_button.isEnabled())
        self.assertIn("Code sent", dialog.status.text())

        session_file = Path(session_file_path(temp_dir.name))
        session_file.write_text("authorized", encoding="utf-8")
        dialog.code.setText("12345")
        dialog.password.setText("two-step")
        asyncio.run(dialog._complete_login())
        self.assertEqual(engine.completed, [("12345", "two-step")])
        self.assertIn("Signed in as @alice", dialog.status.text())
        self.assertIn("(saved)", ui.telegramSessionStatusLabel.text())
        self.assertEqual(dialog.sign_in_button.text(), "Close")

        dialog._on_sign_in_clicked()
        self.assertEqual(dialog.result(), int(TgLoginDialog.DialogCode.Accepted))

        ui.telegramLoginButton.click()
        self.assertEqual(dialog.sign_in_button.text(), "Sign in")
        self.assertFalse(dialog.sign_in_button.isEnabled())
        self.assertFalse(dialog.code.isEnabled())
        self.assertTrue(dialog.send_code_button.isVisible())
        self.assertEqual(dialog.phone.text(), "+15551234567")
        dialog.close()
        ui.close()

    def test_login_context_falls_back_to_settings_and_skips_unchanged_proxy(self):
        engine = FakeLoginEngine("unused")
        settings = SimpleNamespace(
            tg_api_key="777",
            telegram_api_hash="saved-hash",
            telegram_phone="+15557654321",
        )
        proxy = FakeProxy("socks5://127.0.0.1:1080")
        proxy.url = engine.config["proxy_list"]

        phone = sync_login_context(
            SimpleNamespace(), engine, proxy=proxy, settings=settings
        )

        self.assertEqual(phone, "+15557654321")
        self.assertEqual(engine.api_id, "777")
        self.assertEqual(engine.api_hash, "saved-hash")
        self.assertEqual(engine.phone, "+15557654321")
        self.assertEqual(engine.set_proxy_calls, [])

        proxy.url = "socks5://127.0.0.1:2080"
        phone = sync_login_context(
            SimpleNamespace(), engine, proxy=proxy, settings=settings
        )
        self.assertEqual(phone, "+15557654321")
        self.assertEqual(
            engine.set_proxy_calls, [("socks5://127.0.0.1:2080", True)]
        )


class TelegramProxyHelperTests(unittest.TestCase):
    def test_first_proxy_helpers_and_settings_selection(self):
        self.assertEqual(
            tg_proxy.first_proxy_from_text(
                "\n# comment\n  socks5://first:1080  \nhttp://second:8080\n"
            ),
            "socks5://first:1080",
        )
        self.assertIsNone(tg_proxy.first_proxy_from_text("# comment only\n\n"))

        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        proxy_file = Path(temp_dir.name) / "proxies.txt"
        proxy_file.write_text(
            "# proxies\nsocks5://file-proxy:1080\nhttp://second:8080\n",
            encoding="utf-8",
        )

        self.assertEqual(
            tg_proxy.first_proxy_from_file(proxy_file),
            "socks5://file-proxy:1080",
        )
        self.assertIsNone(
            tg_proxy.first_proxy_from_file(Path(temp_dir.name) / "missing.txt")
        )

        settings = SimpleNamespace(
            use_system_proxy=True, telegram_use_proxy=False
        )
        with (
            mock.patch.object(
                tg_proxy, "default_proxy_file", return_value=proxy_file
            ),
            mock.patch(
                "src.modules.system_proxy.get_system_proxy",
                return_value="http://system-proxy:3128",
            ),
        ):
            self.assertEqual(
                tg_proxy.proxy_url_from_settings(settings),
                "http://system-proxy:3128",
            )

        with (
            mock.patch.object(
                tg_proxy, "default_proxy_file", return_value=proxy_file
            ),
            mock.patch(
                "src.modules.system_proxy.get_system_proxy", return_value=None
            ),
        ):
            self.assertEqual(
                tg_proxy.proxy_url_from_settings(settings),
                "socks5://file-proxy:1080",
            )
            self.assertEqual(
                tg_proxy.proxy_url_from_settings(
                    {"telegram_use_proxy": True}
                ),
                "socks5://file-proxy:1080",
            )
            self.assertEqual(
                tg_proxy.proxy_url_from_settings({"use_system_proxy": True}),
                "socks5://file-proxy:1080",
            )

        with mock.patch.object(
            tg_proxy, "default_proxy_file", return_value=proxy_file
        ):
            self.assertEqual(
                tg_proxy.proxy_url_from_settings(
                    SimpleNamespace(use_system_proxy=False)
                ),
                "socks5://file-proxy:1080",
            )

    def test_proxy_controller_prefers_system_proxy_and_falls_back_to_file(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        proxy_file = Path(temp_dir.name) / "proxies.txt"
        proxy_file.write_text(
            "# comment\nsocks5://file-proxy:1080\nhttp://second:8080\n",
            encoding="utf-8",
        )
        ui = SimpleNamespace(
            useSystemProxyCheck=FakeCheck(False),
            proxyListEdit=FakePlainText(),
        )
        with mock.patch(
            "src.controllers.proxy_controller.PROXY_FILE", proxy_file
        ):
            proxy = Proxy(ui, settings=None)

        self.assertEqual(proxy.get_proxy_url(), "socks5://file-proxy:1080")

        ui.useSystemProxyCheck.setChecked(True)
        with mock.patch(
            "src.modules.system_proxy.get_system_proxy",
            return_value="http://system-proxy:3128",
        ):
            self.assertEqual(
                proxy.get_proxy_url(), "http://system-proxy:3128"
            )
        with mock.patch(
            "src.modules.system_proxy.get_system_proxy", return_value=None
        ):
            self.assertEqual(proxy.get_proxy_url(), "socks5://file-proxy:1080")

        ui.proxyListEdit.setPlainText("# no proxies\n")
        with mock.patch(
            "src.modules.system_proxy.get_system_proxy", return_value=None
        ):
            self.assertIsNone(proxy.get_proxy_url())

    def test_proxy_url_for_and_refresh_engine_proxy(self):
        class FallbackProxy:
            def get_proxy_url(self):
                return None

            def get_first_proxy(self):
                return "http://fallback:8080"

        class RaisingProxy:
            def get_proxy_url(self):
                raise RuntimeError("boom")

            def get_first_proxy(self):
                return "socks5://fallback:1080"

        self.assertEqual(
            tg_proxy.proxy_url_for(FallbackProxy()), "http://fallback:8080"
        )
        self.assertEqual(
            tg_proxy.proxy_url_for(RaisingProxy()), "socks5://fallback:1080"
        )
        self.assertIsNone(tg_proxy.proxy_url_for(None))

        class Engine:
            def __init__(self):
                self.config = {"proxy_list": "", "use_proxy": False}
                self.calls = []

            def set_proxy(self, proxy_url, use_proxy=True):
                self.calls.append((proxy_url, use_proxy))
                self.config = {
                    "proxy_list": proxy_url or "",
                    "use_proxy": bool(use_proxy and proxy_url),
                }

        engine = Engine()
        proxy = FakeProxy("socks5://127.0.0.1:1080")
        self.assertEqual(
            tg_proxy.refresh_engine_proxy(engine, proxy),
            "socks5://127.0.0.1:1080",
        )
        self.assertEqual(
            engine.calls, [("socks5://127.0.0.1:1080", True)]
        )
        tg_proxy.refresh_engine_proxy(engine, proxy)
        self.assertEqual(len(engine.calls), 1)

        proxy.url = None
        tg_proxy.refresh_engine_proxy(engine, proxy)
        self.assertEqual(engine.calls[-1], (None, False))
        self.assertIsNone(tg_proxy.refresh_engine_proxy(engine, None))

    def test_normalize_telegram_proxy_type(self):
        self.assertEqual(
            tg_proxy.normalize_telegram_proxy_type("socks5h"), "socks5"
        )
        self.assertEqual(
            tg_proxy.normalize_telegram_proxy_type("socks4a"), "socks4"
        )
        self.assertEqual(
            tg_proxy.normalize_telegram_proxy_type("https"), "http"
        )
        self.assertEqual(
            tg_proxy.normalize_telegram_proxy_type("unknown"), "socks5"
        )


class TelegramModuleProxyTests(unittest.TestCase):
    def test_osint_and_downloader_ignore_legacy_session_proxy_file(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        resources_dir = Path(temp_dir.name) / "resources"
        resources_dir.mkdir()
        (resources_dir / "proxies.txt").write_text(
            "socks5://legacy:1080\n", encoding="utf-8"
        )
        logs = []

        def log(message):
            logs.append(str(message))

        osint = TgOSINT(
            {
                "api_id": "1",
                "api_hash": "hash",
                "session_path": temp_dir.name,
                "use_proxy": True,
                "proxy_list": "",
            },
            log_callback=log,
        )
        downloader = TgDownloader(
            {
                "api_id": "1",
                "api_hash": "hash",
                "channel": "demo",
                "path": temp_dir.name,
                "session_path": temp_dir.name,
                "use_proxy": True,
                "proxy_list": "",
            },
            log_callback=log,
        )

        with mock.patch(
            "src.modules.tg_osint.get_working_proxy"
        ) as osint_working, mock.patch(
            "src.modules.tg_downloader.get_working_proxy"
        ) as downloader_working:
            asyncio.run(osint._setup_proxy())
            asyncio.run(downloader._setup_proxy())

        osint_working.assert_not_called()
        downloader_working.assert_not_called()
        self.assertEqual(osint.state.proxies, [])
        self.assertEqual(downloader.state.proxies, [])
        self.assertTrue(any("Proxy disabled" in line for line in logs))

    def test_configured_proxy_is_parsed_and_normalized_for_clients(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        proxy_url = "socks5h://user:pass@127.0.0.1:1080"
        osint = TgOSINT(
            {
                "api_id": "1",
                "api_hash": "hash",
                "session_path": temp_dir.name,
                "use_proxy": True,
                "proxy_list": proxy_url,
            },
            log_callback=lambda _message: None,
        )
        with mock.patch(
            "src.modules.tg_osint.get_working_proxy",
            side_effect=lambda proxies, max_attempts=8: proxies[0],
        ):
            asyncio.run(osint._setup_proxy())
        self.assertEqual(
            osint.state.current_proxy,
            ("socks5h", "127.0.0.1", 1080, "user", "pass"),
        )

        captured = {}

        def fake_client(*args, **kwargs):
            captured["args"] = args
            captured["kwargs"] = kwargs
            return object()

        with mock.patch("src.modules.tg_osint.TelegramClient", fake_client):
            osint._build_client("session", "1", "hash")
        self.assertEqual(
            captured["kwargs"]["proxy"],
            {
                "addr": "127.0.0.1",
                "port": 1080,
                "proxy_type": "socks5",
                "username": "user",
                "password": "pass",
            },
        )

        downloader = TgDownloader(
            {
                "api_id": "1",
                "api_hash": "hash",
                "channel": "demo",
                "path": temp_dir.name,
                "session_path": temp_dir.name,
                "use_proxy": True,
                "proxy_list": "https://proxy:8443",
            },
            log_callback=lambda _message: None,
        )
        with mock.patch(
            "src.modules.tg_downloader.get_working_proxy",
            side_effect=lambda proxies, max_attempts=8: proxies[0],
        ):
            asyncio.run(downloader._setup_proxy())
        captured.clear()
        with mock.patch("src.modules.tg_downloader.TelegramClient", fake_client):
            asyncio.run(downloader._create_client("session", "1", "hash"))
        self.assertEqual(
            captured["kwargs"]["proxy"],
            {
                "addr": "proxy",
                "port": 8443,
                "proxy_type": "http",
            },
        )

    def test_transform_connect_refreshes_proxy_before_get_client(self):
        class Engine:
            def __init__(self):
                self.config = {
                    "proxy_list": "",
                    "use_proxy": False,
                }
                self.client = object()
                self.calls = []

            def set_proxy(self, proxy_url, use_proxy=True):
                self.calls.append((proxy_url, use_proxy))
                self.config = {
                    "proxy_list": proxy_url or "",
                    "use_proxy": bool(use_proxy and proxy_url),
                }

            async def get_client(self):
                return self.client

        engine = Engine()
        proxy = FakeProxy("socks5://127.0.0.1:1080")

        client = asyncio.run(
            tg_transforms._connect({"tg_osint": engine, "proxy": proxy})
        )
        self.assertIs(client, engine.client)
        self.assertEqual(
            engine.calls, [("socks5://127.0.0.1:1080", True)]
        )

        asyncio.run(
            tg_transforms._connect({"tg_osint": engine, "proxy": proxy})
        )
        self.assertEqual(len(engine.calls), 1)

    def test_tgscan_uses_proxy_opener_only_when_proxy_is_configured(self):
        payload = {"status": "ok", "result": {"groups": []}}
        proxy_url = "http://127.0.0.1:8080"
        opened = []

        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def read(self):
                return json.dumps(payload).encode("utf-8")

        class FakeOpener:
            def open(self, request, timeout=None):
                opened.append((request, timeout))
                return FakeResponse()

        opener = FakeOpener()

        with (
            mock.patch(
                "src.modules.tg_transforms.urllib.request.urlopen",
                side_effect=AssertionError("urlopen should not be used"),
            ),
            mock.patch(
                "src.modules.tg_transforms.urllib.request.build_opener",
                return_value=opener,
            ) as build_opener,
        ):
            result = tg_transforms.query_tgscan(
                "target",
                api_key="key",
                modules={"proxy": FakeProxy(proxy_url)},
            )

        self.assertIsNotNone(result)
        self.assertEqual(len(opened), 1)
        request, timeout = opened[0]
        self.assertEqual(request.full_url, tg_transforms._TGSCAN_PROD_URL)
        self.assertEqual(request.get_method(), "POST")
        self.assertEqual(request.data, b"query=target")
        self.assertEqual(request.get_header("Api-key"), "key")
        self.assertEqual(timeout, 15.0)
        handler = build_opener.call_args.args[0]
        self.assertEqual(
            handler.proxies, {"http": proxy_url, "https": proxy_url}
        )

        with (
            mock.patch(
                "src.modules.tg_transforms.urllib.request.build_opener"
            ) as build_opener,
            mock.patch(
                "src.modules.tg_transforms.urllib.request.urlopen",
                side_effect=AssertionError("urlopen should not be used"),
            ),
            mock.patch(
                "requests.post",
                return_value=SimpleNamespace(
                    raise_for_status=lambda: None,
                    content=json.dumps(payload).encode("utf-8"),
                ),
            ) as post,
        ):
            result = tg_transforms.query_tgscan(
                "target",
                api_key="key",
                modules={"proxy": FakeProxy("socks5://127.0.0.1:1080")},
            )
        self.assertIsNotNone(result)
        build_opener.assert_not_called()
        post.assert_called_once()
        self.assertEqual(
            post.call_args.kwargs["proxies"],
            {
                "http": "socks5://127.0.0.1:1080",
                "https": "socks5://127.0.0.1:1080",
            },
        )

        with (
            mock.patch.object(
                tg_proxy,
                "default_proxy_file",
                return_value=Path(tempfile.gettempdir())
                / "skyfall-missing-proxies-test.txt",
            ),
            mock.patch(
                "src.modules.tg_transforms.urllib.request.build_opener"
            ) as build_opener,
            mock.patch(
                "src.modules.tg_transforms.urllib.request.urlopen",
                return_value=FakeResponse(),
            ) as urlopen,
        ):
            result = tg_transforms.query_tgscan(
                "target",
                api_key="key",
                settings=SimpleNamespace(use_system_proxy=False),
            )
        self.assertIsNotNone(result)
        urlopen.assert_called_once()
        build_opener.assert_not_called()

    def test_downloader_controller_config_uses_proxy_fallback(self):
        class FallbackOnlyProxy:
            def get_proxy_url(self):
                return None

            def get_first_proxy(self):
                return "socks5://fallback:1080"

        ui = SimpleNamespace(
            tgApiKeyEdit=FakeLineEdit("123"),
            telegramApiHashEdit=FakeLineEdit("hash"),
            telegramUsernameEdit=FakeLineEdit("@demo"),
            telegramCollectMembersCheck=FakeCheck(True),
            telegramCollectLinksCheck=FakeCheck(True),
            telegramDownloadMediaCheck=FakeCheck(True),
            telegramMultiAccCheck=FakeCheck(False),
            telegramBaseDelay=FakeValue(2),
            telegrammembersDelay=FakeValue(3),
            telegramMaxReq=FakeValue(100),
            telegramPause=FakeValue(60),
            telegramUseProxyCheck=FakeCheck(True),
            proxyListEdit=FakePlainText("http://editor:8080\n"),
        )
        controller = TgDownloaderController.__new__(TgDownloaderController)
        controller.ui = ui
        controller.proxy = FallbackOnlyProxy()
        controller.case_manager = None

        config = controller.build_collection_config()

        self.assertEqual(config["proxy_list"], "socks5://fallback:1080")
        self.assertTrue(config["use_proxy"])
        self.assertEqual(config["api_id"], "123")
        self.assertEqual(config["channel"], "@demo")

        controller.proxy = None
        config = controller.build_collection_config()
        self.assertEqual(config["proxy_list"], "http://editor:8080")

        controller.proxy = FallbackOnlyProxy()
        ui.telegramUseProxyCheck.setChecked(False)
        config = controller.build_collection_config()
        self.assertFalse(config["use_proxy"])
        self.assertEqual(config["proxy_list"], "socks5://fallback:1080")

    def test_main_sync_tokens_updates_telegram_credentials_and_proxy(self):
        class DummyGithub:
            _token = ""
            _headers = {}

        class DummyShodan:
            def set_api_key(self, key):
                self.key = key

        class DummyDomain:
            API_KEYS = {}

            def update_threat_keys(self, *keys):
                self.keys = keys

        class DummyMail:
            headers = {}

        class DummyFile:
            def update_api_key(self, key):
                self.key = key

        class DummyBlockchain:
            def _set_env_keys(self, keys):
                self.keys = keys

        class DummyTgOsint:
            def __init__(self):
                self.config = {
                    "proxy_list": "socks5://old:1080",
                    "use_proxy": True,
                }
                self.calls = []

            def set_proxy(self, proxy_url, use_proxy=True):
                self.calls.append((proxy_url, use_proxy))
                self.config = {
                    "proxy_list": proxy_url or "",
                    "use_proxy": bool(use_proxy and proxy_url),
                }

        class DummyTgDownloader:
            def __init__(self):
                self.config = {
                    "proxy_list": "socks5://old:1080",
                    "use_proxy": True,
                }

        class DummyProxy:
            def get_proxy_url(self):
                return "socks5://settings-proxy:1080"

            def get_first_proxy(self):
                return "socks5://settings-proxy:1080"

        window = main_module.MainWindow.__new__(main_module.MainWindow)
        window.githubSearch = DummyGithub()
        window.shodanSearch = DummyShodan()
        window.domainAnalyzer = DummyDomain()
        window.mailSearchEngine = DummyMail()
        window.fileAnalyzer = DummyFile()
        window.blockchainSearch = DummyBlockchain()
        window.proxy = DummyProxy()
        window.ui = SimpleNamespace(telegramUseProxyCheck=FakeCheck(True))
        window.tgOSINT = DummyTgOsint()
        window.tgDownloader = DummyTgDownloader()
        settings = SimpleNamespace(
            github_token="gh",
            shodan_api_key="shodan",
            virustotal_api_key="vt",
            google_safe_api_key="gs",
            ipinfo_api_key="ipinfo",
            intelligent_x_api_key="ix",
            hibp_api_key="hibp",
            trongrid_api_key="tr",
            etherscan_api_key="es",
            bscscan_api_key="bs",
            tonapi_api_key="ton",
            helius_api_key="he",
            tg_api_key="12345",
            telegram_api_hash="hash-value",
            telegram_phone="+15551234567",
        )

        main_module.MainWindow._sync_tokens(window, settings)

        self.assertEqual(window.tgOSINT.api_id, "12345")
        self.assertEqual(window.tgOSINT.api_hash, "hash-value")
        self.assertEqual(window.tgOSINT.phone, "+15551234567")
        self.assertEqual(
            window.tgOSINT.calls,
            [("socks5://settings-proxy:1080", True)],
        )
        self.assertEqual(window.tgDownloader.api_id, "12345")
        self.assertEqual(window.tgDownloader.api_hash, "hash-value")
        self.assertEqual(
            window.tgDownloader.config["proxy_list"],
            "socks5://settings-proxy:1080",
        )
        self.assertTrue(window.tgDownloader.config["use_proxy"])
        self.assertTrue(window.tgDownloader.use_proxy)
        self.assertEqual(
            window.tgDownloader.proxy_list_str,
            "socks5://settings-proxy:1080",
        )


if __name__ == "__main__":
    unittest.main()
