import math
import re
from dataclasses import dataclass
from functools import lru_cache

import networkx as nx

LAYOUT_ALGORITHMS = {
    "spring": "Force-directed (Spring)",
    "kamada_kawai": "Kamada-Kawai",
    "shell": "Shell (Circular)",
    "spectral": "Spectral",
    "circular": "Circular",
    "hierarchical": "Hierarchical (Top-Down)",
    "telegram": "Telegram Hub-and-Cluster",
}

# Default node footprint used when placing nodes automatically.
NODE_WIDTH = 160.0
NODE_HEIGHT = 120.0

# Gap kept between two node footprints so neighbours never touch.
NODE_GAP = 48.0

# Maltego-style downward expansion for transform results: sibling cards keep a
# 70 px horizontal gap, consecutive levels keep a 90 px vertical gap, and any
# card keeps at least 50 px clearance from unrelated nodes already on the graph.
CHILD_H_GAP = 70.0
CHILD_V_GAP = 90.0
CHILD_CLEARANCE = 50.0

# The tidy tree layout; see ``compute_hierarchical_layout``.
TREE_ALGORITHM = "hierarchical"

# Above this node count the cubic Kamada-Kawai solver is swapped for a
# force-directed pass so large graphs stay responsive.
KAMADA_KAWAI_LIMIT = 400
_TG_EDGE_TYPES = {
    "member",
    "posted",
    "replier",
    "forwarded",
    "discussion_reply",
    "mentions",
    "shared_members",
    "linked_chat",
}


@dataclass
class LayoutResult:
    positions: dict[str, tuple[float, float]]


def _target_span(count: int) -> float:
    """Bounding-box side that fits ``count`` nodes without overlap."""
    cell = max(NODE_WIDTH, NODE_HEIGHT) + NODE_GAP
    cols = max(1, math.ceil(math.sqrt(max(count, 1))))
    return cols * cell


def _fit_positions(
    pos: dict[str, tuple[float, float]],
    span: float,
) -> dict[str, tuple[float, float]]:
    """Centre raw layout coordinates and stretch them to fill a ``span`` box.

    Each axis is scaled independently so that elongated layouts (a path, for
    example) open up into two dimensions instead of being squeezed into a thin
    strip where the nodes would overlap.
    """
    if not pos:
        return {}
    if len(pos) == 1:
        return {next(iter(pos)): (0.0, 0.0)}
    xs = [p[0] for p in pos.values()]
    ys = [p[1] for p in pos.values()]
    cx = (min(xs) + max(xs)) / 2.0
    cy = (min(ys) + max(ys)) / 2.0
    span = max(span, 1e-9)
    width = max(max(xs) - min(xs), 1e-9)
    height = max(max(ys) - min(ys), 1e-9)
    sx = span / width
    sy = span / height
    return {nid: ((x - cx) * sx, (y - cy) * sy) for nid, (x, y) in pos.items()}


def _resolve_overlaps(
    pos: dict[str, tuple[float, float]],
    node_w: float = NODE_WIDTH,
    node_h: float = NODE_HEIGHT,
    padding: float = NODE_GAP * 0.5,
    iterations: int = 160,
) -> dict[str, tuple[float, float]]:
    """Push overlapping node footprints apart until they are disjoint.

    Keeps the arrangement produced by the layout algorithm but guarantees that
    no two node rectangles intersect, which bounding-box-only scaling missed.
    A uniform grid limits each pass to nearby neighbours, so the cost stays
    close to linear in the number of nodes.
    """
    ids = list(pos)
    if len(ids) < 2:
        return dict(pos)

    rank = {nid: index for index, nid in enumerate(ids)}
    work = {nid: [float(pos[nid][0]), float(pos[nid][1])] for nid in ids}
    required_x = node_w + padding
    required_y = node_h + padding
    cell = max(required_x, required_y)

    for _ in range(iterations):
        buckets: dict[tuple[int, int], list[str]] = {}
        for nid in ids:
            x, y = work[nid]
            key = (math.floor(x / cell), math.floor(y / cell))
            buckets.setdefault(key, []).append(nid)

        moved = False
        for nid in ids:
            x, y = work[nid]
            gx = math.floor(x / cell)
            gy = math.floor(y / cell)
            for offset_x in (-1, 0, 1):
                for offset_y in (-1, 0, 1):
                    for other in buckets.get((gx + offset_x, gy + offset_y), ()):
                        if rank[other] <= rank[nid]:
                            continue
                        ax, ay = work[nid]
                        bx, by = work[other]
                        dx = bx - ax
                        dy = by - ay
                        overlap_x = required_x - abs(dx)
                        overlap_y = required_y - abs(dy)
                        if overlap_x <= 0.0 or overlap_y <= 0.0:
                            continue
                        moved = True
                        if overlap_x <= overlap_y:
                            sign = 1.0 if dx > 0.0 else -1.0
                            if dx == 0.0:
                                sign = 1.0 if rank[nid] % 2 else -1.0
                            shift = overlap_x / 2.0 + 0.5
                            work[nid][0] = ax - sign * shift
                            work[other][0] = bx + sign * shift
                        else:
                            sign = 1.0 if dy > 0.0 else -1.0
                            if dy == 0.0:
                                sign = 1.0 if rank[nid] % 2 else -1.0
                            shift = overlap_y / 2.0 + 0.5
                            work[nid][1] = ay - sign * shift
                            work[other][1] = by + sign * shift
        if not moved:
            break

    return {nid: (work[nid][0], work[nid][1]) for nid in ids}


def _spring_layout(g: nx.Graph) -> dict[str, tuple[float, float]]:
    """Force-directed layout tuned to the node footprint and seeded for stability."""
    count = max(len(g.nodes), 1)
    return nx.spring_layout(g, k=1.2 / math.sqrt(count), iterations=200, seed=42)


def _shell_layout(g: nx.Graph) -> dict[str, tuple[float, float]]:
    """Concentric shells around the most connected node.

    Unlike the plain ``shell_layout`` default (a single ring for every node)
    this groups nodes by BFS distance and orders each ring so children stay
    near their parent.
    """
    root = max(g.nodes, key=lambda node: (g.degree(node), str(node)))
    depth = nx.single_source_shortest_path_length(g, root)
    tree = nx.bfs_tree(g, root)
    parent = {child: par for par, child in tree.edges}
    order: dict[str, int] = {}
    shells: list[list[str]] = []
    levels = max(depth.values()) + 1 if depth else 1
    for level in range(levels):
        shell = sorted(
            (nid for nid in g.nodes if depth.get(nid) == level),
            key=lambda nid: (order.get(parent.get(nid, ""), -1), str(nid)),
        )
        if not shell:
            continue
        for index, nid in enumerate(shell):
            order[nid] = index
        shells.append(shell)
    return nx.shell_layout(g, nlist=shells)


def _circular_layout(g: nx.Graph) -> dict[str, tuple[float, float]]:
    """Single ring ordered by a depth-first walk.

    Visiting the graph depth-first keeps connected nodes beside each other on
    the ring, removing most of the edge crossings a naive node-order placement
    produces.
    """
    root = max(g.nodes, key=lambda node: (g.degree(node), str(node)))
    order = list(nx.dfs_preorder_nodes(g, root))
    seen = set(order)
    for nid in sorted(g.nodes, key=str):
        if nid in seen:
            continue
        for extra in nx.dfs_preorder_nodes(g, nid):
            if extra not in seen:
                order.append(extra)
                seen.add(extra)
    count = max(len(order), 1)
    return {
        nid: (
            math.cos(2.0 * math.pi * index / count - math.pi / 2.0),
            math.sin(2.0 * math.pi * index / count - math.pi / 2.0),
        )
        for index, nid in enumerate(order)
    }


def _spectral_layout(g: nx.Graph) -> dict[str, tuple[float, float]]:
    """Spectral layout with a force-directed fallback for degenerate spectra."""
    try:
        pos = nx.spectral_layout(g)
        distinct = {(round(float(x), 6), round(float(y), 6)) for x, y in pos.values()}
        if len(distinct) < max(2, len(g.nodes) // 2):
            raise ValueError("degenerate spectral layout")
        return pos
    except Exception:
        return _spring_layout(g)


def telegram_layout(g: nx.Graph) -> dict[str, tuple[float, float]]:
    """Place channels as hubs with users clustered around their strongest hub."""
    channels = sorted(
        (
            node
            for node, data in g.nodes(data=True)
            if data.get("tg_kind", data.get("node_type")) == "channel"
        ),
        key=str,
    )
    users = sorted(
        (
            node
            for node, data in g.nodes(data=True)
            if data.get("tg_kind", data.get("node_type")) == "user"
        ),
        key=str,
    )
    domains = sorted(
        (
            node
            for node, data in g.nodes(data=True)
            if data.get("tg_kind", data.get("node_type")) == "domain"
        ),
        key=str,
    )

    channel_set = set(channels)
    user_set = set(users)
    clusters = {channel: [] for channel in channels}
    assigned = {}
    for user in users:
        weights = {}
        for channel in g.neighbors(user):
            if channel not in channel_set:
                continue
            edge = g.get_edge_data(user, channel) or {}
            edge_types = _telegram_edge_types(edge)
            weight = sum(
                edge.get(field, 0)
                for field in (
                    "member_count",
                    "post_count",
                    "reply_weight",
                    "forward_weight",
                )
            )
            if "posted" in edge_types:
                weight += _telegram_label_weight(edge.get("label", ""), "posted")
            weights[channel] = max(weight, 1)
        if weights:
            assigned[user] = min(
                weights, key=lambda channel: (-weights[channel], str(channel))
            )

    # Expand only from newly assigned users; each user adjacency list is visited
    # once, rather than rescanning every unassigned user for every graph layer.
    frontier = sorted(assigned, key=str)
    while frontier:
        votes = {}
        for source in frontier:
            channel = assigned[source]
            for user in g.neighbors(source):
                if user not in user_set or user in assigned:
                    continue
                edge = g.get_edge_data(source, user) or {}
                weight = sum(
                    edge.get(field, 0)
                    for field in (
                        "reply_weight",
                        "forward_weight",
                        "discussion_reply_weight",
                    )
                )
                votes.setdefault(user, {}).setdefault(channel, 0)
                votes[user][channel] += max(weight, 1)

        frontier = sorted(votes, key=str)
        for user in frontier:
            assigned[user] = min(
                votes[user], key=lambda channel: (-votes[user][channel], str(channel))
            )

    for user, channel in assigned.items():
        clusters[channel].append(user)

    cluster_radii = {
        channel: 220.0 + 140.0 * math.sqrt(max(1, len(cluster)))
        for channel, cluster in clusters.items()
    }
    centers = {}
    if len(channels) == 1:
        centers[channels[0]] = (0.0, 0.0)
    elif channels:
        ring_radius = max(
            700.0,
            (2.0 * max(cluster_radii.values()) + 420.0)
            / (2.0 * math.sin(math.pi / len(channels))),
        )
        centers = {
            channel: (
                ring_radius
                * math.cos(2.0 * math.pi * index / len(channels) - math.pi / 2),
                ring_radius
                * math.sin(2.0 * math.pi * index / len(channels) - math.pi / 2),
            )
            for index, channel in enumerate(channels)
        }

    positions = dict(centers)
    golden_angle = math.pi * (3.0 - math.sqrt(5.0))
    for channel, members in clusters.items():
        center_x, center_y = centers[channel]
        members.sort(key=lambda user: (-g.degree(user), str(user)))
        for index, user in enumerate(members):
            radius = 140.0 * math.sqrt(index + 1)
            angle = index * golden_angle
            positions[user] = (
                center_x + radius * math.cos(angle),
                center_y + radius * math.sin(angle),
            )

    unassigned = [user for user in users if user not in positions]
    outer_radius = (
        max(
            (
                math.hypot(*centers[channel]) + cluster_radii[channel]
                for channel in channels
            ),
            default=0.0,
        )
        + 700.0
    )
    for index, user in enumerate(unassigned):
        angle = index * golden_angle
        radius = outer_radius + 140.0 * math.sqrt(index + 1)
        positions[user] = (radius * math.cos(angle), radius * math.sin(angle))

    for index, domain in enumerate(domains):
        neighbors = [node for node in g.neighbors(domain) if node in positions]
        if neighbors:
            x = sum(positions[node][0] for node in neighbors) / len(neighbors)
            y = sum(positions[node][1] for node in neighbors) / len(neighbors)
            angle = index * golden_angle
            positions[domain] = (
                x + 420.0 * math.cos(angle),
                y + 420.0 * math.sin(angle),
            )

    remaining = sorted((node for node in g if node not in positions), key=str)
    for index, node in enumerate(remaining):
        angle = index * golden_angle
        positions[node] = (420.0 * math.cos(angle), 420.0 * math.sin(angle))
    return positions


def _telegram_edge_types(attrs: dict) -> set[str]:
    edge_types = attrs.get("edge_types", attrs.get("edge_type"))
    if isinstance(edge_types, str):
        types = set(edge_types.split("|"))
    elif edge_types:
        types = set(edge_types)
    else:
        types = set()
    for label in str(attrs.get("label", "")).split("·"):
        candidate = label.strip().split(" x", 1)[0]
        if candidate in _TG_EDGE_TYPES:
            types.add(candidate)
    return types


def _telegram_label_weight(label: str, edge_type: str) -> int:
    for part in label.split("·"):
        match = re.fullmatch(rf"\s*{re.escape(edge_type)}\s+x(\d+)\s*", part)
        if match:
            return int(match.group(1))
    return 0


def _raw_layout(g: nx.Graph, algorithm: str) -> dict[str, tuple[float, float]]:
    """Compute an algorithm's native coordinates for a connected graph."""
    if len(g.nodes) <= 1:
        return {nid: (0.0, 0.0) for nid in g.nodes}
    if algorithm == "kamada_kawai" and len(g.nodes) <= KAMADA_KAWAI_LIMIT:
        try:
            return nx.kamada_kawai_layout(g)
        except Exception:
            return _spring_layout(g)
    if algorithm == "shell":
        return _shell_layout(g)
    if algorithm == "spectral":
        return _spectral_layout(g)
    if algorithm == "circular":
        return _circular_layout(g)
    return _spring_layout(g)


def _layout_connected(g: nx.Graph, algorithm: str, span: float) -> dict:
    """Layout one connected component and guarantee non-overlapping nodes."""
    raw = {
        nid: (float(x), float(y)) for nid, (x, y) in _raw_layout(g, algorithm).items()
    }
    return _resolve_overlaps(_fit_positions(raw, span))


def _pack_components(parts: list[dict]) -> dict[str, tuple[float, float]]:
    """Arrange disconnected components on a grid without overlapping them."""
    if not parts:
        return {}
    boxes = []
    for pos in parts:
        xs = [p[0] for p in pos.values()]
        ys = [p[1] for p in pos.values()]
        min_x = min(xs) - NODE_WIDTH / 2.0
        min_y = min(ys) - NODE_HEIGHT / 2.0
        max_x = max(xs) + NODE_WIDTH / 2.0
        max_y = max(ys) + NODE_HEIGHT / 2.0
        boxes.append((min_x, min_y, max_x - min_x, max_y - min_y))
    columns = max(1, math.ceil(math.sqrt(len(parts))))
    cell_w = max(box[2] for box in boxes) + NODE_GAP
    cell_h = max(box[3] for box in boxes) + NODE_GAP
    merged: dict[str, tuple[float, float]] = {}
    for index, (pos, box) in enumerate(zip(parts, boxes)):
        offset_x = (index % columns) * cell_w - box[0]
        offset_y = (index // columns) * cell_h - box[1]
        for nid, (x, y) in pos.items():
            merged[nid] = (x + offset_x, y + offset_y)
    return merged


def compute_layout(
    nodes: list[dict],
    edges: list[dict],
    algorithm: str = "spring",
    scale: float = 1.0,
) -> LayoutResult:
    """Place every node of the graph with the requested algorithm.

    Tree layouts are delegated to :func:`compute_hierarchical_layout`; the
    remaining algorithms produce node-sized, overlap-free coordinates, with
    disconnected components laid out separately and packed side by side.
    """
    g = nx.Graph()

    for node in nodes:
        content = str(node.get("content", ""))
        declared_type = next(
            (
                line.partition(":")[2].strip().lower()
                for line in content.splitlines()
                if line.lower().startswith("type:")
            ),
            "",
        )
        entity_type = node.get("entity_type", "")
        tg_kind = {
            "Organization": "channel",
            "Person": "user",
            "Domain": "domain",
        }.get(entity_type, declared_type)
        g.add_node(node["id"], tg_kind=tg_kind)

    for edge in edges:
        g.add_edge(edge["source"], edge["target"], label=edge.get("label", ""))

    if len(g.nodes) == 0:
        return LayoutResult(positions={})

    if algorithm == TREE_ALGORITHM:
        return compute_hierarchical_layout(nodes, edges, direction="down", scale=scale)
    if algorithm == "telegram":
        positions = telegram_layout(g)
        factor = max(scale, 0.01)
        return LayoutResult(
            positions={
                node: (x * factor, y * factor) for node, (x, y) in positions.items()
            }
        )

    factor = max(scale, 0.01)
    components = [
        sorted(component, key=str) for component in nx.connected_components(g)
    ]

    if len(components) == 1:
        span = _target_span(len(g.nodes)) * factor
        return LayoutResult(positions=_layout_connected(g, algorithm, span))

    parts = []
    for component in components:
        sub = g.subgraph(component)
        span = _target_span(len(component)) * factor
        parts.append(_layout_connected(sub, algorithm, span))
    return LayoutResult(positions=_pack_components(parts))


# ── Automatic placement ───────────────────────────────────────────────
#
# Nodes are stored by their top-left corner (``NodeItem.pos``), while layouts
# and arcs are easier to reason about from a node centre.  The helpers below
# therefore speak in top-left rectangles ``(x, y, w, h)`` and take anchor
# points as centres.


def node_rect(x, y, w=NODE_WIDTH, h=NODE_HEIGHT):
    """Return a ``(x, y, w, h)`` rectangle for a node top-left position."""
    return (float(x), float(y), float(w), float(h))


def rects_overlap(a, b, padding=0.0):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return not (
        ax + aw + padding <= bx
        or bx + bw + padding <= ax
        or ay + ah + padding <= by
        or by + bh + padding <= ay
    )


def rect_center(rect):
    x, y, w, h = rect
    return (x + w / 2.0, y + h / 2.0)


def graph_centroid(occupied):
    """Centre of mass of a list of ``(x, y, w, h)`` rectangles."""
    if not occupied:
        return (0.0, 0.0)
    cx = sum(x + w / 2.0 for x, _, w, _ in occupied) / len(occupied)
    cy = sum(y + h / 2.0 for _, y, _, h in occupied) / len(occupied)
    return (cx, cy)


@lru_cache(maxsize=8)
def _ring_angles(angle_start, angle_step):
    steps = max(1, int(round(360.0 / angle_step)))
    return tuple(math.radians(angle_start + i * angle_step) for i in range(steps))


class FreeSlotFinder:
    """Incrementally track occupied cards in a spatial hash for placement.

    On large graphs rebuilding an overlap list for every new node is quadratic;
    keeping the hash alive across a batch of adds keeps placement near linear.
    """

    def __init__(self, occupied=(), padding=36.0, cell=256.0):
        self._padding = float(padding)
        self._cell = max(float(cell), self._padding)
        self._rects: list[tuple[float, float, float, float]] = []
        self._grid: dict[tuple[int, int], list[int]] = {}
        self._center_sum = [0.0, 0.0]
        for rect in occupied:
            self.add(rect)

    def centroid(self):
        """Centre of mass in O(1) via the running sum of card centres."""
        count = len(self._rects)
        if not count:
            return (0.0, 0.0)
        return (self._center_sum[0] / count, self._center_sum[1] / count)

    def add(self, rect):
        idx = len(self._rects)
        self._rects.append(rect)
        ox, oy, ow, oh = rect
        self._center_sum[0] += ox + ow / 2.0
        self._center_sum[1] += oy + oh / 2.0
        pad, cell = self._padding, self._cell
        for gx in range(math.floor(ox / cell), math.floor((ox + ow + pad) / cell) + 1):
            for gy in range(
                math.floor(oy / cell), math.floor((oy + oh + pad) / cell) + 1
            ):
                self._grid.setdefault((gx, gy), []).append(idx)

    def is_free(self, x, y, w, h, padding=None):
        pad = self._padding if padding is None else float(padding)
        x_start, y_start = x, y
        x_end, y_end = x + w + pad, y + h + pad
        if not self._grid or pad > self._padding:
            for ox, oy, ow, oh in self._rects:
                if not (
                    x_end <= ox
                    or ox + ow + pad <= x_start
                    or y_end <= oy
                    or oy + oh + pad <= y_start
                ):
                    return False
            return True
        cell = self._cell
        seen = set()
        for gx in range(math.floor(x_start / cell), math.floor(x_end / cell) + 1):
            for gy in range(math.floor(y_start / cell), math.floor(y_end / cell) + 1):
                for idx in self._grid.get((gx, gy), ()):
                    if idx in seen:
                        continue
                    seen.add(idx)
                    ox, oy, ow, oh = self._rects[idx]
                    if not (
                        x_end <= ox
                        or ox + ow + pad <= x_start
                        or y_end <= oy
                        or oy + oh + pad <= y_start
                    ):
                        return False
        return True

    def find(
        self,
        anchor=(0.0, 0.0),
        size=(NODE_WIDTH, NODE_HEIGHT),
        radius=240.0,
        angle_start=-90.0,
        angle_step=30.0,
        radius_growth=130.0,
        max_rings=16,
        padding=None,
    ):
        """Return the first free top-left slot on expanding rings."""
        w, h = float(size[0]), float(size[1])
        ax, ay = float(anchor[0]), float(anchor[1])
        half_w, half_h = w / 2.0, h / 2.0
        pad = self._padding if padding is None else float(padding)
        base_angles = _ring_angles(angle_start, angle_step)
        for ring in range(max_rings):
            r = radius + ring * radius_growth
            phase = math.radians(ring * angle_step / 2.0)
            for base_angle in base_angles:
                angle = base_angle + phase
                x = ax + r * math.cos(angle) - half_w
                y = ay + r * math.sin(angle) - half_h
                if self.is_free(x, y, w, h, padding=pad):
                    return (x, y)
        return (ax - half_w, ay + radius + max_rings * radius_growth)


def find_free_slot(
    occupied,
    anchor=(0.0, 0.0),
    size=(NODE_WIDTH, NODE_HEIGHT),
    radius=240.0,
    angle_start=-90.0,
    angle_step=30.0,
    radius_growth=130.0,
    max_rings=16,
    padding=36.0,
):
    """Place a node of ``size`` near ``anchor`` without overlapping.

    ``anchor`` is the reference point (usually a parent node centre) and the
    search walks expanding rings of angles around it, returning the first
    top-left position whose rectangle clears every entry in ``occupied``.
    """
    return FreeSlotFinder(occupied, padding=padding).find(
        anchor=anchor,
        size=size,
        radius=radius,
        angle_start=angle_start,
        angle_step=angle_step,
        radius_growth=radius_growth,
        max_rings=max_rings,
        padding=padding,
    )


def _point_xy(pos):
    """Extract an `(x, y)` pair from a Qt point or a plain tuple."""
    if hasattr(pos, "x") and hasattr(pos, "y"):
        return (float(pos.x()), float(pos.y()))
    if isinstance(pos, (tuple, list)) and len(pos) >= 2:
        return (float(pos[0]), float(pos[1]))
    return (0.0, 0.0)


def child_tree_positions(
    root_rect,
    children,
    occupied=(),
    h_gap=CHILD_H_GAP,
    v_gap=CHILD_V_GAP,
    clearance=CHILD_CLEARANCE,
):
    """Place a rooted tree of variable-size cards strictly below root_rect.

    root_rect is ``(x, y, w, h)`` of the fixed source node.  children is
    a list of nested specs ``{"id": ..., "size": (w, h), "children": [...]}``.
    Siblings are centred under their parent with at least h_gap between
    cards; each level starts v_gap below the tallest card in the previous
    level, so tall content never overlaps the next row.  occupied lists
    rectangles of existing nodes that the new subtree must keep clear of by at
    least clearance pixels.  Returns ``{id: (x, y)}`` top-left positions.
    """
    if not children:
        return {}
    rx, ry, rw, rh = root_rect
    root_cx = rx + rw / 2.0
    occupied = [tuple(o) for o in occupied]

    subtree_width = {}

    def measure(spec):
        own_w = float(spec["size"][0])
        kids = spec.get("children") or []
        if kids:
            row = sum(measure(kid) for kid in kids) + h_gap * (len(kids) - 1)
            width = max(own_w, row)
        else:
            width = own_w
        subtree_width[spec["id"]] = width
        return width

    for spec in children:
        measure(spec)

    levels = []

    def assign_x(spec, cx, depth):
        while len(levels) <= depth:
            levels.append([])
        w, h = (float(spec["size"][0]), float(spec["size"][1]))
        levels[depth].append((spec["id"], cx - w / 2.0, w, h))
        kids = spec.get("children") or []
        if kids:
            row = sum(subtree_width[kid["id"]] for kid in kids) + h_gap * (
                len(kids) - 1
            )
            cursor = cx - row / 2.0
            for kid in kids:
                kw = subtree_width[kid["id"]]
                assign_x(kid, cursor + kw / 2.0, depth + 1)
                cursor += kw + h_gap

    row_width = sum(subtree_width[spec["id"]] for spec in children) + h_gap * (
        len(children) - 1
    )
    cursor = root_cx - row_width / 2.0
    for spec in children:
        sw = subtree_width[spec["id"]]
        assign_x(spec, cursor + sw / 2.0, 0)
        cursor += sw + h_gap

    positions = {}
    prev_bottom = ry + rh
    for level in levels:
        y = prev_bottom + v_gap
        # Push colliding cards down just past the existing nodes in their way.
        for _ in range(128):
            push = 0.0
            for _, x, w, h in level:
                rect = (x, y, w, h)
                for other in occupied:
                    if rects_overlap(rect, other, clearance):
                        push = max(push, other[1] + other[3] + v_gap - y)
            if push <= 0.0:
                break
            y += push
        for nid, x, w, h in level:
            positions[nid] = (x, y)
        prev_bottom = max(y + h for _, _, _, h in level)
    return positions


def child_arc_positions(
    parent_pos,
    count,
    parent_size=(NODE_WIDTH, NODE_HEIGHT),
    child_size=(NODE_WIDTH, NODE_HEIGHT),
    radius=None,
    arc_deg=None,
    spacing=48.0,
    min_radius=220.0,
):
    """Place count children in a downward Maltego-style row.

    The old radial/arc placement is replaced by a size-aware row below the
    parent.  The legacy parameters are accepted for callers that still pass
    them, but spacing now honours CHILD_H_GAP and CHILD_V_GAP.
    """
    del radius, arc_deg, min_radius
    if count <= 0:
        return []
    px, py = _point_xy(parent_pos)
    pw, ph = (float(parent_size[0]), float(parent_size[1]))
    cw, ch = (float(child_size[0]), float(child_size[1]))
    specs = [{"id": index, "size": (cw, ch), "children": []} for index in range(count)]
    positions = child_tree_positions(
        (px, py, pw, ph),
        specs,
        h_gap=max(CHILD_H_GAP, float(spacing)),
        v_gap=CHILD_V_GAP,
    )
    return [positions[index] for index in range(count)]


def compute_hierarchical_layout(
    nodes: list[dict],
    edges: list[dict],
    root_id: str | None = None,
    direction: str = "down",
    h_spacing: float | None = None,
    v_spacing: float | None = None,
    scale: float = 1.0,
) -> LayoutResult:
    """Top-down tree layout (tidy-tree style) honouring card sizes.

    Parents are centred above their children and siblings keep at least
    CHILD_H_GAP between their cards.  Each level starts below the
    tallest card of the previous level with CHILD_V_GAP clearance, so
    tall content cards never overlap the next row.  Returned coordinates are
    node centres, matching compute_layout.
    """
    if not nodes:
        return LayoutResult(positions={})

    sizes = {
        n["id"]: (
            float(n.get("width", NODE_WIDTH)),
            float(n.get("height", NODE_HEIGHT)),
        )
        for n in nodes
    }
    h_gap = CHILD_H_GAP if h_spacing is None else float(h_spacing)
    v_gap = CHILD_V_GAP if v_spacing is None else float(v_spacing)

    g = nx.DiGraph()
    for n in nodes:
        g.add_node(n["id"])
    for e in edges:
        src, tgt = e["source"], e["target"]
        if src in g and tgt in g and src != tgt:
            g.add_edge(src, tgt)

    children = {nid: sorted(g.successors(nid)) for nid in g.nodes}
    roots = [nid for nid in g.nodes if g.in_degree(nid) == 0]
    if root_id and root_id in g:
        roots = [root_id] + [r for r in roots if r != root_id]
    if not roots:
        roots = [max(g.nodes, key=lambda nid: g.out_degree(nid))]

    level: dict[str, int] = {}
    tree_children: dict[str, list[str]] = {nid: [] for nid in g.nodes}
    ordered_roots: list[str] = []
    visited: set[str] = set()

    def assign(nid: str, depth: int, path: frozenset[str]) -> None:
        visited.add(nid)
        level[nid] = depth
        for kid in children[nid]:
            if kid in visited or kid in path:
                continue
            tree_children[nid].append(kid)
            assign(kid, depth + 1, path | {nid})

    for root in roots:
        if root in visited:
            continue
        ordered_roots.append(root)
        assign(root, 0, frozenset())

    remaining = [nid for nid in g.nodes if nid not in visited]
    if remaining:
        undirected = g.to_undirected()
        for nid in remaining:
            if nid in visited:
                continue
            component = nx.node_connected_component(undirected, nid)
            start = max(component, key=lambda x: g.out_degree(x))
            ordered_roots.append(start)
            assign(start, 0, frozenset())

    subtree_width: dict[str, float] = {}

    def measure(nid: str) -> float:
        if nid in subtree_width:
            return subtree_width[nid]
        kids = tree_children[nid]
        row = (
            sum(measure(kid) for kid in kids) + h_gap * (len(kids) - 1) if kids else 0.0
        )
        width = max(sizes[nid][0], row)
        subtree_width[nid] = width
        return width

    for root in ordered_roots:
        measure(root)

    centres: dict[str, float] = {}
    root_row = sum(subtree_width[r] for r in ordered_roots) + h_gap * (
        len(ordered_roots) - 1
    )
    cursor = -root_row / 2.0

    def place_x(nid: str, left: float) -> None:
        centres[nid] = left + sizes[nid][0] / 2.0
        kids = tree_children[nid]
        if not kids:
            return
        row = sum(subtree_width[kid] for kid in kids) + h_gap * (len(kids) - 1)
        kid_left = left + (subtree_width[nid] - row) / 2.0
        for kid in kids:
            place_x(kid, kid_left)
            kid_left += subtree_width[kid] + h_gap

    for root in ordered_roots:
        place_x(root, cursor)
        cursor += subtree_width[root] + h_gap

    depth_tops: dict[int, float] = {}
    max_depth = max(level.values(), default=0)
    for depth in range(max_depth + 1):
        if depth == 0:
            top = 0.0
        else:
            top = (
                max(
                    depth_tops[depth - 1] + sizes[nid][1]
                    for nid in level
                    if level[nid] == depth - 1
                )
                + v_gap
            )
        depth_tops[depth] = top

    positions: dict[str, tuple[float, float]] = {}
    for nid, cx in centres.items():
        cy = depth_tops[level[nid]] + sizes[nid][1] / 2.0
        if direction == "up":
            cy = -cy
        positions[nid] = (cx * scale, cy * scale)
    return LayoutResult(positions=positions)
