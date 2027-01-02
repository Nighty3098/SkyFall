import asyncio
import base64
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPointF  # noqa: E402
from PySide6.QtGui import QFontMetrics, QImage, QPainter, QPixmap  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from src.libs import graph_lib  # noqa: E402
from src.libs.graph_lib import (  # noqa: E402
    ENTITY_COLORS,
    ENTITY_NAMES,
    GraphWidget,
    NodeItem,
    _theme_colors,
    _ui_font,
)
from src.modules.tg_avatars import clear_avatar_cache  # noqa: E402

_app = QApplication.instance() or QApplication([])


class GraphNodeCardsTest(unittest.TestCase):
    def _render(self, node):
        image = QImage(
            160,
            node._get_height() + 8,
            QImage.Format.Format_ARGB32_Premultiplied,
        )
        image.fill(0)
        painter = QPainter(image)
        node.paint(painter, None)
        painter.end()
        return image

    @staticmethod
    def _magenta_data_uri():
        source = QImage(24, 24, QImage.Format.Format_ARGB32)
        source.fill(0xFFFF00FF)
        array = QByteArray()
        buffer = QBuffer(array)
        if not buffer.open(QIODevice.OpenModeFlag.WriteOnly):
            raise AssertionError("could not open image buffer")
        if not source.save(buffer, "PNG"):
            raise AssertionError("could not encode PNG")
        buffer.close()
        return "data:image/png;base64," + base64.b64encode(bytes(array)).decode("ascii")

    def test_media_card_renders_local_image_evidence(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "preview.png"
            source = QImage(24, 24, QImage.Format.Format_ARGB32)
            source.fill(0xFFFF00FF)
            self.assertTrue(source.save(str(path)))

            node = NodeItem(title="Photo", entity_type="Telegram Photo")
            node.evidence = [str(path)]
            rendered = self._render(node)

            self.assertEqual(rendered.pixelColor(80, 40).name(), "#ff00ff")
            self.assertEqual(rendered.pixelColor(50, 8).alpha(), 0)

    def test_media_card_renders_data_uri_image_evidence(self):
        source = QImage(24, 24, QImage.Format.Format_ARGB32)
        source.fill(0xFFFF00FF)
        array = QByteArray()
        buffer = QBuffer(array)
        self.assertTrue(buffer.open(QIODevice.OpenModeFlag.WriteOnly))
        self.assertTrue(source.save(buffer, "PNG"))
        buffer.close()
        data_uri = "data:image/png;base64," + base64.b64encode(bytes(array)).decode(
            "ascii"
        )

        node = NodeItem(title="Photo", entity_type="Telegram Photo")
        node.evidence = [data_uri]
        rendered = self._render(node)

        self.assertEqual(rendered.pixelColor(80, 40).name(), "#ff00ff")
        self.assertEqual(rendered.pixelColor(50, 8).alpha(), 0)
        self.assertEqual(node._media_evidence()[0].width(), 24)
        self.assertEqual(len(node._media_evidence()), 1)

    def test_geolocation_map_pixmap_is_clipped_to_circle(self):
        node = NodeItem(title="52.5, 13.4", entity_type="Geolocation")
        map_image = QImage(64, 64, QImage.Format.Format_ARGB32)
        map_image.fill(0xFF00FF00)
        map_pixmap = QPixmap.fromImage(map_image)

        with (
            patch("src.libs.graph_lib._resolve_coordinates", return_value=(52.5, 13.4)),
            patch("src.libs.graph_lib._load_map_pixmap", return_value=map_pixmap),
        ):
            rendered = self._render(node)

        self.assertEqual(rendered.pixelColor(80, 20).name(), "#00ff00")
        self.assertEqual(rendered.pixelColor(50, 8).alpha(), 0)

    def test_telegram_post_link_is_not_requested_as_an_image(self):
        node = NodeItem(title="Post 12", entity_type="Telegram Photo")
        node.evidence = ["https://t.me/public_channel/12"]

        with patch("src.libs.graph_lib._load_remote_pixmap") as load_remote:
            self.assertEqual(node._media_evidence(), [])

        load_remote.assert_not_called()

    def test_remote_media_cache_refreshes_after_async_image_load(self):
        node = NodeItem(title="Photo", entity_type="Telegram Photo")
        url = "https://example.com/image.jpg"
        node.evidence = [url]
        pixmap = QPixmap(8, 8)
        pixmap.fill(0xFFFF00FF)

        def start_pending_load(requested_url, _node):
            graph_lib._REMOTE_PENDING.add(requested_url)
            return None

        with (
            patch.dict(graph_lib._REMOTE_CACHE, {}, clear=True),
            patch.object(graph_lib, "_REMOTE_PENDING", set()),
            patch.object(
                graph_lib,
                "_load_remote_pixmap",
                side_effect=start_pending_load,
            ),
        ):
            self.assertEqual(node._media_evidence(), [])
            graph_lib._REMOTE_PENDING.discard(url)
            graph_lib._REMOTE_CACHE[url] = pixmap
            self.assertEqual(node._media_evidence(), [pixmap])

    def test_node_painter_enables_text_antialiasing(self):
        node = NodeItem(title="Readable", entity_type="Person")
        image = QImage(160, 128, QImage.Format.Format_ARGB32_Premultiplied)
        painter = QPainter(image)
        node.paint(painter, None)

        self.assertTrue(painter.renderHints() & QPainter.RenderHint.TextAntialiasing)
        painter.end()

    def test_nodes_use_open_glyphs_instead_of_filled_card_panels(self):
        rendered = self._render(NodeItem(title="example.com", entity_type="Domain"))

        self.assertEqual(rendered.pixelColor(10, 10).alpha(), 0)

    def test_empty_node_has_no_entity_type_caption(self):
        rendered = self._render(NodeItem(title="192.0.2.1", entity_type="IP"))

        self.assertEqual(rendered.pixelColor(80, 105).alpha(), 0)

    def test_content_preview_renders_all_lines_and_expands_node_height(self):
        node = NodeItem(title="192.0.2.1", entity_type="IP")
        node.content = "\n".join(
            [
                "Address: 192.0.2.1",
                "ASN: AS64500",
                "Region: Example",
                "Organization: Example Corp",
                "Source: geolocation lookup",
            ]
        )

        preview = self._render(node)
        self.assertGreater(node._height, 120)
        self.assertGreater(preview.height(), 128)
        line_height = QFontMetrics(_ui_font(NodeItem._TEXT_FONT_SIZE)).height()
        for line_index in range(5):
            line_has_ink = any(
                preview.pixelColor(x, y).alpha()
                for x in range(10, 150)
                for y in range(
                    98 + line_index * line_height,
                    98 + (line_index + 1) * line_height,
                )
            )
            self.assertTrue(
                line_has_ink,
                f"content line {line_index + 1} is not rendered",
            )

        node.setSelected(True)
        expanded_preview = self._render(node)
        self.assertEqual(preview.pixelColor(6, 110).alpha(), 0)
        preview_colors = {
            preview.pixelColor(x, y).name()
            for x in range(10, preview.width() - 10)
            for y in range(98, preview.height())
            if preview.pixelColor(x, y).alpha()
        }
        self.assertIn(_theme_colors()["card_title"].name(), preview_colors)
        self.assertEqual(
            preview.copy(0, 98, 160, preview.height() - 98),
            expanded_preview.copy(0, 98, 160, expanded_preview.height() - 98),
        )
        self.assertIn("Source: geolocation lookup", node.toolTip())

    def test_content_preview_font_matches_node_title_size(self):
        node = NodeItem(title="Person", entity_type="Person")
        node.content = "Name: Alice"

        with patch("src.libs.graph_lib._ui_font", wraps=_ui_font) as font_factory:
            self._render(node)

        font_calls = [(call.args, call.kwargs) for call in font_factory.call_args_list]
        self.assertIn(((NodeItem._TEXT_FONT_SIZE,), {}), font_calls)

    def test_content_preview_is_horizontally_centered(self):
        node = NodeItem(title="Person", entity_type="Person")
        node.content = "Centered preview"
        rendered = self._render(node)
        ink = [
            (x, y)
            for x in range(rendered.width())
            for y in range(92, 112)
            if rendered.pixelColor(x, y).name() == _theme_colors()["card_title"].name()
        ]

        self.assertTrue(ink)
        center_x = (min(x for x, _ in ink) + max(x for x, _ in ink)) / 2
        self.assertAlmostEqual(center_x, node._width / 2, delta=4)

    def test_content_wrapping_is_cached_between_paints(self):
        node = NodeItem(title="Person", entity_type="Person")
        node.content = "A preview that should be wrapped only once"

        with patch.object(
            NodeItem, "_wrap_content_lines", wraps=NodeItem._wrap_content_lines
        ) as wrap:
            self._render(node)
            self._render(node)

        wrap.assert_not_called()

    def test_long_content_token_wraps_without_losing_characters(self):
        font_metrics = QFontMetrics(_ui_font(NodeItem._TEXT_FONT_SIZE))
        token = "A" * 300

        wrapped = NodeItem._wrap_content_lines(f"Hash: {token}", font_metrics, 140)

        self.assertEqual(wrapped[0], "Hash:")
        self.assertEqual("".join(wrapped[1:]), token)
        self.assertTrue(
            all(font_metrics.horizontalAdvance(line) <= 140 for line in wrapped)
        )

    def test_selected_node_gets_a_thin_accent_ring(self):
        node = NodeItem(title="Alice", entity_type="Person")
        node.setSelected(True)

        rendered = self._render(node)

        self.assertEqual(rendered.pixelColor(41, 38).name(), "#f0a52b")

    def test_selected_node_has_no_resize_or_connection_handles(self):
        node = NodeItem(title="Alice", entity_type="Person")
        node.setSelected(True)

        rendered = self._render(node)

        self.assertEqual(rendered.pixelColor(0, 60).alpha(), 0)
        self.assertEqual(rendered.pixelColor(156, 116).alpha(), 0)

    def test_node_icon_uses_neutral_fill_and_entity_color_outline(self):
        rendered = self._render(NodeItem(title="example.com", entity_type="Domain"))

        self.assertEqual(
            rendered.pixelColor(53, 38).name(),
            _theme_colors()["card_bg"].name(),
        )
        self.assertEqual(rendered.pixelColor(80, 5).name(), ENTITY_COLORS["Domain"])

    def test_telegram_channel_and_group_render_avatar_evidence(self):
        data_uri = self._magenta_data_uri()
        for entity_type in ("Telegram Channel", "Telegram Group"):
            with self.subTest(entity_type=entity_type):
                node = NodeItem(title="Telegram News", entity_type=entity_type)
                node.evidence = ["https://t.me/telegram", data_uri]
                with patch("src.libs.graph_lib._load_remote_pixmap") as load_remote:
                    rendered = self._render(node)

                self.assertEqual(rendered.pixelColor(80, 38).name(), "#ff00ff")
                self.assertEqual(len(node._media_evidence()), 1)
                load_remote.assert_not_called()

    def test_telegram_sticker_set_renders_preview_evidence(self):
        node = NodeItem(title="cute_pack", entity_type="Telegram Sticker Set")
        node.evidence = [
            "https://t.me/addstickers/cute_pack",
            self._magenta_data_uri(),
        ]

        with patch("src.libs.graph_lib._load_remote_pixmap") as load_remote:
            rendered = self._render(node)

        self.assertEqual(rendered.pixelColor(80, 38).name(), "#ff00ff")
        self.assertEqual(len(node._media_evidence()), 1)
        load_remote.assert_not_called()

    def test_telegram_card_lazily_fetches_missing_avatar(self):
        data_uri = self._magenta_data_uri()
        clear_avatar_cache()

        async def scenario():
            graph = GraphWidget()
            graph._avatar_module_map = {}
            node = graph.add_node(QPointF(0, 0), "Telegram Channel")
            node.title = "Telegram News"
            node.content = "username: telegram\nlink: https://t.me/telegram"
            node.evidence = ["https://t.me/telegram"]

            async def fake_resolve(target, modules):
                self.assertEqual(target.kind, "channel")
                self.assertEqual(target.identifier, "telegram")
                return data_uri

            with patch(
                "src.modules.tg_avatars.resolve_avatar_data_uri",
                new=fake_resolve,
            ):
                self._render(node)
                await asyncio.sleep(0)
                await asyncio.sleep(0)

            self.assertIn(data_uri, node.evidence)
            rendered = self._render(node)
            self.assertEqual(rendered.pixelColor(80, 38).name(), "#ff00ff")

        try:
            asyncio.run(scenario())
        finally:
            clear_avatar_cache()

    def test_telegram_card_fetches_avatar_from_content_only(self):
        data_uri = self._magenta_data_uri()
        clear_avatar_cache()

        async def scenario():
            graph = GraphWidget()
            graph._avatar_module_map = {}
            node = graph.add_node(QPointF(0, 0), "Telegram Channel")
            node.title = "Telegram News"
            node.content = "https://t.me/telegram"
            node.evidence = []

            async def fake_resolve(target, modules):
                self.assertEqual(target.kind, "channel")
                self.assertEqual(target.identifier, "telegram")
                return data_uri

            with patch(
                "src.modules.tg_avatars.resolve_avatar_data_uri",
                new=fake_resolve,
            ):
                self._render(node)
                await asyncio.sleep(0)
                await asyncio.sleep(0)

            self.assertIn(data_uri, node.evidence)

        try:
            asyncio.run(scenario())
        finally:
            clear_avatar_cache()

    def test_sticker_set_has_a_distinct_visual_preview(self):
        sticker = NodeItem(title="cute_pack", entity_type="Telegram Sticker Set")
        sticker.content = "kind: sticker\nchannel: example"
        generic = NodeItem(title="cute_pack", entity_type="Custom")
        generic.content = sticker.content

        sticker_card = self._render(sticker)
        generic_card = self._render(generic)

        self.assertEqual(
            sticker_card.pixelColor(80, 5).name(),
            ENTITY_COLORS["Telegram Sticker Set"],
        )
        self.assertNotEqual(
            sticker_card.copy(4, 38, 152, 78),
            generic_card.copy(4, 38, 152, 78),
        )

    def test_all_registered_entity_types_render(self):
        for entity_type in ENTITY_NAMES:
            with self.subTest(entity_type=entity_type):
                rendered = self._render(NodeItem(entity_type=entity_type))
                self.assertFalse(rendered.isNull())


if __name__ == "__main__":
    unittest.main()
