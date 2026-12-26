import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from src.modules.tg.session import (
    SESSION_NAME,
    default_session_dir,
    resolve_session_dir,
    session_file_path,
)
from src.modules.tg_osint import TgOSINT


class FakeSentCode:
    phone_code_hash = "test-hash"


class FakeTelegramClient:
    def __init__(self):
        self.connected = False
        self.authorized = False
        self.sign_in_args = None
        self.require_password = False

    def is_connected(self):
        return self.connected

    async def connect(self):
        self.connected = True

    async def disconnect(self):
        self.connected = False

    async def is_user_authorized(self):
        return self.authorized

    async def send_code_request(self, phone):
        self.phone = phone
        return FakeSentCode()

    async def sign_in(self, *args, **kwargs):
        self.sign_in_args = (args, kwargs)
        if kwargs.get("code") and self.require_password:
            from src.modules.tg_osint import SessionPasswordNeededError

            raise SessionPasswordNeededError
        self.authorized = True

    async def get_me(self):
        return type("User", (), {"username": "skyfall_test"})()


class TelegramSessionTests(unittest.TestCase):
    def test_features_resolve_to_the_shared_skyfall_session(self):
        self.assertEqual(default_session_dir().name, ".skyfall")
        self.assertEqual(
            resolve_session_dir({"path": "case-specific-data"}),
            str(default_session_dir()),
        )
        self.assertEqual(
            resolve_session_dir({"session_path": "explicit-session"}),
            "explicit-session",
        )

    def test_session_filename_is_stable(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            self.assertEqual(
                Path(session_file_path(temp_dir)),
                Path(temp_dir) / SESSION_NAME,
            )

    def test_phone_login_uses_the_shared_client_and_authorizes_it(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            engine = TgOSINT(
                {
                    "api_id": "12345",
                    "api_hash": "hash",
                    "session_path": temp_dir,
                }
            )
            client = FakeTelegramClient()
            client_paths = []
            engine._build_client = lambda path, _api_id, _api_hash: (
                client_paths.append(path) or client
            )

            async def setup_proxy():
                engine._proxy_ready = True

            engine._setup_proxy = setup_proxy

            async def login():
                already_authorized = await engine.request_login_code("+15551234567")
                account = await engine.complete_login("12345")
                return already_authorized, account

            already_authorized, account = asyncio.run(login())

            self.assertFalse(already_authorized)
            self.assertEqual(client.phone, "+15551234567")
            self.assertTrue(client.authorized)
            self.assertEqual(account.username, "skyfall_test")
            self.assertEqual(client_paths, [str(Path(temp_dir) / SESSION_NAME)])

    def test_phone_login_can_finish_two_step_verification(self):
        class PasswordRequiredError(Exception):
            pass

        with tempfile.TemporaryDirectory() as temp_dir:
            engine = TgOSINT(
                {
                    "api_id": "12345",
                    "api_hash": "hash",
                    "session_path": temp_dir,
                }
            )
            client = FakeTelegramClient()
            client.connected = True
            client.require_password = True
            engine.client = client
            engine._login_phone = "+15551234567"
            engine._login_phone_code_hash = "test-hash"

            async def setup_proxy():
                engine._proxy_ready = True

            engine._setup_proxy = setup_proxy

            async def login():
                with mock.patch(
                    "src.modules.tg_osint.SessionPasswordNeededError",
                    PasswordRequiredError,
                ):
                    with self.assertRaises(PasswordRequiredError):
                        await engine.complete_login("12345")
                    account = await engine.complete_login("12345", "two-step")
                return account

            account = asyncio.run(login())

            self.assertEqual(account.username, "skyfall_test")
            self.assertEqual(client.sign_in_args[1], {"password": "two-step"})


if __name__ == "__main__":
    unittest.main()
