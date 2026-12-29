"""Tests for the graph canvas interaction layer (Maltego-style conveniences)."""

import asyncio
import math
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPointF, QRectF, Qt  # noqa: E402
from PySide6.QtGui import (  # noqa: E402
    QFontDatabase,
    QFontMetrics,
    QImage,
    QPainter,
    QTransform,
)
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QApplication,
    QGraphicsSceneHoverEvent,
    QLabel,
    QStatusBar,
)

from src.controllers.graph_transform_controller import (  # noqa: E402
    ChildNodeDef,
    GraphTransformController,
    TransformDef,
    TransformResult,
)
from src.libs.graph_lib import (  # noqa: E402
    EdgeItem,
    GraphWidget,
    NodeItem,
    _theme_colors,
    _ui_font,
)
from src.modules.graph_layout import (  # noqa: E402
    CHILD_CLEARANCE,
    CHILD_V_GAP,
    rects_overlap,
)
from src.ui.theme import apply_theme  # noqa: E402

_app = QApplication.instance() or QApplication([])


class GraphUxTest(unittest.TestCase):
    def setUp(self):
        self.gw = GraphWidget()
        self.gw._status_timer.stop()

    def test_initial_zoom_sets_node_text_height_to_ten_pixels(self):
        text_height = QFontMetrics(_ui_font(NodeItem._TEXT_FONT_SIZE)).height()
        screen_height = text_height * self.gw.transform().m11()

        self.assertAlmostEqual(screen_height, GraphWidget.DEFAULT_LABEL_HEIGHT_PX)

    def test_background_has_no_grid_dots(self):
        rect = QRectF(self.gw.mapToScene(self.gw.viewport().rect()).boundingRect())
        image = QImage(320, 240, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(0)
        painter = QPainter(image)
        self.gw.drawBackground(painter, rect)
        painter.end()

        self.assertFalse(
            any(
                image.pixelColor(x, y).alpha()
                for x in range(image.width())
                for y in range(image.height())
            )
        )

    def test_graph_uses_partial_viewport_updates(self):
        self.assertEqual(
            self.gw.viewportUpdateMode(),
            GraphWidget.ViewportUpdateMode.BoundingRectViewportUpdate,
        )
        self.assertTrue(self.gw.renderHints() & QPainter.RenderHint.TextAntialiasing)

    def test_zooming_out_does_not_add_foreground_node_cards(self):
        self._add(0, 0, "Ordinary node")
        self.gw.setTransform(QTransform.fromScale(0.25, 0.25))
        image = QImage(640, 480, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(0)
        painter = QPainter(image)
        self.gw.drawForeground(painter, self.gw.sceneRect())
        painter.end()

        self.assertFalse(
            any(
                image.pixelColor(x, y).alpha()
                for x in range(image.width())
                for y in range(image.height())
            )
        )

    def test_graph_font_uses_system_general_font(self):
        system = QFontDatabase.systemFont(QFontDatabase.SystemFont.GeneralFont)
        font = _ui_font(8)
        self.assertEqual(font.family(), system.family())
        self.assertEqual(font.pointSize(), 8)
        self.assertEqual(font.styleHint(), system.styleHint())

    def test_node_tooltip_is_available_without_painting(self):
        node = self._add(0, 0, "Alice")
        node.content = "Secret detail"
        self.assertIn("Secret detail", node.toolTip())

    def test_theme_colors_are_cached_and_follow_theme_changes(self):
        dark = _theme_colors()
        self.assertIs(dark, _theme_colors())
        try:
            apply_theme("light", font_size=10, app=_app)
            light = _theme_colors()
            self.assertIsNot(light, dark)
            self.assertNotEqual(light["card_bg"].name(), dark["card_bg"].name())
        finally:
            apply_theme("dark", font_size=10, app=_app)
        self.assertIs(_theme_colors(), dark)

    def test_node_count_tracks_graph_changes(self):
        self.assertFalse(self.gw._has_nodes())
        a = self._add(0, 0)
        self._add(200, 0)
        self.assertTrue(self.gw._has_nodes())
        self.assertEqual(self.gw._node_count, 2)
        self.gw.remove_node(a)
        self.assertEqual(self.gw._node_count, 1)
        self.gw.from_dict(self.gw.to_dict())
        self.assertEqual(self.gw._node_count, 1)
        self.gw.clear_graph()
        self.assertFalse(self.gw._has_nodes())
        self.assertEqual(self.gw._node_count, 0)

    def test_content_preview_is_capped_and_ellipsized(self):
        node = self._add(0, 0, "Evidence")
        node.content = "\n".join(f"Detail line {i}" for i in range(30))
        lines = node._content_lines_for(node.content, node._width)
        self.assertEqual(len(lines), NodeItem._MAX_CONTENT_LINES)
        self.assertTrue(lines[-1].endswith("\u2026"))
        self.assertLess(node._height, 260)

    def test_mid_zoom_node_paint_skips_unreadable_content(self):
        node = self._add(0, 0, "Zoomed out")
        node.content = "Unreadable at this zoom"
        image = QImage(256, 256, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(0)
        painter = QPainter(image)
        painter.scale(0.6, 0.6)
        with patch("src.libs.graph_lib._ui_font", wraps=_ui_font) as font_factory:
            node.paint(painter, None)
        painter.end()
        self.assertIn(
            ((NodeItem._TEXT_FONT_SIZE,), {"bold": True}),
            [(c.args, c.kwargs) for c in font_factory.call_args_list],
        )
        self.assertNotIn(
            ((NodeItem._TEXT_FONT_SIZE,), {}),
            [(c.args, c.kwargs) for c in font_factory.call_args_list],
        )

    def test_zoomed_out_node_paint_skips_text_and_media(self):
        node = self._add(0, 0, "Zoomed out")
        node.content = "Unreadable at this zoom"
        image = QImage(256, 256, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(0)
        painter = QPainter(image)
        painter.scale(0.1, 0.1)
        with patch("src.libs.graph_lib._ui_font") as font_factory:
            node.paint(painter, None)
        painter.end()
        font_factory.assert_not_called()

    def _nodes(self):
        return [i for i in self.gw._scene.items() if isinstance(i, NodeItem)]

    def _edges(self):
        return [i for i in self.gw._scene.items() if isinstance(i, EdgeItem)]

    def _add(self, x, y, title="Node", etype="Person"):
        node = self.gw.add_node(QPointF(x, y), etype)
        node.title = title
        node.update()
        return node

    def _select(self, *nodes):
        self.gw._scene.clearSelection()
        for node in nodes:
            node.setSelected(True)

    def test_status_overlay_is_transient_and_layout_safe(self):
        window = self.gw.window()
        self.gw.status_message("Running transform")
        self.assertEqual(self.gw._status_text, "Running transform")
        self.assertTrue(self.gw._status_timer.isActive())
        self.assertIsNone(window.findChild(QStatusBar))
        self.assertIsNone(window.findChild(QLabel, "graphStatusLabel"))
        self.gw._clear_status()
        self.assertEqual(self.gw._status_text, "")
        self.assertFalse(self.gw._status_timer.isActive())

    def test_copy_paste_preserves_internal_edges(self):
        first = self._add(10, 20, "Alice")
        second = self._add(220, 20, "alice.dev", "Domain")
        self.gw.add_edge(first, second)
        self._select(first, second)

        self.assertTrue(self.gw.copy_selection())
        self.gw._undo_stack.clear()
        pasted = self.gw.paste_clipboard()

        self.assertEqual(len(pasted), 2)
        self.assertEqual(len(self._nodes()), 4)
        self.assertEqual(len(self._edges()), 2)
        self.assertNotEqual({n.id for n in pasted}, {first.id, second.id})
        self.assertEqual(len(self.gw._selected_nodes()), 2)

        self.assertTrue(self.gw.undo())
        self.assertEqual(len(self._nodes()), 2)
        self.assertEqual(len(self._edges()), 1)

    def test_duplicate_offsets_selection(self):
        node = self._add(40, 50, "Alice")
        self._select(node)
        duplicated = self.gw.duplicate_selection()

        self.assertEqual(len(duplicated), 1)
        self.assertEqual(len(self._nodes()), 2)
        self.assertEqual(duplicated[0].pos(), QPointF(80, 90))

    def test_cut_removes_selection_and_keeps_clipboard(self):
        node = self._add(40, 50, "Alice")
        self._select(node)
        self.assertTrue(self.gw.cut_selection())

        self.assertEqual(self._nodes(), [])
        self.assertIsNotNone(self.gw._clipboard)
        self.assertTrue(self.gw.paste_clipboard())
        self.assertEqual(len(self._nodes()), 1)

    def test_selection_tools_expand_and_match_entities(self):
        first = self._add(0, 0, "Alice", "Person")
        second = self._add(200, 0, "Bob", "Person")
        third = self._add(400, 0, "alice.dev", "Domain")
        self.gw.add_edge(first, second)
        self.gw.add_edge(second, third)
        self._select(first)

        self.assertEqual(self.gw.select_connected(), 2)
        self.assertEqual(len(self.gw._selected_nodes()), 2)

        self._select(first)
        self.assertEqual(self.gw.select_same_type(), 2)
        self.assertEqual({n.entity_type for n in self.gw._selected_nodes()}, {"Person"})

        self._select(first)
        self.assertEqual(self.gw.invert_selection(), 2)
        self.assertEqual(
            {n.id for n in self.gw._selected_nodes()}, {second.id, third.id}
        )

    def test_align_and_distribute(self):
        first = self._add(0, 0, "A")
        second = self._add(50, 50, "B")
        third = self._add(250, 100, "C")
        self._select(first, second, third)

        self.assertTrue(self.gw.align_selected("left"))
        self.assertEqual({n.pos().x() for n in self._nodes()}, {0.0})

        first.setPos(0, 0)
        second.setPos(50, 50)
        third.setPos(250, 100)
        self.assertTrue(self.gw.distribute_selected("horizontal"))
        centers = sorted(n.pos().x() + n._width / 2 for n in self._nodes())
        self.assertAlmostEqual(centers[1] - centers[0], centers[2] - centers[1])

    def test_connect_selected_sequence_and_all_pairs(self):
        first = self._add(0, 0, "A")
        second = self._add(200, 50, "B")
        third = self._add(400, 100, "C")
        self._select(first, second, third)

        self.assertEqual(self.gw.connect_selected("sequence"), 2)
        self.assertEqual(len(self._edges()), 2)
        self.assertEqual(self.gw.connect_selected("all"), 1)
        self.assertEqual(len(self._edges()), 3)
        self.assertEqual(self.gw.connect_selected("all"), 0)

    def test_edges_attach_to_node_circles_from_any_direction(self):
        offsets = [(300, 0), (-300, 0), (0, 300), (0, -300), (240, 180)]
        for index, (dx, dy) in enumerate(offsets):
            source = self._add(index * 700, 0, f"source {index}")
            target = self._add(index * 700 + dx, dy, f"target {index}")
            edge = self.gw.add_edge(source, target)

            source_center = source.mapToScene(source._connection_center())
            target_center = target.mapToScene(target._connection_center())
            start = edge.path().elementAt(0)
            end = edge.path().currentPosition()

            self.assertAlmostEqual(
                math.hypot(start.x - source_center.x(), start.y - source_center.y()),
                source._connection_radius(),
                places=5,
            )
            self.assertAlmostEqual(
                math.hypot(end.x() - target_center.x(), end.y() - target_center.y()),
                target._connection_radius(),
                places=5,
            )

    def test_shift_drag_from_icon_creates_a_connection(self):
        self.gw.resize(800, 600)
        source = self._add(-150, 0, "source")
        target = self._add(150, 0, "target")
        self.gw.show()
        self.gw.centerOn(0, 60)
        QApplication.processEvents()

        source_pos = self.gw.mapFromScene(
            source.mapToScene(source._connection_center())
        )
        target_pos = self.gw.mapFromScene(
            target.mapToScene(target._connection_center())
        )
        QTest.mousePress(
            self.gw.viewport(),
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.ShiftModifier,
            source_pos,
        )
        QTest.mouseMove(self.gw.viewport(), target_pos, 20)
        QTest.mouseRelease(
            self.gw.viewport(),
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            target_pos,
        )
        QApplication.processEvents()

        self.assertEqual(len(self._edges()), 1)

    def test_shift_drag_to_label_does_not_create_a_connection(self):
        self.gw.resize(800, 600)
        source = self._add(-150, 0, "source")
        target = self._add(150, 0, "target")
        self.gw.show()
        self.gw.centerOn(0, 60)
        QApplication.processEvents()

        source_pos = self.gw.mapFromScene(
            source.mapToScene(source._connection_center())
        )
        target_label = self.gw.mapFromScene(target.mapToScene(QPointF(80, 86)))
        QTest.mousePress(
            self.gw.viewport(),
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.ShiftModifier,
            source_pos,
        )
        QTest.mouseMove(self.gw.viewport(), target_label, 20)
        QTest.mouseRelease(
            self.gw.viewport(),
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            target_label,
        )
        QApplication.processEvents()

        self.assertEqual(len(self._edges()), 0)

    def test_dragging_former_resize_corner_keeps_node_size_fixed(self):
        self.gw.resize(800, 600)
        node = self._add(0, 0, "node")
        self.gw.show()
        self.gw.centerOn(80, 60)
        QApplication.processEvents()

        former_resize_corner = self.gw.mapFromScene(node.mapToScene(QPointF(154, 114)))
        QTest.mousePress(
            self.gw.viewport(),
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            former_resize_corner,
        )
        QTest.mouseMove(
            self.gw.viewport(),
            former_resize_corner + QPointF(30, 25).toPoint(),
            20,
        )
        QTest.mouseRelease(
            self.gw.viewport(),
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            former_resize_corner + QPointF(30, 25).toPoint(),
        )
        QApplication.processEvents()

        self.assertEqual((node._width, node._height), (160, 120))

    def test_fit_selection_frames_only_selected_nodes(self):
        self._add(0, 0, "A")
        second = self._add(1000, 1000, "B")
        self._select(second)
        before = self.gw.transform().m11()
        self.assertTrue(self.gw.fit_selection())
        self.assertNotEqual(self.gw.transform().m11(), before)
        view_center = self.gw.mapToScene(self.gw.viewport().rect().center())
        target = second.sceneBoundingRect().center()
        self.assertAlmostEqual(view_center.x(), target.x(), delta=1.0)
        self.assertAlmostEqual(view_center.y(), target.y(), delta=1.0)

    def test_graph_view_does_not_create_a_minimap(self):
        self._add(0, 0, "Alice")
        self.assertFalse(hasattr(self.gw, "_minimap"))
        self.assertFalse(hasattr(self.gw, "set_minimap_visible"))

    def test_hovering_node_highlights_incoming_and_outgoing_edges(self):
        first = self._add(0, 0, "A")
        middle = self._add(300, 0, "B")
        last = self._add(600, 0, "C")
        incoming = self.gw.add_edge(first, middle)
        outgoing = self.gw.add_edge(middle, last)
        unrelated = self.gw.add_edge(first, last)

        event = QGraphicsSceneHoverEvent()
        middle.hoverEnterEvent(event)

        self.assertTrue(incoming._node_highlights)
        self.assertTrue(outgoing._node_highlights)
        self.assertFalse(unrelated._node_highlights)
        self.assertNotEqual(incoming._make_pen().color(), unrelated._make_pen().color())

        # Hovering another endpoint keeps a shared edge highlighted until both
        # nodes are left again.
        first.hoverEnterEvent(event)
        middle.hoverLeaveEvent(event)
        self.assertTrue(incoming._node_highlights)
        self.assertFalse(outgoing._node_highlights)

        first.hoverLeaveEvent(event)
        self.assertFalse(incoming._node_highlights)
        self.assertEqual(incoming._make_pen().color(), unrelated._make_pen().color())

    def test_selected_node_keeps_connections_highlighted(self):
        first = self._add(0, 0, "A")
        middle = self._add(300, 0, "B")
        last = self._add(600, 0, "C")
        incoming = self.gw.add_edge(first, middle)
        outgoing = self.gw.add_edge(middle, last)
        unrelated = self.gw.add_edge(first, last)

        event = QGraphicsSceneHoverEvent()
        middle.hoverEnterEvent(event)
        middle.setSelected(True)
        middle.hoverLeaveEvent(event)

        self.assertNotEqual(incoming._make_pen().color(), unrelated._make_pen().color())
        self.assertNotEqual(outgoing._make_pen().color(), unrelated._make_pen().color())

        middle.setSelected(False)
        self.assertEqual(incoming._make_pen().color(), unrelated._make_pen().color())
        self.assertEqual(outgoing._make_pen().color(), unrelated._make_pen().color())


class GraphNodeOpenMenuTest(unittest.TestCase):
    def setUp(self):
        self.gw = GraphWidget()
        self.gw._status_timer.stop()

    def test_geolocation_open_menu_has_multiple_map_providers(self):
        node = NodeItem(title="52.52, 13.405", entity_type="Geolocation")
        menu = self.gw._build_node_open_menu(node)
        maps_menu = next(
            action.menu()
            for action in menu.actions()
            if action.text() == "Open in Maps"
        )

        self.assertEqual(
            [action.text() for action in maps_menu.actions()],
            ["Google Maps", "Yandex Maps", "2GIS", "OpenStreetMap", "Bing Maps"],
        )
        with patch(
            "src.libs.graph_lib.QDesktopServices.openUrl", return_value=True
        ) as open_url:
            maps_menu.actions()[0].trigger()

        self.assertIn("query=52.52%2C13.405", open_url.call_args.args[0].toString())

    def test_local_image_and_document_open_with_system_handler(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            image_path = Path(temp_dir) / "photo.jpg"
            document_path = Path(temp_dir) / "report.pdf"
            image_path.write_bytes(b"image")
            document_path.write_bytes(b"document")

            location = NodeItem(title="52.52, 13.405", entity_type="Geolocation")
            location.evidence = [str(image_path)]
            open_menu = self.gw._build_node_open_menu(location)
            image_action = next(
                action
                for action in open_menu.actions()
                if action.text() == "Open Image in System Viewer"
            )
            with patch(
                "src.libs.graph_lib.QDesktopServices.openUrl", return_value=True
            ) as open_url:
                image_action.trigger()
            self.assertEqual(
                os.path.normcase(open_url.call_args.args[0].toLocalFile()),
                os.path.normcase(str(image_path)),
            )

            document = NodeItem(title="Report", entity_type="Document")
            document.content = f"Path: {document_path}"
            open_menu = self.gw._build_node_open_menu(document)
            file_action = next(
                action
                for action in open_menu.actions()
                if action.text() == "Open File in System Viewer"
            )
            with patch(
                "src.libs.graph_lib.QDesktopServices.openUrl", return_value=True
            ) as open_url:
                file_action.trigger()
            self.assertEqual(
                os.path.normcase(open_url.call_args.args[0].toLocalFile()),
                os.path.normcase(str(document_path)),
            )

    def test_telegram_post_link_is_not_treated_as_a_local_image(self):
        node = NodeItem(title="Post 12", entity_type="Telegram Photo")
        node.evidence = ["https://t.me/public_channel/12"]

        self.assertIsNone(self.gw._build_node_open_menu(node))


class GraphTransformUxTest(unittest.TestCase):
    def setUp(self):
        self.gw = GraphWidget()
        self.gw._status_timer.stop()
        self.controller = GraphTransformController(self.gw, {}, plugin_dir=None)

    def _nodes(self):
        return [i for i in self.gw._scene.items() if isinstance(i, NodeItem)]

    def _edges(self):
        return [i for i in self.gw._scene.items() if isinstance(i, EdgeItem)]

    def _transform(self, name="Fake Transform"):
        async def handler(value, modules):
            del modules
            return TransformResult(
                children=[
                    ChildNodeDef(
                        title=f"{value} result",
                        entity_type="Domain",
                        content="result",
                    )
                ]
            )

        return TransformDef(
            name=name,
            description="Test transform",
            input_types=["Username"],
            output_type="Domain",
            relationship="resolved_to",
            handler=handler,
        )

    def _node(self, title="alice"):
        node = self.gw.add_node(QPointF(10, 20), "Username")
        node.title = title
        node.update()
        return node

    def test_async_transform_is_one_undo_step_and_selects_results(self):
        node = self._node()
        self.gw._undo_stack.clear()
        count = asyncio.run(self.controller._execute_async(node, self._transform()))

        self.assertEqual(count, 1)
        self.assertEqual(len(self.gw._undo_stack), 1)
        children = [n for n in self.gw._selected_nodes() if n.title == "alice result"]
        self.assertEqual(len(children), 1)
        self.assertEqual(len(self._nodes()), 2)
        self.assertEqual(len(self._edges()), 1)

        self.assertTrue(self.gw.undo())
        self.assertEqual(len(self._nodes()), 1)
        self.assertEqual(len(self._edges()), 0)

    def test_execute_many_groups_everything_into_one_undo_step(self):
        first = self._node("alice")
        second = self._node("bob")
        self.gw._undo_stack.clear()
        asyncio.run(
            self.controller._execute_many_async([first, second], self._transform())
        )

        self.assertEqual(len(self.gw._undo_stack), 1)
        titles = sorted(n.title for n in self._nodes())
        self.assertEqual(titles, ["alice", "alice result", "bob", "bob result"])
        self.assertEqual(
            {n.title for n in self.gw._selected_nodes()},
            {"alice result", "bob result"},
        )

        self.assertTrue(self.gw.undo())
        self.assertEqual(len(self._nodes()), 2)
        self.assertEqual(len(self._edges()), 0)

    def test_transform_subtree_expands_downward_with_content_aware_spacing(self):
        root = self._node()
        result = TransformResult(
            children=[
                ChildNodeDef(
                    title="Gift 1",
                    entity_type="Telegram Gift",
                    content="\n".join(f"Field {i}: value" for i in range(18)),
                    children=[
                        ChildNodeDef(
                            title="Giver 1",
                            entity_type="Telegram Profile",
                            content="\n".join(f"Detail {i}: value" for i in range(6)),
                        )
                    ],
                ),
                ChildNodeDef(
                    title="Gift 2",
                    entity_type="Telegram Gift",
                    content="\n".join(f"Field {i}: value" for i in range(8)),
                    children=[
                        ChildNodeDef(
                            title="Giver 2",
                            entity_type="Telegram Profile",
                            content="\n".join(f"Detail {i}: value" for i in range(6)),
                        )
                    ],
                ),
            ]
        )
        transform = TransformDef(
            name="Gifts",
            description="Test nested transform",
            input_types=["Username"],
            output_type="Telegram Gift",
            relationship="associated_with",
            handler=lambda value, modules: result,
        )
        self.controller.apply_result(root, transform, result)
        self.assertEqual(len(self._nodes()), 5)

        by_title = {node.title: node for node in self._nodes()}
        rect = lambda node: (  # noqa: E731
            node.pos().x(),
            node.pos().y(),
            node._width,
            node._height,
        )
        for title in ("Gift 1", "Gift 2"):
            gift = by_title[title]
            self.assertGreaterEqual(
                gift.pos().y(), root.pos().y() + root._height + CHILD_V_GAP
            )
            giver = by_title[title.replace("Gift", "Giver")]
            self.assertGreaterEqual(
                giver.pos().y(), gift.pos().y() + gift._height + CHILD_V_GAP
            )

        for i, a in enumerate(self._nodes()):
            for b in self._nodes()[i + 1 :]:
                self.assertFalse(
                    rects_overlap(rect(a), rect(b), CHILD_CLEARANCE),
                    f"{a.title} overlaps {b.title}",
                )
        for edge in self._edges():
            self.assertEqual((edge.source_port, edge.target_port), ("bottom", "top"))
