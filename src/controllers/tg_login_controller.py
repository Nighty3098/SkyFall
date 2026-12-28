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

from src.modules.tg.proxy import refresh_engine_proxy
from src.modules.tg.session import session_file_path
from src.ui.tg_settings_tab import update_telegram_session_status


def _read_login_field(ui, widget_name: str, settings, setting_name: str):
    widget = getattr(ui, widget_name, None)
    if widget is not None and hasattr(widget, "text"):
        return str(widget.text() or "").strip(), True
    if settings is not None and hasattr(settings, setting_name):
        value = getattr(settings, setting_name)
        return ("" if value is None else str(value)).strip(), True
    return "", False


def sync_login_context(ui, tg_osint, proxy=None, settings=None) -> str:
    """Sync current API credentials, phone and proxy into the login engine."""
    api_id, has_api_id = _read_login_field(
        ui, "tgApiKeyEdit", settings, "tg_api_key"
    )
    api_hash, has_api_hash = _read_login_field(
        ui, "telegramApiHashEdit", settings, "telegram_api_hash"
    )
    phone, has_phone = _read_login_field(
        ui, "telegramPhoneEdit", settings, "telegram_phone"
    )

    if tg_osint is not None:
        if has_api_id:
            tg_osint.api_id = api_id
        if has_api_hash:
            tg_osint.api_hash = api_hash
        if has_phone:
            tg_osint.phone = phone
        else:
            phone = str(getattr(tg_osint, "phone", "") or "").strip()
        if proxy is not None:
            refresh_engine_proxy(tg_osint, proxy)
    return phone


class TgLoginDialog(QDialog):
    """Interactive phone-code login for SkyFall's shared Telethon session."""

    def __init__(
        self,
        parent,
        tg_osint,
        phone: str = "",
        proxy=None,
        settings=None,
        prepare=None,
    ):
        super().__init__(parent)
        self.tg_osint = tg_osint
        self.proxy = proxy
        self.settings = settings
        self._prepare = prepare
        self.setWindowTitle("Telegram sign in")
        self.setMinimumWidth(420)

        layout = QVBoxLayout(self)
        self._session_dir = getattr(tg_osint, "session_path", None)
        self.status = QLabel(
            f"Session file: {Path(session_file_path(self._session_dir))}"
        )
        self.status.setWordWrap(True)
        layout.addWidget(self.status)

        self.phone = QLineEdit()
        self.phone.setPlaceholderText("Phone number with country code")
        phone_text = str(phone or getattr(tg_osint, "phone", "") or "").strip()
        if phone_text:
            self.phone.setText(phone_text)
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
        self.sign_in_button.clicked.connect(self._on_sign_in_clicked)

    def _on_sign_in_clicked(self):
        if self.sign_in_button.text() == "Close":
            self.accept()
            return
        asyncio.ensure_future(self._complete_login())

    def reset_for_new_login(self, phone: str = ""):
        self.code.clear()
        self.password.clear()
        self.code.setEnabled(False)
        self.password.setEnabled(False)
        self.send_code_button.show()
        self.send_code_button.setEnabled(True)
        self.sign_in_button.setText("Sign in")
        self.sign_in_button.setEnabled(False)
        self.phone.setEnabled(True)
        if phone:
            self.phone.setText(phone)
        self.status.setText(
            f"Session file: {Path(session_file_path(self._session_dir))}"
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
            if callable(self._prepare):
                self._prepare()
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
        session_dir = Path(
            session_file_path(getattr(self.tg_osint, "session_path", None))
        ).parent
        self.status.setText(f"Signed in as {label}. Session saved in {session_dir}.")
        self.send_code_button.hide()
        self.sign_in_button.setText("Close")
        self.sign_in_button.setEnabled(True)
        update_telegram_session_status(self.parent(), self.tg_osint)


def setup_tg_login_connectors(ui, tg_osint, proxy=None, settings=None):
    section = getattr(ui, "downloaderSettingsSection", None)
    button = None
    if section is not None and section.layout() is not None:
        button = QPushButton("Sign in to Telegram", section)
        section.layout().insertWidget(0, button)
        ui.telegramLoginButton = button

    dialog = None

    def prepare_context():
        return sync_login_context(ui, tg_osint, proxy=proxy, settings=settings)

    def open_dialog():
        nonlocal dialog
        phone = prepare_context()
        if dialog is None:
            dialog = TgLoginDialog(
                ui,
                tg_osint,
                phone=phone,
                proxy=proxy,
                settings=settings,
                prepare=prepare_context,
            )
            dialog.accepted.connect(
                lambda: update_telegram_session_status(ui, tg_osint)
            )
        else:
            if dialog.sign_in_button.text() == "Close":
                dialog.reset_for_new_login(phone)
            elif phone:
                dialog.phone.setText(phone)
        update_telegram_session_status(ui, tg_osint)
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()

    if button is not None:
        button.clicked.connect(open_dialog)
    settings_button = getattr(ui, "telegramCreateSessionButton", None)
    if settings_button is not None:
        settings_button.clicked.connect(open_dialog)
    update_telegram_session_status(ui, tg_osint)
    return button


__all__ = ["TgLoginDialog", "setup_tg_login_connectors", "sync_login_context"]
