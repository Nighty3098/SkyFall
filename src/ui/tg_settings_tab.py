"""Runtime augmentation for the Telegram sub-tab in Settings.

The generated ``resources/form.ui`` file is kept untouched.  This module moves
the Telegram credential fields out of the API keys grid into a dedicated
Telegram tab and adds session creation controls at runtime.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QGridLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from src.modules.tg.session import session_file_path

_TELEGRAM_FIELDS = (
    ("label_tgApiKeyEdit", "tgApiKeyEdit", "Telegram API ID"),
    ("label_telegramApiHashEdit", "telegramApiHashEdit", "Telegram API HASH"),
    (
        "label_telegramPhoneEdit",
        "telegramPhoneEdit",
        "Telegram Phone Number",
    ),
)


def _compact_grid_layout(layout, removed_rows: int, moved_widgets: set) -> None:
    """Shift remaining grid rows up after removing the Telegram rows."""
    if layout is None:
        return
    entries = []
    for row in range(removed_rows, layout.rowCount()):
        for col in range(layout.columnCount()):
            item = layout.itemAtPosition(row, col)
            if item is None:
                continue
            widget = item.widget()
            if widget is None or widget in moved_widgets:
                continue
            entries.append((row - removed_rows, col, widget))
    for _, _, widget in entries:
        layout.removeWidget(widget)
    for row, col, widget in entries:
        layout.addWidget(widget, row, col)


def telegram_session_status_text(tg_osint=None) -> str:
    session_dir = getattr(tg_osint, "session_path", None) if tg_osint else None
    path = Path(session_file_path(session_dir))
    state = "saved" if path.is_file() else "not created yet"
    return f"Session file: {path} ({state})"


def update_telegram_session_status(ui, tg_osint=None) -> str:
    text = telegram_session_status_text(tg_osint)
    label = getattr(ui, "telegramSessionStatusLabel", None)
    if label is not None:
        label.setText(text)
    return text


def augment_settings_tabs(ui):
    """Add a Telegram tab to Settings and move the credentials into it."""
    tabs = getattr(ui, "settingsTabWidget", None)
    if tabs is None:
        return None

    existing = getattr(ui, "telegramSettingsTab", None)
    if existing is not None:
        return existing
    for index in range(tabs.count()):
        candidate = tabs.widget(index)
        if candidate is not None and candidate.objectName() == "telegramSettingsTab":
            ui.telegramSettingsTab = candidate
            return candidate

    tab = QWidget(tabs)
    tab.setObjectName("telegramSettingsTab")
    setattr(ui, "telegramSettingsTab", tab)

    layout = QVBoxLayout(tab)
    layout.setContentsMargins(12, 12, 12, 12)
    layout.setSpacing(8)

    title = QLabel("Telegram", tab)
    title.setObjectName("telegramSettingsTitleLabel")
    layout.addWidget(title)

    hint = QLabel(
        "API ID and API hash are created at https://my.telegram.org. "
        "These credentials, the phone number and the shared session are used "
        "by Telegram OSINT, downloads, graph transforms and the downloader.",
        tab,
    )
    hint.setObjectName("telegramSettingsHintLabel")
    hint.setWordWrap(True)
    layout.addWidget(hint)

    credentials = QGridLayout()
    credentials.setObjectName("telegramCredentialsLayout")
    credentials.setHorizontalSpacing(8)
    credentials.setVerticalSpacing(8)
    credentials.setColumnStretch(1, 1)

    container = getattr(ui, "apiKeysScrollContainer", None)
    old_layout = container.layout() if container is not None else None
    moved_widgets = set()
    for row, (label_name, edit_name, fallback_label) in enumerate(_TELEGRAM_FIELDS):
        label = getattr(ui, label_name, None)
        if label is None:
            label = QLabel(fallback_label, tab)
            label.setObjectName(label_name)
            setattr(ui, label_name, label)
        label.setText(fallback_label)
        edit = getattr(ui, edit_name, None)
        if edit is None:
            edit = QLineEdit(tab)
            edit.setObjectName(edit_name)
            setattr(ui, edit_name, edit)

        if old_layout is not None:
            old_layout.removeWidget(label)
            old_layout.removeWidget(edit)
        moved_widgets.update((label, edit))
        credentials.addWidget(label, row, 0)
        credentials.addWidget(edit, row, 1)

    _compact_grid_layout(old_layout, len(_TELEGRAM_FIELDS), moved_widgets)
    layout.addLayout(credentials)

    status = QLabel(tab)
    status.setObjectName("telegramSessionStatusLabel")
    status.setWordWrap(True)
    status.setText(telegram_session_status_text())
    setattr(ui, "telegramSessionStatusLabel", status)
    layout.addWidget(status)

    button = QPushButton("Create / sign in session", tab)
    button.setObjectName("telegramCreateSessionButton")
    button.setToolTip(
        "Request a Telegram sign-in code and store the authorized shared session"
    )
    setattr(ui, "telegramCreateSessionButton", button)
    layout.addWidget(button)

    layout.addStretch(1)
    tabs.addTab(tab, "Telegram")
    return tab


__all__ = [
    "augment_settings_tabs",
    "telegram_session_status_text",
    "update_telegram_session_status",
]
