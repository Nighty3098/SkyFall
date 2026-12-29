"""Tests for the graph bridge's agent-facing node/edge semantics."""

import os
import socket
import struct
import time
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from src import graph_bridge  # noqa: E402
from src.controllers.graph_transform_controller import (
    GraphTransformController,  # noqa: E402
)
from src.graph_bridge import GraphBridgeServer  # noqa: E402
from src.libs.graph_lib import EdgeItem, GraphWidget, NodeItem  # noqa: E402
from src.transforms import ChildNodeDef, TransformDef, TransformResult  # noqa: E402

_app = QApplication.instance() or QApplication([])


class GraphBridgeServerTest(unittest.TestCase):
    def setUp(self):
        self.gw = GraphWidget()
        self.server = GraphBridgeServer()
        self.server._graph_widget = self.gw
        self.server._node_item_cls = NodeItem

    def tearDown(self):
        self.server.stop()

    def _nodes(self):
        return [i for i in self.gw._scene.items() if isinstance(i, NodeItem)]

    def _edges(self):
        return [i for i in self.gw._scene.items() if isinstance(i, EdgeItem)]

    def test_add_node_creates_and_places(self):
        res = self.server._add_node({"title": "example.com", "entity_type": "domain"})
        self.assertTrue(res["created"])
        self.assertEqual(res["entity_type"], "Domain")
        self.assertEqual(len(self._nodes()), 1)

    def test_add_node_rejects_unknown_type(self):
        res = self.server._add_node({"title": "x", "entity_type": "nanobot"})
        self.assertIn("error", res)
        self.assertIn("Person", res["valid_entity_types"])
        self.assertEqual(len(self._nodes()), 0)

    def test_add_node_requires_title(self):
        self.assertIn("error", self.server._add_node({"title": "  "}))

    def test_add_node_accepts_maltego_style_types(self):
        cases = {
            "url": "URL",
            "asn": "ASN",
            "cidr": "Netblock",
            "port": "Port",
            "tls_cert": "Certificate",
            "sha256": "Hash",
            "social_media": "SocialMedia",
            "file": "Document",
            "dns_server": "Nameserver",
        }
        for index, (raw, expected) in enumerate(cases.items()):
            res = self.server._add_node({"title": f"value-{index}", "entity_type": raw})
            self.assertEqual(res.get("entity_type"), expected, raw)

    def test_add_edge_accepts_new_relationship_vocabulary(self):
        a = self.server._add_node({"title": "a.example", "entity_type": "Domain"})
        b = self.server._add_node({"title": "b.example", "entity_type": "Domain"})
        res = self.server._add_edge(
            {
                "source_id": a["node_id"],
                "target_id": b["node_id"],
                "relationship": "subdomain",
            }
        )
        self.assertTrue(res["created"])
        self.assertEqual(res["relationship"], "subdomain_of")
        self.assertTrue(res["relationship_known"])

    def test_add_node_deduplicates_and_merges(self):
        first = self.server._add_node({"title": "alice", "entity_type": "Username"})
        second = self.server._add_node(
            {"title": "alice", "entity_type": "Username", "content": "found on X"}
        )
        self.assertFalse(second["created"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(first["node_id"], second["node_id"])
        self.assertEqual(len(self._nodes()), 1)
        self.assertIn("found on X", self._nodes()[0].content)

    def test_add_node_allow_duplicate(self):
        self.server._add_node({"title": "alice", "entity_type": "Username"})
        self.server._add_node(
            {
                "title": "alice",
                "entity_type": "Username",
                "allow_duplicate": True,
            }
        )
        self.assertEqual(len(self._nodes()), 2)

    def test_anchored_nodes_do_not_overlap(self):
        anchor = self.server._add_node({"title": "alice", "entity_type": "Username"})
        for i in range(6):
            self.server._add_node(
                {
                    "title": f"site{i}.com",
                    "entity_type": "Domain",
                    "anchor_id": anchor["node_id"],
                }
            )
        nodes = self._nodes()
        for i, a in enumerate(nodes):
            for b in nodes[i + 1 :]:
                separated = (
                    abs(a.pos().x() - b.pos().x()) >= a._width
                    or abs(a.pos().y() - b.pos().y()) >= a._height
                )
                self.assertTrue(separated)

    def test_add_edge_auto_ports_and_dedupe(self):
        a = self.server._add_node({"title": "a.com", "entity_type": "Domain"})
        b = self.server._add_node({"title": "b.com", "entity_type": "Domain"})
        res = self.server._add_edge(
            {
                "source_id": a["node_id"],
                "target_id": b["node_id"],
                "relationship": "owns",
            }
        )
        self.assertTrue(res["created"])
        self.assertIn(res["source_port"], {"left", "right", "top", "bottom"})
        dup = self.server._add_edge(
            {
                "source_id": b["node_id"],
                "target_id": a["node_id"],
                "relationship": "resolved_to",
            }
        )
        self.assertFalse(dup["created"])
        self.assertTrue(dup["duplicate"])
        self.assertEqual(len(self._edges()), 1)

    def test_add_edge_rejects_self_loop(self):
        a = self.server._add_node({"title": "a.com", "entity_type": "Domain"})
        res = self.server._add_edge(
            {"source_id": a["node_id"], "target_id": a["node_id"]}
        )
        self.assertIn("error", res)
        self.assertEqual(len(self._edges()), 0)

    def test_build_maps_refs(self):
        res = self.server._build(
            {
                "nodes": [
                    {"ref": "p", "title": "@alice", "entity_type": "Username"},
                    {
                        "ref": "e",
                        "title": "a@b.com",
                        "entity_type": "Email",
                        "anchor": "p",
                    },
                ],
                "edges": [
                    {"source": "p", "target": "e", "relationship": "registered_at"}
                ],
            }
        )
        self.assertEqual(len(res["node_ids"]), 2)
        self.assertEqual(len(res["nodes"]), 2)
        self.assertEqual(len(res["edges"]), 1)
        self.assertTrue(res["edges"][0]["created"])

    def test_receive_exactly_reads_fragmented_header_and_body(self):
        payload = b'{"action":"test"}'

        class FragmentedSocket:
            def __init__(self, data):
                self.data = data

            def gettimeout(self):
                return None

            def settimeout(self, timeout):
                pass

            def recv(self, size):
                result, self.data = self.data[:1], self.data[1:]
                return result

        frame = struct.pack("!I", len(payload)) + payload
        self.assertEqual(
            graph_bridge._recv_msg(FragmentedSocket(frame)), {"action": "test"}
        )

    def test_receive_rejects_oversized_frame_before_body_read(self):
        class HeaderOnlySocket:
            def __init__(self):
                self.reads = 0

            def gettimeout(self):
                return None

            def settimeout(self, timeout):
                pass

            def recv(self, size):
                self.reads += 1
                return struct.pack("!I", graph_bridge.MAX_FRAME_SIZE + 1)

        sock = HeaderOnlySocket()
        with self.assertRaises(ValueError):
            graph_bridge._recv_msg(sock)
        self.assertEqual(sock.reads, 1)

    def test_invocation_timeout_cancels_queued_mutation(self):
        class Signal:
            def emit(self, invocation):
                self.invocation = invocation

        class Worker:
            execute = Signal()

        self.server._worker = Worker()
        called = []
        with mock.patch.object(graph_bridge, "MAIN_THREAD_INVOKE_TIMEOUT", 0.01):
            result = self.server._invoke_on_main(lambda: called.append(True))
        self.assertEqual(
            result, {"error": "Graph bridge main-thread invocation timed out"}
        )
        self.server._worker.execute.invocation.execute()
        self.assertEqual(called, [])

    def test_stop_closes_idle_clients_and_joins_workers(self):
        listener = socket.socket()
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        listener.close()
        clients = []
        overflow_client = None
        with (
            mock.patch.object(graph_bridge, "GRAPH_BRIDGE_PORT", port),
            mock.patch.object(graph_bridge, "MAX_CLIENTS", 1),
            mock.patch.object(graph_bridge, "CLIENT_READ_TIMEOUT", 5),
        ):
            self.server.start(self.gw, NodeItem, "test-token")
            client = socket.create_connection(("127.0.0.1", port))
            clients.append(client)
            deadline = time.monotonic() + 1
            while not self.server._clients and time.monotonic() < deadline:
                time.sleep(0.01)
            self.assertEqual(len(self.server._clients), 1)
            overflow_client = socket.create_connection(("127.0.0.1", port))
            overflow_client.settimeout(1)
            self.assertEqual(overflow_client.recv(1), b"")
            client_threads = list(self.server._clients.values())
            self.server.stop()
            self.assertEqual(self.server._clients, {})
            self.assertFalse(any(thread.is_alive() for thread in client_threads))
        for client in clients:
            client.close()
        if overflow_client is not None:
            overflow_client.close()

    def test_idle_client_read_deadline_releases_worker(self):
        listener = socket.socket()
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        listener.close()
        with (
            mock.patch.object(graph_bridge, "GRAPH_BRIDGE_PORT", port),
            mock.patch.object(graph_bridge, "CLIENT_READ_TIMEOUT", 0.1),
        ):
            self.server.start(self.gw, NodeItem, "test-token")
            client = socket.create_connection(("127.0.0.1", port))
            client.settimeout(1)
            deadline = time.monotonic() + 1
            while not self.server._clients and time.monotonic() < deadline:
                time.sleep(0.01)
            while self.server._clients and time.monotonic() < deadline:
                time.sleep(0.01)
            self.assertEqual(self.server._clients, {})
            self.assertEqual(client.recv(1), b"")
            client.close()


class _FakeTransformRegistry:
    def __init__(self, transforms):
        self._transforms = transforms

    def get_transforms(self, entity_type):
        return [
            transform
            for transform in self._transforms
            if entity_type in transform.input_types
        ]

    def get_all_types(self):
        return sorted(
            {etype for transform in self._transforms for etype in transform.input_types}
        )


class GraphBridgeTransformTest(unittest.TestCase):
    def setUp(self):
        self.gw = GraphWidget()
        self.server = GraphBridgeServer()
        self.server._graph_widget = self.gw
        self.server._node_item_cls = NodeItem
        self.controller = GraphTransformController(self.gw, {}, plugin_dir=None)
        self.controller._registry = _FakeTransformRegistry(
            [
                TransformDef(
                    name="Fake Lookup",
                    description="Fake transform for bridge tests",
                    input_types=["Domain"],
                    output_type="Custom",
                    relationship="related_to",
                    handler=self._handler,
                )
            ]
        )
        self.server._transform_controller = self.controller

    def tearDown(self):
        self.server.stop()

    async def _handler(self, value, modules):
        return TransformResult(
            children=[
                ChildNodeDef(
                    title=f"child of {value}",
                    entity_type="Custom",
                    content=value,
                    evidence=["https://example.com"],
                )
            ],
            content="ok",
            evidence=["https://example.com"],
        )

    def _add_domain(self):
        return self.server._add_node({"title": "example.com", "entity_type": "domain"})[
            "node_id"
        ]

    def test_list_transforms_for_node(self):
        node_id = self._add_domain()
        listing = self.server._list_transforms({"node_id": node_id})
        self.assertEqual(listing["entity_type"], "Domain")
        self.assertEqual(
            [item["name"] for item in listing["transforms"]], ["Fake Lookup"]
        )

    def test_list_transforms_for_entity_type_and_all_types(self):
        by_type = self.server._list_transforms({"entity_type": "Domain"})
        self.assertEqual(by_type["entity_type"], "Domain")
        self.assertEqual(len(by_type["transforms"]), 1)
        all_types = self.server._list_transforms({})
        self.assertEqual(list(all_types["entity_types"]), ["Domain"])

    def test_list_transforms_requires_controller(self):
        self.server._transform_controller = None
        self.assertIn("error", self.server._list_transforms({}))

    def test_run_transform_materializes_children(self):
        node_id = self._add_domain()
        with mock.patch.object(
            self.server,
            "_invoke_on_main",
            side_effect=lambda func, *args: func(*args),
        ):
            result = self.server._run_transform(
                {"node_id": node_id, "transform": "Fake Lookup"}
            )
        self.assertEqual(result["created"], 1)
        self.assertEqual(result["children"][0]["title"], "child of example.com")

        nodes = [item for item in self.gw._scene.items() if isinstance(item, NodeItem)]
        edges = [item for item in self.gw._scene.items() if isinstance(item, EdgeItem)]
        self.assertEqual(len(nodes), 2)
        self.assertEqual(len(edges), 1)
        child = next(node for node in nodes if node.id != node_id)
        self.assertEqual(child.title, "child of example.com")
        self.assertEqual(child.evidence, ["https://example.com"])
        self.assertEqual(edges[0].relationship_type, "related_to")

    def test_run_transform_materializes_nested_children(self):
        def nested_handler(value, modules):
            return TransformResult(
                children=[
                    ChildNodeDef(
                        title="Cherry #7",
                        entity_type="Telegram Gift",
                        relationship="associated_with",
                        children=[
                            ChildNodeDef(
                                title="First Giver",
                                entity_type="Telegram Profile",
                                relationship="gifted_by",
                            )
                        ],
                    )
                ],
                content="ok",
            )

        self.controller._registry = _FakeTransformRegistry(
            [
                TransformDef(
                    name="Gift Lookup",
                    input_types=["Telegram Profile"],
                    output_type="Telegram Gift",
                    relationship="associated_with",
                    handler=nested_handler,
                )
            ]
        )
        node_id = self.server._add_node(
            {"title": "Gift Recipient", "entity_type": "Telegram Profile"}
        )["node_id"]
        with mock.patch.object(
            self.server,
            "_invoke_on_main",
            side_effect=lambda func, *args: func(*args),
        ):
            result = self.server._run_transform(
                {"node_id": node_id, "transform": "Gift Lookup"}
            )

        self.assertEqual(result["created"], 2)
        nodes = [item for item in self.gw._scene.items() if isinstance(item, NodeItem)]
        edges = [item for item in self.gw._scene.items() if isinstance(item, EdgeItem)]
        self.assertEqual(
            {node.title for node in nodes},
            {"Gift Recipient", "Cherry #7", "First Giver"},
        )
        relations = {
            (edge.source.title, edge.target.title): edge.relationship_type
            for edge in edges
        }
        self.assertEqual(
            relations,
            {
                ("Gift Recipient", "Cherry #7"): "associated_with",
                ("Cherry #7", "First Giver"): "gifted_by",
            },
        )
        self.assertEqual(result["children"][0]["children"][0]["title"], "First Giver")
        self.assertEqual(
            result["children"][0]["children"][0]["relationship"], "gifted_by"
        )

    def test_client_run_transform_uses_extended_timeout(self):
        from src.graph_bridge import TRANSFORM_TIMEOUT, GraphBridgeClient

        client = GraphBridgeClient(token="test-token")
        with mock.patch.object(client, "send", return_value={}) as send:
            client.run_transform("node-id", "Fake Lookup")
        self.assertEqual(send.call_args.kwargs["timeout"], TRANSFORM_TIMEOUT)

    def test_run_transform_rejects_unknown_transform(self):
        node_id = self._add_domain()
        with mock.patch.object(
            self.server,
            "_invoke_on_main",
            side_effect=lambda func, *args: func(*args),
        ):
            result = self.server._run_transform(
                {"node_id": node_id, "transform": "Missing"}
            )
        self.assertIn("error", result)
        self.assertIn("Missing", result["error"])


if __name__ == "__main__":
    unittest.main()
