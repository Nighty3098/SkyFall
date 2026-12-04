"""macOS-style window controls placed inside the application menu bar."""

import platform

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtWidgets import QHBoxLayout, QToolButton, QWidget


def setup_window_controls(window):
    """Add close/minimize/maximize buttons to the loaded form's menu bar.

    On macOS the menu bar is global/native and does not support corner
    widgets, so the controls are simply not created there.
    """
    if platform.system() == "Darwin":
        return

    bar = window.ui.menuBar()

    controls = QWidget(bar)
    controls.setObjectName("windowControls")
    row = QHBoxLayout(controls)
    row.setContentsMargins(12, 0, 15, 0)
    row.setSpacing(8)
    row.setAlignment(Qt.AlignmentFlag.AlignVCenter)

    def add_button(color, slot, tooltip):
        button = QToolButton(controls)
        button.setToolTip(tooltip)
        button.setFixedSize(13, 13)
        button.setStyleSheet(
            f"""
            QToolButton {{
                background: {color};
                border: 0;
                border-radius: 6px;
                padding: 0;
            }}
            """
        )
        button.clicked.connect(slot)
        row.addWidget(button)
        return button

    add_button("#ff5f57", window.close, "Close")
    add_button("#febc2e", window.showMinimized, "Minimize")
    add_button("#28c840", lambda: toggle_maximize(window), "Maximize")

    # Directly before the first menu entry, like macOS traffic lights.
    bar.setCornerWidget(controls, Qt.Corner.TopLeftCorner)

    bar.setMouseTracking(True)
    drag_filter = _WindowDragFilter(window, bar)
    bar.installEventFilter(drag_filter)
    window._window_drag_filter = drag_filter


def toggle_maximize(window):
    if window.isMaximized():
        window.showNormal()
    else:
        window.showMaximized()


class _WindowDragFilter(QObject):
    """Allow dragging a frameless window by its menu bar."""

    def __init__(self, window, menubar):
        super().__init__(menubar)
        self._window = window
        self._menubar = menubar
        self._drag_pos = None

    def eventFilter(self, obj, event):
        if obj is not self._menubar:
            return super().eventFilter(obj, event)

        etype = event.type()
        if etype == QEvent.Type.MouseButtonPress:
            if event.button() == Qt.MouseButton.LeftButton:
                action = self._menubar.actionAt(event.position().toPoint())
                # Only drag on empty menu-bar space, not on menu items.
                if action is None and not self._window.isMaximized():
                    handle = self._window.windowHandle()
                    if handle is not None and handle.startSystemMove():
                        return True
                    # Fallback for platforms/WMs where startSystemMove fails.
                    self._drag_pos = (
                        event.globalPosition().toPoint()
                        - self._window.frameGeometry().topLeft()
                    )
                    return True

        if etype == QEvent.Type.MouseMove:
            if (
                self._drag_pos is not None
                and event.buttons() & Qt.MouseButton.LeftButton
            ):
                self._window.move(event.globalPosition().toPoint() - self._drag_pos)
                return True

        if etype == QEvent.Type.MouseButtonRelease:
            if self._drag_pos is not None:
                self._drag_pos = None
                return True

        if etype == QEvent.Type.MouseButtonDblClick:
            if event.button() == Qt.MouseButton.LeftButton:
                action = self._menubar.actionAt(event.position().toPoint())
                if action is None:
                    self._drag_pos = None
                    toggle_maximize(self._window)
                    return True

        return super().eventFilter(obj, event)
