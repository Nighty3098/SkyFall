import types
import unittest
from unittest import mock

from src.ui import wayland_blur


class _FakeWayland:
    def __init__(self):
        self.constructor_calls = []

    def wl_proxy_marshal_constructor(self, proxy, opcode, interface, *args):
        self.constructor_calls.append((opcode.value, args))
        return 0x400

    def wl_proxy_marshal(self, *args):
        pass

    def wl_proxy_destroy(self, *args):
        pass

    def wl_proxy_add_listener(self, *args):
        return 0

    def wl_display_roundtrip(self, *args):
        return 0

    def wl_display_flush(self, *args):
        return 0


class WaylandBlurConstructorTest(unittest.TestCase):
    @unittest.skipIf(wayland_blur._wl is None, "libwayland-client is not available")
    def test_blur_constructor_passes_new_id_before_surface(self):
        for protocol, opcode in (
            ("ext_background_effect_manager_v1", 1),
            ("org_kde_kwin_blur_manager", 0),
        ):
            with self.subTest(protocol=protocol):
                fake = _FakeWayland()
                globals_found = {
                    "wl_compositor": (1, 1),
                    protocol: (2, 1),
                }
                window = types.SimpleNamespace()
                with (
                    mock.patch.object(wayland_blur, "_wl", fake),
                    mock.patch.object(
                        wayland_blur, "_wayland_resources", return_value=(10, 20)
                    ),
                    mock.patch.object(
                        wayland_blur, "_discover", return_value=(30, globals_found)
                    ),
                    mock.patch.object(
                        wayland_blur,
                        "_bind",
                        side_effect=lambda registry, name, iface, version: (
                            40 if iface.name == b"wl_compositor" else 50
                        ),
                    ),
                    mock.patch.object(wayland_blur, "_full_region", return_value=60),
                ):
                    self.assertTrue(wayland_blur.enable(window))

                call = next(
                    call for call in fake.constructor_calls if call[0] == opcode
                )
                self.assertIsNone(call[1][0].value)
                self.assertEqual(call[1][1].value, 20)

    def test_region_constructor_passes_new_id_placeholder(self):
        fake = _FakeWayland()
        compositor_iface = wayland_blur._WlInterface(
            b"wl_compositor", 1, 0, None, 0, None
        )
        region_iface = wayland_blur._WlInterface(b"wl_region", 1, 0, None, 0, None)
        with (
            mock.patch.object(wayland_blur, "_wl", fake),
            mock.patch.object(
                wayland_blur, "_wl_compositor_iface", compositor_iface, create=True
            ),
            mock.patch.object(
                wayland_blur, "_wl_region_iface", region_iface, create=True
            ),
        ):
            wayland_blur._full_region(10)

        self.assertEqual(
            fake.constructor_calls[0][0], wayland_blur._COMPOSITOR_CREATE_REGION
        )
        self.assertIsNone(fake.constructor_calls[0][1][0].value)

    def test_registry_constructor_passes_new_id_placeholder(self):
        fake = _FakeWayland()
        registry_iface = wayland_blur._WlInterface(b"wl_registry", 1, 0, None, 0, None)
        with (
            mock.patch.object(wayland_blur, "_wl", fake),
            mock.patch.object(
                wayland_blur, "_wl_registry_iface", registry_iface, create=True
            ),
        ):
            wayland_blur._discover(10, set())

        self.assertEqual(
            fake.constructor_calls[0][0], wayland_blur._DISPLAY_GET_REGISTRY
        )
        self.assertIsNone(fake.constructor_calls[0][1][0].value)


if __name__ == "__main__":
    unittest.main()
