from __future__ import annotations

import asyncio
from pathlib import Path

from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
)
from telethon.errors import SessionPasswordNeededError

from src.modules.tg.session import session_file_path


class TgLoginDialog(QDialog):
    """Interactive phone-code login for SkyFall's shared Telethon session."""

    def __init__(self, parent, tg_osint):
        super().__init__(parent)
        self.tg_osint = tg_osint
        self.setWindowTitle("Telegram sign in")
        self.setMinimumWidth(420)

        layout = QVBoxLayout(self)
        self.status = QLabel(f"Session file: {Path(session_file_path())}")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)

        self.phone = QLineEdit()
        self.phone.setPlaceholderText("Phone number with country code")
        layout.addWidget(self.phone)

        self.code = QLineEdit()
        self.code.setPlaceholderText("Code from Telegram")
        self.code.setEnabled(False)
        layout.addWidget(self.code)

        self.password = QLineEdit()
        self.password.setPlaceholderText("Two-step verification password (if enabled)")
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.password.setEnabled(False)
        layout.addWidget(self.password)

        buttons = QHBoxLayout()
        self.send_code_button = QPushButton("Send code")
        self.sign_in_button = QPushButton("Sign in")
        self.sign_in_button.setEnabled(False)
        buttons.addWidget(self.send_code_button)
        buttons.addWidget(self.sign_in_button)
        layout.addLayout(buttons)

        self.send_code_button.clicked.connect(
            lambda: asyncio.ensure_future(self._request_code())
        )
        self.sign_in_button.clicked.connect(
            lambda: asyncio.ensure_future(self._complete_login())
        )

    def _set_busy(self, busy: bool):
        closing = self.sign_in_button.text() == "Close"
        self.send_code_button.setEnabled(not busy)
        self.sign_in_button.setEnabled(not busy and (self.code.isEnabled() or closing))
        self.phone.setEnabled(not busy and not self.code.isEnabled() and not closing)

    async def _request_code(self):
        self._set_busy(True)
        self.status.setText("Requesting a Telegram sign-in code…")
        try:
            already_authorized = await self.tg_osint.request_login_code(
                self.phone.text()
            )
            if already_authorized:
                await self._show_authorized()
                return
            self.code.setEnabled(True)
            self.password.setEnabled(True)
            self.send_code_button.hide()
            self.sign_in_button.setEnabled(True)
            self.status.setText(
                "Code sent. Enter it below; if Telegram asks for two-step "
                "verification, also enter your password."
            )
        except Exception as exc:
            self.status.setText(f"Could not request a code: {exc}")
        finally:
            self._set_busy(False)

    async def _complete_login(self):
        self._set_busy(True)
        self.status.setText("Checking the sign-in code…")
        try:
            await self.tg_osint.complete_login(
                self.code.text(), self.password.text() or None
            )
            await self._show_authorized()
        except SessionPasswordNeededError:
            self.password.setFocus()
            self.status.setText(
                "Two-step verification is enabled. Enter the account password."
            )
        except Exception as exc:
            self.status.setText(f"Sign in failed: {exc}")
        finally:
            self._set_busy(False)

    async def _show_authorized(self):
        client = self.tg_osint.client
        me = await client.get_me() if client is not None else None
        username = getattr(me, "username", None)
        label = f"@{username}" if username else getattr(me, "first_name", "account")
        session_dir = Path(session_file_path()).parent
        self.status.setText(f"Signed in as {label}. Session saved in {session_dir}.")
        self.send_code_button.hide()
        self.sign_in_button.setText("Close")
        self.sign_in_button.setEnabled(True)
        self.sign_in_button.clicked.disconnect()
        self.sign_in_button.clicked.connect(self.accept)


def setup_tg_login_connectors(ui, tg_osint, proxy=None):
    section = getattr(ui, "downloaderSettingsSection", None)
    if section is None or section.layout() is None:
        return None

    button = QPushButton("Sign in to Telegram", section)
    section.layout().insertWidget(0, button)
    dialog = None

    def open_dialog():
        nonlocal dialog
        if proxy is not None:
            proxy_url = proxy.get_proxy_url()
            tg_osint.set_proxy(proxy_url, use_proxy=bool(proxy_url))
        if dialog is None:
            dialog = TgLoginDialog(ui, tg_osint)
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()

    button.clicked.connect(open_dialog)
    ui.telegramLoginButton = button
    return button


__all__ = ["TgLoginDialog", "setup_tg_login_connectors"]
