"""Compositor-side background blur on Wayland (KDE/KWin, COSMIC, niri, Mutter...).

Primary: ext-background-effect-v1. Fallback: org_kde_kwin_blur (legacy KWin).
Pure Python: talks to Qt's wl_display/wl_surface via libwayland-client (ctypes).
"""

from __future__ import annotations

import ctypes
import ctypes.util

from loguru import logger


def _load_wayland():
    name = ctypes.util.find_library("wayland-client")
    for cand in ([name] if name else []) + [
        "libwayland-client.so.0",
        "libwayland-client.so",
    ]:
        try:
            return ctypes.CDLL(cand)
        except OSError:
            continue
    return None


_wl = _load_wayland()


class _WlMessage(ctypes.Structure):
    _fields_ = [
        ("name", ctypes.c_char_p),
        ("signature", ctypes.c_char_p),
        ("types", ctypes.POINTER(ctypes.c_void_p)),
    ]


class _WlInterface(ctypes.Structure):
    _fields_ = [
        ("name", ctypes.c_char_p),
        ("version", ctypes.c_int),
        ("method_count", ctypes.c_int),
        ("methods", ctypes.POINTER(_WlMessage)),
        ("event_count", ctypes.c_int),
        ("events", ctypes.POINTER(_WlMessage)),
    ]


def _ptr(obj) -> ctypes.c_void_p:
    return ctypes.cast(ctypes.pointer(obj), ctypes.c_void_p)


# ext-background-effect-v1 (request order == opcode order)
_surf_methods = (_WlMessage * 2)(
    _WlMessage(b"destroy", b"", None),
    _WlMessage(b"set_blur_region", b"?o", None),
)
_ext_surface = _WlInterface(
    b"ext_background_effect_surface_v1", 1, 2, _surf_methods, 0, None
)
_mgr_types = (ctypes.c_void_p * 2)(_ptr(_ext_surface), None)
_mgr_methods = (_WlMessage * 2)(
    _WlMessage(b"destroy", b"", None),
    _WlMessage(b"get_background_effect", b"no", _mgr_types),
)
_mgr_events = (_WlMessage * 1)(_WlMessage(b"capabilities", b"u", None))
_ext_manager = _WlInterface(
    b"ext_background_effect_manager_v1", 1, 2, _mgr_methods, 1, _mgr_events
)

# legacy org_kde_kwin_blur
_kde_blur_methods = (_WlMessage * 3)(
    _WlMessage(b"commit", b"", None),
    _WlMessage(b"set_region", b"?o", None),
    _WlMessage(b"release", b"", None),
)
_kde_blur = _WlInterface(b"org_kde_kwin_blur", 1, 3, _kde_blur_methods, 0, None)
_kde_mgr_types = (ctypes.c_void_p * 2)(_ptr(_kde_blur), None)
_kde_mgr_methods = (_WlMessage * 2)(
    _WlMessage(b"create", b"no", _kde_mgr_types),
    _WlMessage(b"unset", b"o", None),
)
_kde_manager = _WlInterface(
    b"org_kde_kwin_blur_manager", 1, 2, _kde_mgr_methods, 0, None
)

# NOTE: wl_display_get_registry / wl_registry_bind / wl_surface_commit etc. are
# static-inline header wrappers, NOT exported symbols. Only the core marshal /
# roundtrip / flush / listener functions are exported; everything else is done
# via wl_proxy_marshal* below.
if _wl is not None:
    try:
        _wl.wl_display_roundtrip.restype = ctypes.c_int
        _wl.wl_display_roundtrip.argtypes = [ctypes.c_void_p]
        _wl.wl_display_flush.restype = ctypes.c_int
        _wl.wl_display_flush.argtypes = [ctypes.c_void_p]
        _wl.wl_proxy_add_listener.restype = ctypes.c_int
        _wl.wl_proxy_add_listener.argtypes = [
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.c_void_p,
        ]
        _wl.wl_proxy_destroy.restype = None
        _wl.wl_proxy_destroy.argtypes = [ctypes.c_void_p]
        _wl.wl_proxy_marshal_constructor_versioned.restype = ctypes.c_void_p
        _wl.wl_proxy_marshal_constructor.restype = ctypes.c_void_p
        _wl.wl_proxy_marshal.restype = None

        _wl_registry_iface = _WlInterface.in_dll(_wl, "wl_registry_interface")
        _wl_compositor_iface = _WlInterface.in_dll(_wl, "wl_compositor_interface")
        _wl_region_iface = _WlInterface.in_dll(_wl, "wl_region_interface")
        _wl_surface_iface = _WlInterface.in_dll(_wl, "wl_surface_interface")
    except (AttributeError, ValueError) as exc:
        logger.debug(f"Wayland blur unavailable: {exc}")
        _wl = None

if _wl is not None:
    _mgr_types[1] = _ptr(_wl_surface_iface)
    _kde_mgr_types[1] = _ptr(_wl_surface_iface)

_GLOBAL_CB = ctypes.CFUNCTYPE(
    None,
    ctypes.c_void_p,
    ctypes.c_void_p,
    ctypes.c_uint32,
    ctypes.c_char_p,
    ctypes.c_uint32,
)
_REMOVE_CB = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32)


class _RegistryListener(ctypes.Structure):
    _fields_ = [("global", _GLOBAL_CB), ("global_remove", _REMOVE_CB)]


_REGISTRY_BIND = 0
_COMPOSITOR_CREATE_REGION = 1
_REGION_ADD = 1
_SURFACE_COMMIT = 6
_DISPLAY_GET_REGISTRY = 1


def _wayland_resources(window):
    from PySide6.QtGui import QGuiApplication

    if QGuiApplication.platformName() != "wayland":
        return 0, 0

    # Qt 6 uses nativeInterface() to get platform-specific handles
    native = QGuiApplication.instance().nativeInterface()
    if native is None:
        return 0, 0

    window.winId()  # Ensure the window is created
    qwindow = window.windowHandle()
    if qwindow is None:
        return 0, 0

    try:
        # In Qt 6, QWaylandApplication has a display() method
        display = native.display()
        # For surface, you need to get it from QWindow's native interface or winId
        # Note: nativeResourceForWindow is a Qt 5 API;
        # in Qt 6 you may need to use QWindow's nativeInterface
        # If you previously relied on nativeResourceForWindow to get surface,
        # you need to find the Qt 6 alternative
        # The most direct way is often to use qwindow.winId() which
        # returns the wl_surface pointer (as an integer)
        surface = int(qwindow.winId())

        return int(display or 0), surface
    except (AttributeError, TypeError):
        return 0, 0


def _bind(registry, name, iface, version):
    return _wl.wl_proxy_marshal_constructor_versioned(
        ctypes.c_void_p(registry),
        ctypes.c_uint32(_REGISTRY_BIND),
        _ptr(iface),
        ctypes.c_uint32(version),
        ctypes.c_uint32(name),
        ctypes.c_char_p(iface.name),
        ctypes.c_uint32(version),
        None,
    )


def _full_region(compositor):
    region = _wl.wl_proxy_marshal_constructor(
        ctypes.c_void_p(compositor),
        ctypes.c_uint32(_COMPOSITOR_CREATE_REGION),
        _ptr(_wl_region_iface),
        ctypes.c_void_p(),
    )
    _wl.wl_proxy_marshal(
        ctypes.c_void_p(region),
        ctypes.c_uint32(_REGION_ADD),
        ctypes.c_int32(0),
        ctypes.c_int32(0),
        ctypes.c_int32(32767),
        ctypes.c_int32(32767),
    )
    return region


def _discover(display, wanted):
    found = {}

    @_GLOBAL_CB
    def on_global(data, registry, name, interface, version):
        iface = interface.decode() if interface else ""
        if iface in wanted and iface not in found:
            found[iface] = (name, version)

    @_REMOVE_CB
    def on_remove(data, registry, name):
        pass

    listener = _RegistryListener(on_global, on_remove)
    # wl_display_get_registry is inline-only -> marshal opcode 1 directly
    registry = _wl.wl_proxy_marshal_constructor(
        ctypes.c_void_p(display),
        ctypes.c_uint32(_DISPLAY_GET_REGISTRY),
        _ptr(_wl_registry_iface),
        ctypes.c_void_p(),
    )
    _wl.wl_proxy_add_listener(ctypes.c_void_p(registry), ctypes.byref(listener), None)
    _wl.wl_display_roundtrip(ctypes.c_void_p(display))
    return registry, found


def enable(window) -> bool:
    """False only when the surface is not ready yet (retry); True otherwise."""
    if _wl is None:
        return True
    if getattr(window, "_wayland_blur", None):
        return True

    display, surface = _wayland_resources(window)
    if not display or not surface:
        return False

    wanted = {
        "wl_compositor",
        "ext_background_effect_manager_v1",
        "org_kde_kwin_blur_manager",
    }
    registry, found = _discover(display, wanted)
    if "wl_compositor" not in found:
        _wl.wl_proxy_destroy(ctypes.c_void_p(registry))
        return True
    comp_name, comp_ver = found["wl_compositor"]
    compositor = _bind(registry, comp_name, _wl_compositor_iface, min(comp_ver, 1))

    state = {"display": display, "surface": surface, "compositor": compositor}

    if "ext_background_effect_manager_v1" in found:
        name, ver = found["ext_background_effect_manager_v1"]
        manager = _bind(registry, name, _ext_manager, min(ver, 1))
        effect = _wl.wl_proxy_marshal_constructor(
            ctypes.c_void_p(manager),
            ctypes.c_uint32(1),  # get_background_effect
            _ptr(_ext_surface),
            ctypes.c_void_p(),
            ctypes.c_void_p(surface),
        )
        region = _full_region(compositor)
        _wl.wl_proxy_marshal(
            ctypes.c_void_p(effect), ctypes.c_uint32(1), ctypes.c_void_p(region)
        )  # set_blur_region
        _wl.wl_proxy_destroy(ctypes.c_void_p(region))
        state.update(protocol="ext", manager=manager, effect=effect)
        logger.debug("Wayland blur: ext-background-effect-v1 enabled")
    elif "org_kde_kwin_blur_manager" in found:
        name, ver = found["org_kde_kwin_blur_manager"]
        manager = _bind(registry, name, _kde_manager, min(ver, 1))
        blur = _wl.wl_proxy_marshal_constructor(
            ctypes.c_void_p(manager),
            ctypes.c_uint32(0),  # create
            _ptr(_kde_blur),
            ctypes.c_void_p(),
            ctypes.c_void_p(surface),
        )
        region = _full_region(compositor)
        _wl.wl_proxy_marshal(
            ctypes.c_void_p(blur), ctypes.c_uint32(1), ctypes.c_void_p(region)
        )
        _wl.wl_proxy_destroy(ctypes.c_void_p(region))
        _wl.wl_proxy_marshal(ctypes.c_void_p(blur), ctypes.c_uint32(0))  # commit
        state.update(protocol="kde", manager=manager, effect=blur)
        logger.debug("Wayland blur: org_kde_kwin_blur enabled")
    else:
        _wl.wl_proxy_destroy(ctypes.c_void_p(registry))
        _wl.wl_proxy_destroy(ctypes.c_void_p(compositor))
        logger.debug("Wayland blur: no supported protocol on this compositor")
        return True

    _wl.wl_proxy_destroy(ctypes.c_void_p(registry))
    _wl.wl_proxy_marshal(ctypes.c_void_p(surface), ctypes.c_uint32(_SURFACE_COMMIT))
    _wl.wl_display_flush(ctypes.c_void_p(display))
    window._wayland_blur = state
    return True


def disable(window) -> None:
    state = getattr(window, "_wayland_blur", None)
    if not state or _wl is None:
        return
    surface = state["surface"]
    if state["protocol"] == "ext":
        _wl.wl_proxy_marshal(ctypes.c_void_p(state["effect"]), ctypes.c_uint32(0))
        _wl.wl_proxy_destroy(ctypes.c_void_p(state["effect"]))
    else:
        _wl.wl_proxy_marshal(
            ctypes.c_void_p(state["manager"]),
            ctypes.c_uint32(1),
            ctypes.c_void_p(surface),
        )  # unset
        _wl.wl_proxy_marshal(
            ctypes.c_void_p(state["effect"]), ctypes.c_uint32(2)
        )  # release
        _wl.wl_proxy_destroy(ctypes.c_void_p(state["effect"]))
    _wl.wl_proxy_destroy(ctypes.c_void_p(state["manager"]))
    _wl.wl_proxy_destroy(ctypes.c_void_p(state["compositor"]))
    _wl.wl_proxy_marshal(ctypes.c_void_p(surface), ctypes.c_uint32(_SURFACE_COMMIT))
    _wl.wl_display_flush(ctypes.c_void_p(state["display"]))
    window._wayland_blur = None
