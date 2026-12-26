import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QImage, QPainter  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from src.libs.graph_lib import ENTITY_COLORS, ENTITY_NAMES, NodeItem  # noqa: E402

_app = QApplication.instance() or QApplication([])


class GraphNodeCardsTest(unittest.TestCase):
    def _render(self, node):
        image = QImage(160, 120, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(0)
        painter = QPainter(image)
        node.paint(painter, None)
        painter.end()
        return image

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

    def test_telegram_post_link_is_not_requested_as_an_image(self):
        node = NodeItem(title="Post 12", entity_type="Telegram Photo")
        node.evidence = ["https://t.me/public_channel/12"]

        with patch("src.libs.graph_lib._load_remote_pixmap") as load_remote:
            self.assertEqual(node._media_evidence(), [])

        load_remote.assert_not_called()

    def test_nodes_use_open_glyphs_instead_of_filled_card_panels(self):
        rendered = self._render(NodeItem(title="example.com", entity_type="Domain"))

        self.assertEqual(rendered.pixelColor(10, 10).alpha(), 0)

    def test_selected_node_gets_a_thin_accent_ring(self):
        node = NodeItem(title="Alice", entity_type="Person")
        node.setSelected(True)

        rendered = self._render(node)

        self.assertEqual(rendered.pixelColor(41, 38).name(), "#f0a52b")

    def test_sticker_set_has_a_distinct_visual_preview(self):
        sticker = NodeItem(title="cute_pack", entity_type="Telegram Sticker Set")
        sticker.content = "kind: sticker\nchannel: example"
        generic = NodeItem(title="cute_pack", entity_type="Custom")
        generic.content = sticker.content

        sticker_card = self._render(sticker)
        generic_card = self._render(generic)

        self.assertEqual(
            sticker_card.pixelColor(68, 52).name(),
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
