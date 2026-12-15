import os
import unittest
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPointF  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from src.controllers import graph_layout_controller as layout_module  # noqa: E402
from src.controllers.graph_layout_controller import GraphLayoutController  # noqa: E402
from src.libs.graph_lib import GraphWidget  # noqa: E402
from src.modules.graph_layout import LAYOUT_ALGORITHMS, compute_layout  # noqa: E402

_APP = None


def _app():
    global _APP
    _APP = QApplication.instance() or QApplication([])
    return _APP


class GraphLayoutControllerTest(unittest.TestCase):
    def setUp(self):
        _app()

    def test_layout_menu_action_applies_to_selected_nodes_only(self):
        graph = GraphWidget()
        first = graph._add_node_now(QPointF(0, 0))
        second = graph._add_node_now(QPointF(400, 0))
        third = graph._add_node_now(QPointF(900, 0))
        graph._add_edge_now(first, second)
        graph._add_edge_now(second, third)
        first.setSelected(True)
        second.setSelected(True)
        unchanged_position = third.pos()
        calls = []

        def fake_layout(nodes, edges, algorithm):
            calls.append((nodes, edges, algorithm))
            return SimpleNamespace(
                positions={nodes[0]["id"]: (0, 0), nodes[1]["id"]: (300, 0)}
            )

        with (
            mock.patch.object(layout_module, "compute_layout", fake_layout),
            mock.patch.object(graph, "fit_to_view", lambda: None),
        ):
            controller = GraphLayoutController(None, graph)
            controller.apply_layout("circular")

        nodes, edges, algorithm = calls[0]
        self.assertEqual({node["id"] for node in nodes}, {first.id, second.id})
        self.assertEqual(len(edges), 1)
        self.assertEqual(
            (edges[0]["source"], edges[0]["target"]), (first.id, second.id)
        )
        self.assertEqual(algorithm, "circular")
        self.assertNotEqual(first.pos(), QPointF(0, 0))
        self.assertNotEqual(second.pos(), QPointF(400, 0))
        self.assertEqual(third.pos(), unchanged_position)

    def test_layout_without_selection_applies_to_entire_graph(self):
        graph = GraphWidget()
        first = graph._add_node_now(QPointF(0, 0))
        second = graph._add_node_now(QPointF(400, 0))
        calls = []

        def fake_layout(nodes, edges, algorithm):
            calls.append(nodes)
            return SimpleNamespace(positions={node["id"]: (0, 0) for node in nodes})

        with (
            mock.patch.object(layout_module, "compute_layout", fake_layout),
            mock.patch.object(graph, "fit_to_view", lambda: None),
        ):
            controller = GraphLayoutController(None, graph)
            controller.apply_layout("spring")

        self.assertEqual({node["id"] for node in calls[0]}, {first.id, second.id})

    def test_telegram_layout_is_available_and_clusters_telegram_entities(self):
        nodes = [
            {"id": "channel:news", "entity_type": "Organization"},
            {"id": "user:alice", "entity_type": "Person"},
            {"id": "user:bob", "entity_type": "Person"},
            {"id": "user:carol", "entity_type": "Person"},
            {"id": "domain:example.org", "entity_type": "Domain"},
        ]
        edges = [
            {
                "source": "channel:news",
                "target": "user:alice",
                "label": "member · posted x3",
            },
            {"source": "user:alice", "target": "user:bob", "label": "replier x2"},
            {"source": "user:bob", "target": "user:carol", "label": "forwarded"},
            {
                "source": "user:alice",
                "target": "domain:example.org",
                "label": "mentions",
            },
        ]

        result = compute_layout(nodes, edges, algorithm="telegram")

        self.assertEqual(LAYOUT_ALGORITHMS["telegram"], "Telegram Hub-and-Cluster")
        self.assertEqual(set(result.positions), {node["id"] for node in nodes})
        channel_x, channel_y = result.positions["channel:news"]
        alice_x, alice_y = result.positions["user:alice"]
        carol_x, carol_y = result.positions["user:carol"]
        self.assertLess((alice_x - channel_x) ** 2 + (alice_y - channel_y) ** 2, 500**2)
        self.assertLess((carol_x - channel_x) ** 2 + (carol_y - channel_y) ** 2, 500**2)
        self.assertEqual(
            result.positions,
            compute_layout(nodes, edges, algorithm="telegram").positions,
        )


if __name__ == "__main__":
    unittest.main()
