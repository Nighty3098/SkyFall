"""Tests for graph placement helpers and entity/relationship normalisation."""

import unittest

from src.libs.graph_lib import (
    auto_ports,
    normalize_entity_type,
    normalize_relationship,
)
from src.modules.graph_layout import (
    CHILD_CLEARANCE,
    CHILD_H_GAP,
    CHILD_V_GAP,
    NODE_HEIGHT,
    NODE_WIDTH,
    FreeSlotFinder,
    child_arc_positions,
    child_tree_positions,
    compute_hierarchical_layout,
    compute_layout,
    find_free_slot,
    graph_centroid,
    rects_overlap,
)


class FindFreeSlotTest(unittest.TestCase):
    def test_avoids_occupied_rectangles(self):
        occupied = [(0, 0, NODE_WIDTH, NODE_HEIGHT)]
        pos = find_free_slot(occupied, anchor=(NODE_WIDTH / 2, NODE_HEIGHT / 2))
        rect = (pos[0], pos[1], NODE_WIDTH, NODE_HEIGHT)
        self.assertFalse(rects_overlap(rect, occupied[0], padding=8))

    def test_stays_near_the_anchor(self):
        pos = find_free_slot([], anchor=(1000.0, -500.0), radius=240.0)
        cx = pos[0] + NODE_WIDTH / 2
        cy = pos[1] + NODE_HEIGHT / 2
        self.assertLess(abs(cx - 1000.0), 240.0 + NODE_WIDTH)
        self.assertLess(abs(cy + 500.0), 240.0 + NODE_HEIGHT)

    def test_pushes_out_when_ring_is_full(self):
        anchor = (0.0, 0.0)
        occupied = []
        positions = []
        for _ in range(10):
            pos = find_free_slot(occupied, anchor=anchor)
            rect = (pos[0], pos[1], NODE_WIDTH, NODE_HEIGHT)
            for other in occupied:
                self.assertFalse(rects_overlap(rect, other, padding=8))
            occupied.append(rect)
            positions.append(rect)
        self.assertEqual(len({(round(x), round(y)) for x, y, _, _ in positions}), 10)


class FreeSlotFinderTest(unittest.TestCase):
    def test_incremental_finder_matches_brute_force_rings(self):
        import math

        anchor = (0.0, 0.0)
        size = (NODE_WIDTH, 180.0)
        pad = CHILD_CLEARANCE
        occupied = []
        finder = FreeSlotFinder(padding=pad)
        base_angles = [math.radians(-90 + i * 30) for i in range(12)]

        def reference():
            for ring in range(16):
                r = 260.0 + ring * 130.0
                phase = math.radians(ring * 15.0)
                for base in base_angles:
                    angle = base + phase
                    x = anchor[0] + r * math.cos(angle) - size[0] / 2
                    y = anchor[1] + r * math.sin(angle) - size[1] / 2
                    candidate = (x, y, size[0], size[1])
                    if all(
                        not rects_overlap(candidate, other, padding=pad)
                        for other in occupied
                    ):
                        return (x, y)
            return (anchor[0] - size[0] / 2, anchor[1] + 260.0 + 16 * 130.0)

        for _ in range(80):
            expected = reference()
            actual = finder.find(anchor=anchor, size=size, radius=260.0)
            self.assertEqual(actual, expected)
            rect = (*actual, *size)
            occupied.append(rect)
            finder.add(rect)


class ChildArcTest(unittest.TestCase):
    def test_single_child_is_placed_below_parent(self):
        ((x, y),) = child_arc_positions((0, 0), 1)
        self.assertGreaterEqual(y, NODE_HEIGHT + CHILD_V_GAP)
        self.assertAlmostEqual(x + NODE_WIDTH / 2.0, NODE_WIDTH / 2.0)

    def test_count_matches(self):
        self.assertEqual(len(child_arc_positions((0, 0), 5)), 5)

    def test_children_are_spread_out_below_parent(self):
        positions = child_arc_positions((0, 0), 4)
        self.assertEqual(len({(round(x), round(y)) for x, y in positions}), 4)
        self.assertTrue(all(y >= NODE_HEIGHT + CHILD_V_GAP for _, y in positions))
        xs = sorted(x for x, _ in positions)
        gaps = [b - a - NODE_WIDTH for a, b in zip(xs, xs[1:])]
        self.assertTrue(all(gap >= CHILD_H_GAP for gap in gaps))


class ChildTreePositionsTest(unittest.TestCase):
    def test_nested_tree_expands_downward_without_overlap(self):
        # Profile (tall) -> two Gift cards (different heights) -> Givers.
        specs = [
            {
                "id": "gift1",
                "size": (160, 340),
                "children": [
                    {"id": "giver1", "size": (160, 220), "children": []},
                    {"id": "giver2", "size": (160, 220), "children": []},
                ],
            },
            {
                "id": "gift2",
                "size": (160, 180),
                "children": [
                    {"id": "giver3", "size": (160, 220), "children": []},
                ],
            },
        ]
        root = (100.0, 50.0, 160.0, 260.0)
        positions = child_tree_positions(root, specs)
        rects = {
            "root": root,
            "gift1": (*positions["gift1"], 160, 340),
            "gift2": (*positions["gift2"], 160, 180),
            "giver1": (*positions["giver1"], 160, 220),
            "giver2": (*positions["giver2"], 160, 220),
            "giver3": (*positions["giver3"], 160, 220),
        }
        for nid, rect in rects.items():
            if nid == "root":
                continue
            self.assertGreaterEqual(rect[1], root[1] + root[3] + CHILD_V_GAP)
        for giver in ("giver1", "giver2"):
            self.assertGreaterEqual(
                rects[giver][1], rects["gift1"][1] + rects["gift1"][3] + CHILD_V_GAP
            )
        self.assertGreaterEqual(
            rects["giver3"][1], rects["gift2"][1] + rects["gift2"][3] + CHILD_V_GAP
        )
        ids = list(rects)
        for i, a in enumerate(ids):
            for b in ids[i + 1 :]:
                self.assertFalse(
                    rects_overlap(rects[a], rects[b]),
                    f"{a} overlaps {b}: {rects[a]} vs {rects[b]}",
                )

    def test_horizontal_gap_matches_minimum(self):
        specs = [
            {"id": "a", "size": (160, 140), "children": []},
            {"id": "b", "size": (160, 400), "children": []},
            {"id": "c", "size": (160, 140), "children": []},
        ]
        positions = child_tree_positions((0, 0, 160, 120), specs)
        xs = sorted(positions[nid][0] for nid in "abc")
        for a, b in zip(xs, xs[1:]):
            self.assertAlmostEqual(b - a - 160, CHILD_H_GAP)
        # All siblings share the same top edge, below the tallest parent bottom.
        self.assertEqual(len({positions[nid][1] for nid in "abc"}), 1)
        self.assertGreaterEqual(positions["a"][1], 120 + CHILD_V_GAP)

    def test_clears_existing_nodes_below_parent(self):
        occupied = [(0, 210, 160, 300)]
        specs = [{"id": "a", "size": (160, 180), "children": []}]
        positions = child_tree_positions((0, 0, 160, 120), specs, occupied=occupied)
        ((x, y),) = positions.values()
        self.assertGreaterEqual(y, 210 + 300 + CHILD_V_GAP)
        self.assertFalse(rects_overlap((x, y, 160, 180), occupied[0], CHILD_CLEARANCE))


class HierarchicalLayoutTest(unittest.TestCase):
    def _chain(self, length):
        nodes = [{"id": f"n{i}"} for i in range(length)]
        edges = [{"source": f"n{i}", "target": f"n{i + 1}"} for i in range(length - 1)]
        return nodes, edges

    def test_root_is_placed_at_top(self):
        nodes, edges = self._chain(4)
        positions = compute_hierarchical_layout(nodes, edges).positions
        ys = {nid: y for nid, (_, y) in positions.items()}
        self.assertEqual(min(ys, key=ys.get), "n0")
        self.assertLess(ys["n0"], ys["n3"])

    def test_levels_have_even_vertical_spacing(self):
        nodes, edges = self._chain(5)
        positions = compute_hierarchical_layout(nodes, edges).positions
        ys = sorted({round(y, 6) for _, y in positions.values()})
        gaps = {round(b - a, 6) for a, b in zip(ys, ys[1:])}
        self.assertEqual(len(gaps), 1)

    def test_siblings_do_not_overlap(self):
        nodes = [
            {"id": "root"},
            {"id": "a"},
            {"id": "b"},
            {"id": "c"},
        ]
        edges = [
            {"source": "root", "target": "a"},
            {"source": "root", "target": "b"},
            {"source": "root", "target": "c"},
        ]
        positions = compute_hierarchical_layout(nodes, edges).positions
        xs = sorted(positions[nid][0] for nid in ("a", "b", "c"))
        self.assertGreaterEqual(xs[1] - xs[0], NODE_WIDTH)
        self.assertGreaterEqual(xs[2] - xs[1], NODE_WIDTH)

    def test_variable_card_heights_do_not_overlap(self):
        nodes = [
            {"id": "root", "width": 160, "height": 120},
            {"id": "short", "width": 160, "height": 140},
            {"id": "tall", "width": 160, "height": 480},
            {"id": "leaf", "width": 160, "height": 200},
        ]
        edges = [
            {"source": "root", "target": "short"},
            {"source": "root", "target": "tall"},
            {"source": "tall", "target": "leaf"},
        ]
        positions = compute_hierarchical_layout(nodes, edges).positions
        boxes = {
            nid: (x - 160 / 2, y - h / 2, 160, h)
            for nid, (x, y) in positions.items()
            for h in [next(n["height"] for n in nodes if n["id"] == nid)]
        }
        for a, ra in boxes.items():
            for b, rb in boxes.items():
                if a < b:
                    self.assertFalse(rects_overlap(ra, rb), f"{a} overlaps {b}")


class LayoutAlgorithmTest(unittest.TestCase):
    ALGORITHMS = (
        "spring",
        "kamada_kawai",
        "shell",
        "spectral",
        "circular",
        "hierarchical",
    )

    def _graph(self, count):
        nodes = [{"id": f"n{i}"} for i in range(count)]
        edges = [{"source": f"n{i}", "target": f"n{i + 1}"} for i in range(count - 1)]
        return nodes, edges

    def test_every_algorithm_places_all_nodes(self):
        nodes, edges = self._graph(12)
        for algorithm in self.ALGORITHMS:
            with self.subTest(algorithm=algorithm):
                positions = compute_layout(nodes, edges, algorithm=algorithm).positions
                self.assertEqual(set(positions), {n["id"] for n in nodes})

    def test_non_hierarchical_span_is_bounded(self):
        nodes, edges = self._graph(12)
        for algorithm in self.ALGORITHMS:
            if algorithm == "hierarchical":
                continue
            with self.subTest(algorithm=algorithm):
                positions = compute_layout(nodes, edges, algorithm=algorithm).positions
                xs = [x for x, _ in positions.values()]
                ys = [y for _, y in positions.values()]
                span = max(max(xs) - min(xs), max(ys) - min(ys))
                # Roughly four node-widths for a 12 node graph.
                self.assertLess(span, NODE_WIDTH * 8)

    def test_repeated_layout_does_not_drift(self):
        nodes, edges = self._graph(10)
        first = compute_layout(nodes, edges, algorithm="spring").positions
        second = compute_layout(nodes, edges, algorithm="spring").positions
        for nid in first:
            self.assertAlmostEqual(first[nid][0], second[nid][0], places=4)
            self.assertAlmostEqual(first[nid][1], second[nid][1], places=4)


class CentroidTest(unittest.TestCase):
    def test_centroid_of_empty_is_origin(self):
        self.assertEqual(graph_centroid([]), (0.0, 0.0))

    def test_centroid_of_rectangles(self):
        cx, cy = graph_centroid([(0, 0, 100, 100), (100, 100, 100, 100)])
        self.assertEqual((cx, cy), (100.0, 100.0))


class NormalizeEntityTypeTest(unittest.TestCase):
    def test_canonical_and_case_insensitive(self):
        self.assertEqual(normalize_entity_type("domain"), "Domain")
        self.assertEqual(normalize_entity_type("  Username "), "Username")

    def test_aliases(self):
        self.assertEqual(normalize_entity_type("handle"), "Username")
        self.assertEqual(normalize_entity_type("wallet"), "Crypto")
        self.assertEqual(normalize_entity_type("location"), "Geolocation")

    def test_maltego_style_aliases(self):
        self.assertEqual(normalize_entity_type("uri"), "URL")
        self.assertEqual(normalize_entity_type("cidr"), "Netblock")
        self.assertEqual(normalize_entity_type("tls_cert"), "Certificate")
        self.assertEqual(normalize_entity_type("sha256"), "Hash")
        self.assertEqual(normalize_entity_type("social_media"), "SocialMedia")
        self.assertEqual(normalize_entity_type("router"), "Device")
        self.assertEqual(normalize_entity_type("file"), "Document")
        self.assertEqual(normalize_entity_type("dns_server"), "Nameserver")
        self.assertEqual(normalize_entity_type("keyword"), "Phrase")

    def test_unknown_returns_empty(self):
        self.assertEqual(normalize_entity_type("nanobot"), "")
        self.assertEqual(normalize_entity_type(None), "")


class NormalizeRelationshipTest(unittest.TestCase):
    def test_canonical_values(self):
        self.assertEqual(normalize_relationship("owns"), "owns")
        self.assertEqual(normalize_relationship("Resolved-To"), "resolved_to")

    def test_aliases(self):
        self.assertEqual(normalize_relationship("employed_by"), "works_at")
        self.assertEqual(normalize_relationship("lives in"), "located_at")

    def test_maltego_style_aliases(self):
        self.assertEqual(normalize_relationship("subdomain"), "subdomain_of")
        self.assertEqual(normalize_relationship("has_port"), "has_port")
        self.assertEqual(normalize_relationship("ssl"), "secured_by")
        self.assertEqual(normalize_relationship("issuer"), "issued_by")
        self.assertEqual(normalize_relationship("aka"), "aliases")
        self.assertEqual(normalize_relationship("mentioned_in"), "mentions")
        self.assertEqual(normalize_relationship("redirected_to"), "redirects_to")

    def test_unknown_is_kept(self):
        self.assertEqual(normalize_relationship("paid_for"), "paid_for")

    def test_empty_defaults_to_associated(self):
        self.assertEqual(normalize_relationship(""), "associated_with")
        self.assertEqual(normalize_relationship(None), "associated_with")


class _FakeNode:
    def __init__(self, x, y, w=NODE_WIDTH, h=NODE_HEIGHT):
        self._x = x
        self._y = y
        self._width = w
        self._height = h

    def scenePos(self):  # noqa: N802 - mirrors the Qt API
        from PySide6.QtCore import QPointF

        return QPointF(self._x, self._y)


class AutoPortsTest(unittest.TestCase):
    def test_horizontal_neighbours(self):
        left = _FakeNode(0, 0)
        right = _FakeNode(600, 0)
        self.assertEqual(auto_ports(left, right), ("right", "left"))
        self.assertEqual(auto_ports(right, left), ("left", "right"))

    def test_vertical_neighbours(self):
        top = _FakeNode(0, 0)
        bottom = _FakeNode(0, 600)
        self.assertEqual(auto_ports(top, bottom), ("bottom", "top"))
        self.assertEqual(auto_ports(bottom, top), ("top", "bottom"))


if __name__ == "__main__":
    unittest.main()
