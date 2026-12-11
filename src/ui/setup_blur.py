import ctypes
import platform
import types

from loguru import logger
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QBrush, QColor, QPainter

from src.ui.theme import current_theme, get_palette


def setup_window_effects(window, enabled=True):
    window.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    if window.centralWidget():
        window.centralWidget().setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        window.centralWidget().setAutoFillBackground(False)

    window.paintEvent = types.MethodType(_custom_paint_event, window)
    window._window_blur_enabled = bool(enabled)

    if enabled:
        QTimer.singleShot(0, lambda: _apply_platform_effects(window))


def set_window_blur(window, enabled):
    """Toggle the window tint/platform blur without recreating the window."""
    enabled = bool(enabled)
    was_enabled = getattr(window, "_window_blur_enabled", False)
    window._window_blur_enabled = enabled
    if platform.system() in ("Windows", "Darwin"):
        if enabled and not was_enabled:
            QTimer.singleShot(0, lambda: _apply_platform_effects(window))
        else:
            QTimer.singleShot(0, lambda: _apply_wayland_blur(window, enabled))
    window.update()


def _apply_platform_effects(window):
    if getattr(window, "_platform_effect_applied", False):
        return

    system = platform.system()
    if system == "Windows":
        _enable_windows_acrylic(window)
    elif system == "Darwin":
        _enable_macos_vibrancy(window)
    else:
        _apply_wayland_blur(window, getattr(window, "_window_blur_enabled", True))

    window._platform_effect_applied = True


def _apply_wayland_blur(window, enabled, attempt=0):
    from src.ui import wayland_blur

    if not enabled:
        wayland_blur.disable(window)
        return
    if wayland_blur.enable(window):
        return
    # surface not ready yet (window not shown / no roundtrip) — retry briefly
    if attempt < 20:
        QTimer.singleShot(
            100, lambda: _apply_wayland_blur(window, enabled, attempt + 1)
        )


def _enable_windows_acrylic(window):
    try:
        hwnd = int(window.winId())

        class AccentPolicy(ctypes.Structure):
            _fields_ = [
                ("AccentState", ctypes.c_int),
                ("AccentFlags", ctypes.c_int),
                ("GradientColor", ctypes.c_uint32),
                ("AnimationId", ctypes.c_int),
            ]

        class WindowCompositionAttributeData(ctypes.Structure):
            _fields_ = [
                ("Attribute", ctypes.c_int),
                ("Data", ctypes.POINTER(AccentPolicy)),
                ("SizeOfData", ctypes.c_size_t),
            ]

        accent = AccentPolicy()
        # 4 = ACCENT_ENABLE_ACRYLICBLURBEHIND, 3 = ACCENT_ENABLE_BLURBEHIND
        accent.AccentState = 4
        accent.AccentFlags = 2
        accent.GradientColor = 0x991E1E1E  # AABBGGRR

        data = WindowCompositionAttributeData()
        data.Attribute = 19  # WCA_ACCENT_POLICY
        data.Data = ctypes.pointer(accent)
        data.SizeOfData = ctypes.sizeof(accent)

        user32 = ctypes.windll.user32
        set_window_comp = user32.SetWindowCompositionAttribute
        set_window_comp.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(WindowCompositionAttributeData),
        ]
        set_window_comp.restype = ctypes.c_bool

        set_window_comp(hwnd, ctypes.byref(data))
    except Exception as e:
        logger.error(f"Failed to enable Windows Acrylic: {e}")


def _enable_macos_vibrancy(window):
    try:
        import objc  # type: ignore
        from Cocoa import (  # type: ignore
            NSColor,
            NSViewHeightSizable,
            NSViewWidthSizable,
            NSVisualEffectBlendingModeBehindWindow,
            NSVisualEffectMaterialHUDWindow,
            NSVisualEffectStateActive,
            NSVisualEffectView,
        )

        ns_view = objc.objc_object(c_void_p=int(window.winId()))
        ns_window = ns_view.window()
        if ns_window is None:
            logger.warning("NSWindow is not initialized yet for Vibrancy")
            return

        ns_window.setOpaque_(False)
        ns_window.setBackgroundColor_(NSColor.clearColor())

        content_view = ns_window.contentView()
        effect_view = NSVisualEffectView.alloc().initWithFrame_(content_view.bounds())
        effect_view.setAutoresizingMask_(NSViewWidthSizable | NSViewHeightSizable)
        effect_view.setMaterial_(NSVisualEffectMaterialHUDWindow)
        effect_view.setBlendingMode_(NSVisualEffectBlendingModeBehindWindow)
        effect_view.setState_(NSVisualEffectStateActive)

        # -1 corresponds to NSWindowBelow
        content_view.addSubview_positioned_relativeTo_(effect_view, -1, None)
    except ImportError:
        logger.warning("pyobjc-framework-Cocoa is not installed, macOS blur disabled.")
    except Exception as e:
        logger.error(f"Failed to enable macOS Vibrancy: {e}")


def _custom_paint_event(self, event):
    painter = QPainter(self)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    # Use the active theme's window colour so the light theme stays light.
    tint = QColor(get_palette(current_theme())["bg"])
    if getattr(self, "_window_blur_enabled", True):
        # A higher alpha is needed on Linux because the compositor supplies
        # the blur, while Windows/macOS draw their own background effect.
        tint.setAlpha(200 if platform.system() == "Linux" else 10)
        painter.setBrush(QBrush(tint))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(self.rect(), 12, 12)
    else:
        # Blur disabled: paint the window like before, fully opaque.
        tint.setAlpha(255)
        painter.fillRect(self.rect(), tint)
