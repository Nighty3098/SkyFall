import asyncio
import inspect
import json
import socket
import struct
import threading
import time

from loguru import logger

from src.security import read_token, tokens_equal

GRAPH_BRIDGE_HOST = "127.0.0.1"
GRAPH_BRIDGE_PORT = 9878
MAX_FRAME_SIZE = 1024 * 1024
MAX_CLIENTS = 16
CLIENT_READ_TIMEOUT = 10.0
FRAME_READ_TIMEOUT = 10.0
MAIN_THREAD_INVOKE_TIMEOUT = 15.0
TRANSFORM_TIMEOUT = 300.0


def _recv_exact(
    sock: socket.socket, size: int, deadline: float | None = None
) -> bytes | None:
    chunks = []
    remaining = size
    original_timeout = sock.gettimeout()
    try:
        while remaining:
            if deadline is not None:
                time_left = deadline - time.monotonic()
                if time_left <= 0:
                    raise TimeoutError("graph bridge frame read timed out")
                if original_timeout is None or original_timeout <= 0:
                    sock.settimeout(time_left)
                else:
                    sock.settimeout(min(original_timeout, time_left))
            chunk = sock.recv(remaining)
            if not chunk:
                return None
            chunks.append(chunk)
            remaining -= len(chunk)
        return b"".join(chunks)
    finally:
        if deadline is not None:
            sock.settimeout(original_timeout)


def _send_msg(sock: socket.socket, data: dict):
    raw = json.dumps(data, ensure_ascii=False, default=str).encode()
    sock.sendall(struct.pack("!I", len(raw)) + raw)


def _recv_msg(sock: socket.socket, timeout: float | None = None) -> dict | None:
    deadline = time.monotonic() + (FRAME_READ_TIMEOUT if timeout is None else timeout)
    header = _recv_exact(sock, 4, deadline)
    if header is None:
        return None
    length = struct.unpack("!I", header)[0]
    if length > MAX_FRAME_SIZE:
        raise ValueError(f"Graph bridge frame exceeds {MAX_FRAME_SIZE} bytes")
    raw = _recv_exact(sock, length, deadline)
    if raw is None:
        return None
    return json.loads(raw)


class _Invocation:
    def __init__(self, func, args):
        self.func = func
        self.args = args
        self.result = None
        self.error = None
        self.event = threading.Event()
        self._lock = threading.Lock()
        self._cancelled = False
        self._started = False

    def execute(self):
        with self._lock:
            if self._cancelled:
                self.event.set()
                return
            self._started = True
        try:
            self.result = self.func(*self.args)
        except Exception as e:
            self.error = str(e)
        finally:
            self.event.set()

    def cancel_if_queued(self):
        with self._lock:
            if not self._started:
                self._cancelled = True


class GraphBridgeServer:
    def __init__(self):
        self._graph_widget = None
        self._node_item_cls = None
        self._transform_controller = None
        self._case_manager = None
        self._loop = None
        self._server_sock: socket.socket | None = None
        self._thread: threading.Thread | None = None
        self._running = False
        self._worker = None
        self._token = ""
        self._stop_event = threading.Event()
        self._client_lock = threading.Lock()
        self._clients: dict[socket.socket, threading.Thread] = {}

    def start(
        self,
        graph_widget,
        node_item_cls,
        token: str = "",
        transform_controller=None,
        case_manager=None,
    ):
        from PySide6.QtCore import QObject, Signal, Slot

        self._graph_widget = graph_widget
        self._node_item_cls = node_item_cls
        self._transform_controller = transform_controller
        self._case_manager = case_manager
        try:
            self._loop = asyncio.get_running_loop()
        except RuntimeError:
            self._loop = None
        self._token = token or read_token()

        class Worker(QObject):
            execute = Signal(object)

            @Slot(object)
            def on_execute(self, invocation):
                invocation.execute()

        self._worker = Worker()
        from PySide6.QtCore import Qt

        self._worker.execute.connect(
            self._worker.on_execute, Qt.ConnectionType.QueuedConnection
        )

        self._server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            self._server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self._server_sock.bind((GRAPH_BRIDGE_HOST, GRAPH_BRIDGE_PORT))
            self._server_sock.listen(MAX_CLIENTS)
            self._server_sock.settimeout(1.0)
            self._stop_event.clear()
            self._running = True

            self._thread = threading.Thread(target=self._run, daemon=True)
            self._thread.start()
        except Exception:
            self._server_sock.close()
            self._server_sock = None
            raise
        logger.info(
            f"Graph bridge listening on {GRAPH_BRIDGE_HOST}:{GRAPH_BRIDGE_PORT}"
        )

    def stop(self):
        self._running = False
        self._stop_event.set()
        server_sock, self._server_sock = self._server_sock, None
        if server_sock:
            try:
                server_sock.close()
            except Exception:
                pass
        with self._client_lock:
            clients = list(self._clients.items())
        for sock, _ in clients:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                sock.close()
            except OSError:
                pass
        thread = self._thread
        if thread and thread is not threading.current_thread():
            thread.join(timeout=3)
        deadline = time.monotonic() + 3
        for _, client_thread in clients:
            if client_thread is not threading.current_thread():
                client_thread.join(timeout=max(0, deadline - time.monotonic()))
        self._thread = None

    def _invoke_on_main(self, func, *args) -> dict:
        invocation = _Invocation(func, args)
        self._worker.execute.emit(invocation)
        deadline = time.monotonic() + MAIN_THREAD_INVOKE_TIMEOUT
        while not invocation.event.is_set():
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                invocation.cancel_if_queued()
                return {"error": "Graph bridge main-thread invocation timed out"}
            if self._stop_event.wait(min(remaining, 0.1)):
                invocation.cancel_if_queued()
                return {"error": "Graph bridge stopped during main-thread invocation"}
        if invocation.error:
            return {"error": invocation.error}
        return invocation.result

    def _run(self):
        server_sock = self._server_sock
        if server_sock is None:
            return
        while self._running:
            try:
                client, _ = server_sock.accept()
            except TimeoutError:
                continue
            except OSError:
                break
            with self._client_lock:
                if not self._running or len(self._clients) >= MAX_CLIENTS:
                    accepted = False
                else:
                    client.settimeout(CLIENT_READ_TIMEOUT)
                    thread = threading.Thread(
                        target=self._handle_client,
                        args=(client,),
                        daemon=True,
                    )
                    self._clients[client] = thread
                    accepted = True
                    thread.start()
            if not accepted:
                client.close()

    def _handle_client(self, sock: socket.socket):
        try:
            while self._running:
                msg = _recv_msg(sock)
                if msg is None:
                    break
                result = self._dispatch(msg)
                _send_msg(sock, result)
        except Exception as e:
            logger.debug(f"Graph bridge client error: {e}")
        finally:
            sock.close()
            with self._client_lock:
                self._clients.pop(sock, None)

    def _dispatch(self, msg: dict) -> dict:
        if not tokens_equal(self._token, msg.get("token")):
            logger.warning("Graph bridge rejected a request with an invalid token")
            return {"error": "unauthorized"}
        action = msg.get("action")
        try:
            if action == "add_node":
                return self._invoke_on_main(self._add_node, msg)
            if action == "add_edge":
                return self._invoke_on_main(self._add_edge, msg)
            if action == "get_graph":
                return self._invoke_on_main(self._get_graph)
            if action == "get_node":
                return self._invoke_on_main(self._get_node, msg)
            if action == "update_node":
                return self._invoke_on_main(self._update_node, msg)
            if action == "remove_node":
                return self._invoke_on_main(self._remove_node, msg)
            if action == "remove_edge":
                return self._invoke_on_main(self._remove_edge, msg)
            if action == "clear_graph":
                return self._invoke_on_main(self._clear_graph)
            if action == "move_node":
                return self._invoke_on_main(self._move_node, msg)
            if action == "apply_layout":
                return self._invoke_on_main(self._apply_layout, msg)
            if action == "build_graph":
                return self._invoke_on_main(self._build, msg)
            if action == "fit_view":
                return self._invoke_on_main(self._fit_view)
            if action == "graph_summary":
                return self._invoke_on_main(self._graph_summary)
            if action == "find_duplicates":
                return self._invoke_on_main(self._find_duplicates, msg)
            if action == "merge_duplicates":
                return self._invoke_on_main(self._merge_duplicates, msg)
            if action == "import_dict":
                return self._invoke_on_main(self._import_dict, msg)
            if action == "export_image":
                return self._invoke_on_main(self._export_image, msg)
            if action == "list_transforms":
                return self._invoke_on_main(self._list_transforms, msg)
            if action == "run_transform":
                return self._run_transform(msg)
            if action == "case_current":
                return self._invoke_on_main(self._case_current)
            if action == "case_open":
                return self._invoke_on_main(self._case_open, msg)
            return {"error": f"Unknown action: {action}"}
        except Exception as e:
            logger.error(f"Graph bridge dispatch error: {e}")
            return {"error": str(e)}

    def _occupied_rects(self, gw):
        return [
            (item.pos().x(), item.pos().y(), item._width, item._height)
            for item in gw._scene.items()
            if isinstance(item, self._node_item_cls)
        ]

    def _add_node(self, msg: dict, index: dict | None = None) -> dict:
        from PySide6.QtCore import QPointF

        from src.libs.graph_lib import ENTITY_NAMES, normalize_entity_type
        from src.modules.graph_layout import (
            CHILD_CLEARANCE,
            NODE_WIDTH,
            find_free_slot,
            graph_centroid,
        )

        finder = index["free_slots"] if index is not None else None

        gw = self._graph_widget
        if gw is None:
            return {"error": "Graph widget not available"}

        raw_type = msg.get("entity_type", "Custom") or "Custom"
        entity_type = normalize_entity_type(raw_type)
        if not entity_type:
            return {
                "error": f"Unknown entity_type {raw_type!r}",
                "valid_entity_types": ENTITY_NAMES,
            }

        title = str(msg.get("title", "") or "").strip()
        if not title:
            return {"error": "title is required"}
        content = str(msg.get("content", "") or "")

        # Upsert: reuse a node with the same type and (case-insensitive) title
        # so repeated agent calls enrich the graph instead of duplicating it.
        by_title = index["by_title"] if index is not None else None
        by_id = index["by_id"] if index is not None else None
        if not msg.get("allow_duplicate", False):
            existing_node = None
            if by_title is not None:
                existing_node = by_title.get((entity_type, title.lower()))
            else:
                for item in gw._scene.items():
                    if (
                        isinstance(item, self._node_item_cls)
                        and item.entity_type == entity_type
                        and (item.title or "").strip().lower() == title.lower()
                    ):
                        existing_node = item
                        break
            if existing_node is not None:
                item = existing_node
                if content and content not in (item.content or ""):
                    item.content = (
                        f"{item.content}\n{content}".strip()
                        if item.content
                        else content
                    )
                    item.update()
                    gw.viewport().update()
                return {
                    "node_id": item.id,
                    "title": item.title,
                    "entity_type": item.entity_type,
                    "created": False,
                    "deduplicated": True,
                    "position": [item.pos().x(), item.pos().y()],
                }

        if msg.get("x") is not None and msg.get("y") is not None:
            pos = (float(msg["x"]), float(msg["y"]))
        else:
            size = (
                NODE_WIDTH,
                self._node_item_cls._height_for_content(content, NODE_WIDTH),
            )
            anchor_id = msg.get("anchor_id", "")
            anchor_item = (
                by_id.get(anchor_id)
                if by_id is not None
                else self._find_node(anchor_id)
            )
            if finder is not None:
                anchor = (
                    (
                        anchor_item.pos().x() + anchor_item._width / 2.0,
                        anchor_item.pos().y() + anchor_item._height / 2.0,
                    )
                    if anchor_item is not None
                    else finder.centroid()
                )
                pos = finder.find(
                    anchor=anchor,
                    size=size,
                    radius=250.0 if anchor_item is not None else 260.0,
                    padding=CHILD_CLEARANCE,
                )
            else:
                rects = self._occupied_rects(gw)
                if anchor_item is not None:
                    anchor = (
                        anchor_item.pos().x() + anchor_item._width / 2.0,
                        anchor_item.pos().y() + anchor_item._height / 2.0,
                    )
                else:
                    anchor = graph_centroid(rects)
                pos = find_free_slot(
                    rects,
                    anchor=anchor,
                    size=size,
                    radius=250.0 if anchor_item is not None else 260.0,
                    padding=CHILD_CLEARANCE,
                )

        node = gw.add_node(QPointF(pos[0], pos[1]), entity_type=entity_type)
        node.title = title
        node.content = content
        node.update()
        gw.viewport().update()
        if by_title is not None:
            by_title[(entity_type, title.lower())] = node
        if by_id is not None:
            by_id[node.id] = node
        if finder is not None:
            finder.add((pos[0], pos[1], node._width, node._height))
        return {
            "node_id": node.id,
            "title": node.title,
            "entity_type": entity_type,
            "created": True,
            "deduplicated": False,
            "anchor_id": msg.get("anchor_id", ""),
            "position": [pos[0], pos[1]],
        }

    def _add_edge(self, msg: dict, index: dict | None = None) -> dict:
        from src.libs.graph_lib import (
            PORT_DIR,
            RELATIONSHIP_TYPES,
            EdgeItem,
            auto_ports,
            normalize_relationship,
        )

        gw = self._graph_widget
        if gw is None:
            return {"error": "Graph widget not available"}

        source_id = msg.get("source_id", "")
        target_id = msg.get("target_id", "")
        if not source_id or not target_id:
            return {"error": "source_id and target_id are required"}
        if source_id == target_id:
            return {"error": "self-loops are not allowed"}

        relationship = normalize_relationship(msg.get("relationship"))
        label = str(msg.get("label", "") or "")

        by_id = index["by_id"] if index is not None else None
        edge_pairs = index["edge_pairs"] if index is not None else None
        source = (
            by_id.get(source_id) if by_id is not None else self._find_node(source_id)
        )
        target = (
            by_id.get(target_id) if by_id is not None else self._find_node(target_id)
        )
        if source is None or target is None:
            return {"error": "Node(s) not found in graph"}

        # Deduplicate: refresh an existing edge instead of stacking a new one.
        pair = (
            (source_id, target_id) if source_id <= target_id else (target_id, source_id)
        )
        existing_edge = None
        if edge_pairs is not None:
            existing_edge = edge_pairs.get(pair)
        else:
            for item in gw._scene.items():
                if isinstance(item, EdgeItem) and {
                    item.source.id,
                    item.target.id,
                } == {source_id, target_id}:
                    existing_edge = item
                    break
        if existing_edge is not None:
            item = existing_edge
            item.relationship_type = relationship
            if label:
                item.label = label
            item.update()
            gw.viewport().update()
            return {
                "created": False,
                "duplicate": True,
                "source_id": source_id,
                "target_id": target_id,
                "relationship": relationship,
                "label": item.label,
            }

        source_port = msg.get("source_port") or ""
        target_port = msg.get("target_port") or ""
        if source_port not in PORT_DIR or target_port not in PORT_DIR:
            source_port, target_port = auto_ports(source, target)

        edge = gw.add_edge(source, target, source_port, target_port)
        edge.relationship_type = relationship
        edge.label = label
        edge.update()
        gw.viewport().update()
        if edge_pairs is not None:
            edge_pairs[pair] = edge
        return {
            "created": True,
            "duplicate": False,
            "source_id": source_id,
            "target_id": target_id,
            "relationship": relationship,
            "relationship_known": relationship in RELATIONSHIP_TYPES,
            "label": label,
            "source_port": source_port,
            "target_port": target_port,
        }

    def _apply_layout(self, msg: dict) -> dict:
        from src.libs.graph_lib import EdgeItem
        from src.modules.graph_layout import compute_layout

        gw = self._graph_widget
        if gw is None:
            return {"error": "Graph widget not available"}

        algorithm = msg.get("algorithm") or "spring"
        nodes = []
        edges = []
        node_map = {}
        for item in gw._scene.items():
            if isinstance(item, self._node_item_cls):
                nodes.append(
                    {
                        "id": item.id,
                        "title": item.title,
                        "width": item._width,
                        "height": item._height,
                        "x": item.pos().x(),
                        "y": item.pos().y(),
                    }
                )
                node_map[item.id] = item
            elif isinstance(item, EdgeItem):
                edges.append({"source": item.source.id, "target": item.target.id})

        if not nodes:
            return {"error": "Graph is empty"}

        result = compute_layout(nodes, edges, algorithm=algorithm)

        gw.push_undo_state()
        positions = {}
        for node_id, (x, y) in result.positions.items():
            node = node_map.get(node_id)
            if node is None:
                continue
            node.setPos(x - node._width / 2.0, y - node._height / 2.0)
            positions[node_id] = [node.pos().x(), node.pos().y()]

        fitted = False
        if msg.get("fit_view", True):
            fitted = gw.fit_to_view()
        gw.viewport().update()
        return {
            "algorithm": algorithm,
            "laid_out": len(positions),
            "fitted": fitted,
            "positions": positions,
        }

    def _build(self, msg: dict) -> dict:
        """Create a batch of nodes and edges as a single undo step."""
        gw = self._graph_widget
        if gw is None:
            return {"error": "Graph widget not available"}
        gw.begin_bulk_edit()
        try:
            return self._build_impl(msg)
        finally:
            gw.end_bulk_edit()

    def _build_impl(self, msg: dict) -> dict:
        """Create a batch of nodes and edges in one call.

        Each node spec may carry a ``ref`` (temporary id) and an ``anchor``
        pointing at an existing node id or an earlier ``ref``; edges reference
        refs or node ids.  Returns the mapping of refs to real node ids.
        """
        gw = self._graph_widget
        if gw is None:
            return {"error": "Graph widget not available"}

        nodes = msg.get("nodes") or []
        edges = msg.get("edges") or []
        if not isinstance(nodes, list):
            return {"error": "nodes must be a list"}

        from src.libs.graph_lib import EdgeItem
        from src.modules.graph_layout import CHILD_CLEARANCE, FreeSlotFinder

        index = {
            "by_id": {},
            "by_title": {},
            "edge_pairs": {},
        }
        occupied = []
        for item in gw._scene.items():
            if isinstance(item, self._node_item_cls):
                index["by_id"][item.id] = item
                index["by_title"][
                    (item.entity_type, (item.title or "").strip().lower())
                ] = item
                occupied.append(
                    (item.pos().x(), item.pos().y(), item._width, item._height)
                )
            elif isinstance(item, EdgeItem):
                a, b = item.source.id, item.target.id
                index["edge_pairs"][(a, b) if a <= b else (b, a)] = item
        index["free_slots"] = FreeSlotFinder(occupied, padding=CHILD_CLEARANCE)

        ref_map: dict[str, str] = {}
        created_nodes = []
        for spec in nodes:
            if not isinstance(spec, dict):
                return {"error": "each node must be an object"}
            ref = str(spec.get("ref") or spec.get("id") or "").strip()
            anchor = str(spec.get("anchor") or spec.get("anchor_ref") or "").strip()
            anchor = ref_map.get(anchor, anchor)
            sub = {
                "title": spec.get("title", ""),
                "content": spec.get("content", ""),
                "entity_type": spec.get("entity_type", "Custom"),
                "anchor_id": anchor,
                "allow_duplicate": spec.get("allow_duplicate", False),
            }
            if spec.get("x") is not None and spec.get("y") is not None:
                sub["x"] = spec["x"]
                sub["y"] = spec["y"]
            res = self._add_node(sub, index=index)
            if res.get("error"):
                return {"error": res["error"], "failed_node": spec}
            if ref:
                ref_map[ref] = res["node_id"]
            created_nodes.append(
                {
                    "ref": ref,
                    "node_id": res["node_id"],
                    "title": res.get("title", ""),
                    "entity_type": res.get("entity_type", ""),
                    "created": res.get("created", True),
                }
            )

        created_edges = []
        for spec in edges:
            if not isinstance(spec, dict):
                return {"error": "each edge must be an object"}
            src = str(spec.get("source") or spec.get("from") or "").strip()
            tgt = str(spec.get("target") or spec.get("to") or "").strip()
            src = ref_map.get(src, src)
            tgt = ref_map.get(tgt, tgt)
            res = self._add_edge(
                {
                    "source_id": src,
                    "target_id": tgt,
                    "relationship": spec.get("relationship", "associated_with"),
                    "label": spec.get("label", ""),
                    "source_port": spec.get("source_port") or "",
                    "target_port": spec.get("target_port") or "",
                },
                index=index,
            )
            entry = {"source": src, "target": tgt}
            if res.get("error"):
                entry["error"] = res["error"]
            else:
                entry["created"] = res.get("created", False)
                entry["relationship"] = res.get("relationship", "")
            created_edges.append(entry)

        gw.viewport().update()
        return {
            "nodes": created_nodes,
            "edges": created_edges,
            "node_ids": ref_map,
            "total_nodes": len(created_nodes),
            "total_edges": len(created_edges),
        }

    def _fit_view(self) -> dict:
        gw = self._graph_widget
        if gw is None:
            return {"error": "Graph widget not available"}
        return {"fitted": gw.fit_to_view()}

    def _get_graph(self) -> dict:
        gw = self._graph_widget
        if gw is None:
            return {"error": "Graph widget not available"}
        return gw.to_dict()

    def _find_node(self, node_id: str):
        from src.libs.graph_lib import NodeItem

        gw = self._graph_widget
        if gw is None:
            return None
        for item in gw._scene.items():
            if isinstance(item, NodeItem) and item.id == node_id:
                return item
        return None

    def _get_node(self, msg: dict) -> dict:
        node = self._find_node(msg.get("node_id", ""))
        if node is None:
            return {"error": "Node not found"}
        return {
            "id": node.id,
            "title": node.title,
            "content": node.content,
            "entity_type": node.entity_type,
            "evidence": node.evidence,
            "x": node.pos().x(),
            "y": node.pos().y(),
            "edges": [
                {
                    "source": e.source.id,
                    "target": e.target.id,
                    "relationship": e.relationship_type,
                    "label": e.label,
                }
                for e in node._connected_edges()
            ],
        }

    def _update_node(self, msg: dict) -> dict:
        node = self._find_node(msg.get("node_id", ""))
        if node is None:
            return {"error": "Node not found"}

        if "title" in msg:
            node.title = msg["title"]
        if "content" in msg:
            node.content = msg["content"]
        if "entity_type" in msg:
            node.entity_type = msg["entity_type"]
        node.update()
        self._graph_widget.viewport().update()
        return {"id": node.id, "title": node.title, "entity_type": node.entity_type}

    def _move_node(self, msg: dict) -> dict:
        node = self._find_node(msg.get("node_id", ""))
        if node is None:
            return {"error": "Node not found"}

        x = msg.get("x")
        y = msg.get("y")
        if x is None or y is None:
            return {"error": "x and y coordinates are required"}

        from PySide6.QtCore import QPointF

        node.setPos(QPointF(float(x), float(y)))
        node.update()
        for edge in node._connected_edges():
            edge.adjust()
        self._graph_widget.viewport().update()
        return {
            "node_id": node.id,
            "title": node.title,
            "x": node.pos().x(),
            "y": node.pos().y(),
        }

    def _remove_node(self, msg: dict) -> dict:
        from src.libs.graph_lib import EdgeItem

        gw = self._graph_widget
        node = self._find_node(msg.get("node_id", ""))
        if node is None:
            return {"error": "Node not found"}

        edges_to_remove = [
            e
            for e in gw._scene.items()
            if isinstance(e, EdgeItem) and (e.source is node or e.target is node)
        ]
        gw.push_undo_state()
        gw._remove_node_now(node)
        gw.viewport().update()
        return {"removed": node.id, "edges_removed": len(edges_to_remove)}

    def _remove_edge(self, msg: dict) -> dict:
        from src.libs.graph_lib import EdgeItem

        gw = self._graph_widget
        source_id = msg.get("source_id", "")
        target_id = msg.get("target_id", "")

        for item in gw._scene.items():
            if isinstance(item, EdgeItem):
                if item.source.id == source_id and item.target.id == target_id:
                    gw.remove_edge(item)
                    gw.viewport().update()
                    return {
                        "removed": True,
                        "source_id": source_id,
                        "target_id": target_id,
                    }
        return {"error": "Edge not found"}

    def _clear_graph(self) -> dict:
        gw = self._graph_widget
        if gw is None:
            return {"error": "Graph widget not available"}
        count = len(
            [1 for item in gw._scene.items() if isinstance(item, self._node_item_cls)]
        )
        gw.clear_graph()
        gw.viewport().update()
        return {"cleared": count}

    def _import_dict(self, msg: dict) -> dict:
        gw = self._graph_widget
        if gw is None:
            return {"error": "Graph widget not available"}
        data = msg.get("data", {})
        gw.push_undo_state()
        gw.from_dict(data)
        gw.viewport().update()
        return {
            "imported_nodes": len(data.get("nodes", [])),
            "imported_edges": len(data.get("edges", [])),
        }

    def _export_image(self, msg: dict) -> dict:
        from src.modules.graph_io import export_scene_image

        gw = self._graph_widget
        if gw is None:
            return {"error": "Graph widget not available"}
        path = msg.get("path", "")
        if not path:
            return {"error": "path is required"}
        try:
            saved = export_scene_image(gw.scene(), path)
            return {"saved": saved}
        except Exception as e:
            return {"error": str(e)}

    @staticmethod
    def _transform_payload(transforms) -> list[dict]:
        return [
            {
                "name": transform.name,
                "description": transform.description,
                "input_types": list(transform.input_types),
                "output_type": transform.output_type,
                "relationship": transform.relationship,
                "use_content": bool(transform.use_content),
            }
            for transform in transforms
        ]

    def _list_transforms(self, msg: dict) -> dict:
        from types import SimpleNamespace

        controller = self._transform_controller
        if controller is None:
            return {
                "error": "Graph transforms are not available. "
                "Start SkyFall from the GUI with MCP support enabled."
            }
        node_id = str(msg.get("node_id", "") or "")
        if node_id:
            node = self._find_node(node_id)
            if node is None:
                return {"error": "Node not found"}
            return {
                "node_id": node.id,
                "entity_type": node.entity_type,
                "transforms": self._transform_payload(controller.get_transforms(node)),
            }
        entity_type = str(msg.get("entity_type", "") or "")
        if entity_type:
            probe = SimpleNamespace(entity_type=entity_type)
            return {
                "entity_type": entity_type,
                "transforms": self._transform_payload(controller.get_transforms(probe)),
            }
        return {
            "entity_types": {
                etype: self._transform_payload(
                    controller.get_transforms(SimpleNamespace(entity_type=etype))
                )
                for etype in controller.get_all_types()
            }
        }

    def _prepare_transform(self, msg: dict) -> dict:
        from src.transforms.helpers import _transform_input

        controller = self._transform_controller
        if controller is None:
            return {"error": "Graph transforms are not available"}
        node = self._find_node(str(msg.get("node_id", "") or ""))
        if node is None:
            return {"error": "Node not found"}
        name = str(msg.get("transform", "") or "").strip()
        transform_def = next(
            (
                candidate
                for candidate in controller.get_transforms(node)
                if candidate.name == name
            ),
            None,
        )
        if transform_def is None:
            return {
                "error": f"Unknown transform {name!r} for {node.entity_type}",
                "available": [
                    candidate.name for candidate in controller.get_transforms(node)
                ],
            }
        if not callable(transform_def.handler):
            return {"error": f"Transform {name!r} has no handler"}

        title = (node.title or "").strip()
        content = (node.content or "").strip()
        input_value = _transform_input(
            node,
            node.entity_type,
            title,
            content,
            f"New {node.entity_type}",
        )
        if transform_def.use_content and content:
            input_value = content
        if not input_value:
            return {"error": f"Transform {name!r} has no usable input value"}
        return {
            "node_id": node.id,
            "transform": transform_def,
            "input": input_value,
        }

    def _run_transform(self, msg: dict) -> dict:
        from src.transforms.models import coerce_transform_result

        prepared = self._invoke_on_main(self._prepare_transform, msg)
        if prepared.get("error"):
            return prepared
        transform_def = prepared["transform"]
        try:
            raw_result = transform_def.handler(
                prepared["input"], self._transform_controller.modules
            )
            if inspect.isawaitable(raw_result):
                loop = self._loop
                if loop is not None and loop.is_running():
                    future = asyncio.run_coroutine_threadsafe(raw_result, loop)
                    raw_result = future.result(timeout=TRANSFORM_TIMEOUT)
                else:
                    raw_result = asyncio.run(raw_result)
            result = coerce_transform_result(raw_result)
        except Exception as exc:
            return {"error": f"{transform_def.name} failed: {exc}"}

        def _child_payload(child):
            return {
                "title": child.title,
                "entity_type": child.entity_type,
                "content": child.content,
                "evidence": list(child.evidence),
                "relationship": child.relationship,
                "children": [_child_payload(item) for item in child.children],
            }

        payload = {
            "content": result.content,
            "evidence": list(result.evidence),
            "children": [_child_payload(child) for child in result.children],
        }
        return self._invoke_on_main(
            self._materialize_transform,
            prepared["node_id"],
            transform_def.name,
            payload,
        )

    def _materialize_transform(
        self, node_id: str, transform_name: str, payload: dict
    ) -> dict:
        from src.transforms.models import TransformResult, _coerce_children

        controller = self._transform_controller
        if controller is None:
            return {"error": "Graph transforms are not available"}
        node = self._find_node(node_id)
        if node is None:
            return {"error": "Node not found"}
        transform_def = next(
            (
                candidate
                for candidate in controller.get_transforms(node)
                if candidate.name == transform_name
            ),
            None,
        )
        if transform_def is None:
            return {"error": f"Unknown transform {transform_name!r}"}
        try:
            children = _coerce_children(payload.get("children", []))
        except (TypeError, AttributeError) as exc:
            return {"error": f"Invalid transform result: {exc}"}
        result = TransformResult(
            children=children,
            content=str(payload.get("content", "") or ""),
            evidence=[str(item) for item in payload.get("evidence", [])],
        )
        created = controller.apply_result(node, transform_def, result)
        return {
            "transform": transform_name,
            "node_id": node_id,
            "created": created,
            "content": result.content,
            "children": payload.get("children", []),
        }

    def _find_duplicates(self, msg: dict) -> dict:
        from src.modules.entity_resolution import summarize_groups

        gw = self._graph_widget
        if gw is None:
            return {"error": "Graph widget not available"}
        groups = gw.find_entity_duplicates(
            include_review=bool(msg.get("include_review", True)),
            selected_only=bool(msg.get("selected_only", False)),
        )
        return summarize_groups(groups)

    def _merge_duplicates(self, msg: dict) -> dict:
        gw = self._graph_widget
        if gw is None:
            return {"error": "Graph widget not available"}

        raw_groups = msg.get("groups")
        if raw_groups:
            groups = []
            for raw in raw_groups:
                if isinstance(raw, dict):
                    ids = raw.get("node_ids") or raw.get("ids") or []
                else:
                    ids = raw
                if len(ids) >= 2:
                    groups.append(tuple(str(node_id) for node_id in ids))
        else:
            groups = [
                group
                for group in gw.find_entity_duplicates(
                    include_review=bool(msg.get("include_review", False))
                )
                if not msg.get("auto_only", True) or group.auto
            ]

        reports = gw.merge_entity_groups(groups, notify=False)
        summary = self._graph_summary()
        return {
            "merged": sum(len(report.get("removed_ids", [])) for report in reports),
            "groups": len(reports),
            "reports": reports,
            "total_nodes": summary.get("total_nodes", 0),
            "total_edges": summary.get("total_edges", 0),
        }

    def _case_current(self) -> dict:
        manager = self._case_manager
        if manager is None:
            return {"error": "Case manager not available"}
        if manager.current_case_path is None:
            return {"case": None}
        return {"case": manager.case_summary()}

    def _case_open(self, msg: dict) -> dict:
        from src import case_registry

        manager = self._case_manager
        if manager is None:
            return {"error": "Case manager not available"}
        target = str(msg.get("path") or msg.get("name") or "").strip()
        if not target:
            return {"error": "path or name is required"}
        try:
            path = case_registry.resolve_case(target)
        except (OSError, ValueError) as exc:
            return {"error": str(exc)}
        if not manager.open_case_at(
            path,
            initialize=bool(msg.get("initialize", False)),
        ):
            return {"error": "Case opening was cancelled"}
        return {"case": manager.case_summary()}

    def _graph_summary(self) -> dict:
        from src.libs.graph_lib import EdgeItem, NodeItem

        gw = self._graph_widget
        if gw is None:
            return {"error": "Graph widget not available"}

        nodes = []
        edges = []
        for item in gw._scene.items():
            if isinstance(item, NodeItem):
                nodes.append(
                    {
                        "id": item.id,
                        "title": item.title,
                        "entity_type": item.entity_type,
                        "evidence": len(item.evidence or []),
                        "visible": item.isVisible(),
                        "selected": item.isSelected(),
                        "isolated": not item._connected_edges(),
                    }
                )
            elif isinstance(item, EdgeItem):
                edges.append(
                    {
                        "source": item.source.title,
                        "target": item.target.title,
                        "relationship": item.relationship_type,
                    }
                )

        type_counts = {}
        for n in nodes:
            t = n["entity_type"]
            type_counts[t] = type_counts.get(t, 0) + 1

        relationship_counts = {}
        for e in edges:
            relationship = e["relationship"] or "associated_with"
            relationship_counts[relationship] = (
                relationship_counts.get(relationship, 0) + 1
            )

        return {
            "total_nodes": len(nodes),
            "total_edges": len(edges),
            "entity_types": type_counts,
            "relationship_types": relationship_counts,
            "total_evidence": sum(n["evidence"] for n in nodes),
            "visible_nodes": sum(1 for n in nodes if n["visible"]),
            "selected_nodes": sum(1 for n in nodes if n["selected"]),
            "isolated_nodes": sum(1 for n in nodes if n["isolated"]),
            "nodes": nodes,
            "edges": edges,
        }


class GraphBridgeClient:
    def __init__(self, token: str = ""):
        self._sock: socket.socket | None = None
        self._token = token or read_token()

    def _connect(self, timeout: float = 10.0) -> socket.socket:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(timeout)
        sock.connect((GRAPH_BRIDGE_HOST, GRAPH_BRIDGE_PORT))
        return sock

    def send(self, msg: dict, timeout: float = FRAME_READ_TIMEOUT) -> dict:
        msg = {**msg, "token": self._token}
        sock = self._connect(timeout)
        try:
            _send_msg(sock, msg)
            return _recv_msg(sock, timeout) or {
                "error": "No response from graph bridge"
            }
        finally:
            sock.close()

    def add_node(
        self,
        title: str,
        content: str = "",
        entity_type: str = "Custom",
        anchor_id: str = "",
        allow_duplicate: bool = False,
        x: float | None = None,
        y: float | None = None,
    ) -> dict:
        msg = {
            "action": "add_node",
            "title": title,
            "content": content,
            "entity_type": entity_type,
            "anchor_id": anchor_id,
            "allow_duplicate": allow_duplicate,
        }
        if x is not None and y is not None:
            msg["x"] = x
            msg["y"] = y
        return self.send(msg)

    def add_edge(
        self,
        source_id: str,
        target_id: str,
        relationship: str = "associated_with",
        label: str = "",
        source_port: str | None = None,
        target_port: str | None = None,
    ) -> dict:
        return self.send(
            {
                "action": "add_edge",
                "source_id": source_id,
                "target_id": target_id,
                "relationship": relationship,
                "label": label,
                "source_port": source_port or "",
                "target_port": target_port or "",
            }
        )

    def apply_layout(self, algorithm: str = "spring", fit_view: bool = True) -> dict:
        return self.send(
            {
                "action": "apply_layout",
                "algorithm": algorithm,
                "fit_view": fit_view,
            }
        )

    def fit_view(self) -> dict:
        return self.send({"action": "fit_view"})

    def build_graph(self, nodes: list[dict], edges: list[dict]) -> dict:
        return self.send({"action": "build_graph", "nodes": nodes, "edges": edges})

    def get_graph(self) -> dict:
        return self.send({"action": "get_graph"})

    def get_node(self, node_id: str) -> dict:
        return self.send({"action": "get_node", "node_id": node_id})

    def update_node(
        self,
        node_id: str,
        title: str | None = None,
        content: str | None = None,
        entity_type: str | None = None,
    ) -> dict:
        msg: dict = {"action": "update_node", "node_id": node_id}
        if title is not None:
            msg["title"] = title
        if content is not None:
            msg["content"] = content
        if entity_type is not None:
            msg["entity_type"] = entity_type
        return self.send(msg)

    def move_node(self, node_id: str, x: float, y: float) -> dict:
        return self.send({"action": "move_node", "node_id": node_id, "x": x, "y": y})

    def remove_node(self, node_id: str) -> dict:
        return self.send({"action": "remove_node", "node_id": node_id})

    def remove_edge(self, source_id: str, target_id: str) -> dict:
        return self.send(
            {"action": "remove_edge", "source_id": source_id, "target_id": target_id}
        )

    def clear_graph(self) -> dict:
        return self.send({"action": "clear_graph"})

    def graph_summary(self) -> dict:
        return self.send({"action": "graph_summary"})

    def find_duplicates(
        self, include_review: bool = True, selected_only: bool = False
    ) -> dict:
        return self.send(
            {
                "action": "find_duplicates",
                "include_review": include_review,
                "selected_only": selected_only,
            }
        )

    def merge_duplicates(
        self,
        groups: list | None = None,
        include_review: bool = False,
        auto_only: bool = True,
    ) -> dict:
        msg: dict = {
            "action": "merge_duplicates",
            "include_review": include_review,
            "auto_only": auto_only,
        }
        if groups:
            msg["groups"] = groups
        return self.send(msg)

    def import_dict(self, data: dict) -> dict:
        return self.send({"action": "import_dict", "data": data})

    def export_image(self, path: str) -> dict:
        return self.send({"action": "export_image", "path": path})

    def list_transforms(self, node_id: str = "", entity_type: str = "") -> dict:
        return self.send(
            {
                "action": "list_transforms",
                "node_id": node_id,
                "entity_type": entity_type,
            }
        )

    def run_transform(self, node_id: str, transform: str) -> dict:
        return self.send(
            {
                "action": "run_transform",
                "node_id": node_id,
                "transform": transform,
            },
            timeout=TRANSFORM_TIMEOUT,
        )

    def case_current(self) -> dict:
        return self.send({"action": "case_current"})

    def case_open(self, path: str, initialize: bool = False) -> dict:
        return self.send(
            {
                "action": "case_open",
                "path": path,
                "initialize": bool(initialize),
            }
        )
