"""Graph transform controller.

The controller only handles graph interaction.  Built-in transforms live in
``src.transforms.builtin``; user transforms are discovered from
``~/.skyfall/transforms`` (or ``SKYFALL_TRANSFORMS_DIR``) by the transform
registry.
"""

from __future__ import annotations

import asyncio
import inspect

from src.modules.graph_layout import child_tree_positions
from src.transforms import (
    ChildNodeDef,
    TransformDef,
    TransformRegistry,
    TransformResult,
    coerce_transform_result,
)
from src.transforms.builtin import build_builtin_registry
from src.transforms.builtin_handlers import *  # noqa: F403
from src.transforms.helpers import _transform_input
from src.transforms.loader import PluginLoader

_DEFAULT_PLUGIN_DIR = object()


class GraphTransformController:
    def __init__(self, graph_widget, modules, plugin_dir=_DEFAULT_PLUGIN_DIR):
        self._graph = graph_widget
        self._modules = modules
        if plugin_dir is None:
            loader = None
        elif plugin_dir is _DEFAULT_PLUGIN_DIR:
            loader = PluginLoader()
        else:
            loader = PluginLoader(plugin_dir)
        self._registry = TransformRegistry(build_builtin_registry(), loader)

    @property
    def plugin_loader(self):
        return self._registry.plugin_loader

    def reload_plugins(self) -> None:
        """Force a reload of custom transforms from disk."""

        self._registry.reload_plugins()

    def get_transforms(self, node):
        if node is None:
            return []
        return self._registry.get_transforms(node.entity_type)

    def _notify(self, message):
        graph = self._graph
        if graph is not None and hasattr(graph, "status_message"):
            graph.status_message(message)

    def execute(self, node, transform_def):
        if node is None or transform_def is None:
            return
        self._notify(f"Running {transform_def.name}\u2026")
        self._active_tasks = getattr(self, "_active_tasks", set())
        task = asyncio.ensure_future(self._execute_async(node, transform_def))
        self._active_tasks.add(task)
        task.add_done_callback(self._active_tasks.discard)

    def execute_many(self, nodes, transform_def):
        """Run one transform against several nodes as a single undo step."""
        nodes = [node for node in (nodes or []) if node is not None]
        if not nodes or transform_def is None:
            return
        self._active_tasks = getattr(self, "_active_tasks", set())
        task = asyncio.ensure_future(self._execute_many_async(nodes, transform_def))
        self._active_tasks.add(task)
        task.add_done_callback(self._active_tasks.discard)

    async def _execute_many_async(self, nodes, transform_def):
        graph = self._graph
        self._notify(f"Running {transform_def.name} on {len(nodes)} nodes\u2026")
        begin = getattr(graph, "begin_bulk_edit", None)
        end = getattr(graph, "end_bulk_edit", None)
        if callable(begin):
            begin()
        total = 0
        created = []
        try:
            for node in nodes:
                node_transform = next(
                    (
                        candidate
                        for candidate in self.get_transforms(node)
                        if candidate.name == transform_def.name
                    ),
                    transform_def,
                )
                total += await self._execute_async(
                    node, node_transform, report=False, created=created
                )
        finally:
            if callable(end):
                end()
        auto_resolve = getattr(graph, "auto_merge_exact_duplicates", None)
        if callable(auto_resolve):
            try:
                auto_resolve(notify=False)
            except Exception:
                pass
        if created:
            scene = graph.scene() if callable(getattr(graph, "scene", None)) else None
            if scene is not None:
                scene.clearSelection()
            for child in created:
                try:
                    visible = child.scene() is not None
                except RuntimeError:
                    visible = False
                if visible:
                    child.setSelected(True)
        self._notify(
            f"{transform_def.name}: {total} result"
            f"{'s' if total != 1 else ''} from {len(nodes)} node"
            f"{'s' if len(nodes) != 1 else ''}"
        )

    @property
    def modules(self):
        """Modules shared by transform handlers (read-only)."""
        return self._modules

    async def _execute_async(self, node, transform_def, report=True, created=None):
        scene = getattr(node, "scene", None)
        if callable(scene) and scene() is None:
            return 0
        title = (node.title or "").strip()
        content = (node.content or "").strip()
        etype = node.entity_type
        default_prefix = f"New {etype}"

        input_value = _transform_input(node, etype, title, content, default_prefix)
        if transform_def.use_content and content:
            input_value = content
        if not input_value:
            if report:
                self._notify(f"{transform_def.name}: no usable input value")
            return 0

        try:
            if not callable(transform_def.handler):
                result = TransformResult(
                    content=f"{transform_def.name} failed: no handler configured"
                )
            else:
                raw_result = transform_def.handler(input_value, self._modules)
                if inspect.isawaitable(raw_result):
                    raw_result = await raw_result
                result = coerce_transform_result(raw_result)
        except Exception as exc:  # noqa: BLE001 - report failures in the graph
            result = TransformResult(content=f"{transform_def.name} failed: {exc}")
        if callable(scene) and scene() is None:
            return 0
        return self.apply_result(
            node, transform_def, result, created=created, report=report
        )

    def apply_result(self, node, transform_def, result, created=None, report=True):
        """Materialise an already-computed transform result on the graph.

        This method must run on the Qt main thread.  It is also used by the
        graph bridge, which executes potentially slow transform handlers in a
        worker thread and then calls back here to create the child nodes.
        """
        scene = getattr(node, "scene", None)
        if callable(scene) and scene() is None:
            return 0

        children = list(result.children)
        if not children and result.content:
            children.append(
                ChildNodeDef(
                    title=result.content.split("\n")[0][:60],
                    entity_type=transform_def.output_type or "Custom",
                    content=result.content,
                    evidence=list(result.evidence),
                )
            )
        if not children:
            if report:
                self._notify(f"{transform_def.name}: no results")
            return 0

        graph = self._graph
        if graph is None:
            return 0
        begin = getattr(graph, "begin_bulk_edit", None)
        end = getattr(graph, "end_bulk_edit", None)
        if callable(begin):
            begin()
        child_nodes = []
        try:
            child_nodes = self._materialize_children(
                node, children, transform_def.relationship
            )
        finally:
            if callable(end):
                end()

        # Merge exact duplicates created by this transform before reporting,
        # so a graph never visibly accumulates the same e-mail/phone twice.
        auto_resolve = getattr(graph, "auto_merge_exact_duplicates", None)
        if created is None and callable(auto_resolve):
            try:
                auto_resolve(notify=False)
            except Exception:
                pass

        if created is not None:
            created.extend(child_nodes)
        scene_obj = getattr(graph, "scene", None)
        if callable(scene_obj):
            scene = scene_obj()
            if scene is not None:
                scene.clearSelection()
        for child in child_nodes:
            # Auto-resolution may have merged one of the new children into an
            # existing entity, which removes it from the scene.  Selecting the
            # survivors is enough; touching a deleted QGraphicsItem would raise.
            try:
                if child.scene() is None:
                    continue
                child.setSelected(True)
            except RuntimeError:
                continue
        if report:
            self._notify(
                f"{transform_def.name}: {len(child_nodes)} result"
                f"{'s' if len(child_nodes) != 1 else ''}"
            )
        return len(child_nodes)

    def _occupied_rects(self, exclude=()):
        """Rectangles of existing cards, used to avoid overlap when expanding."""

        exclude = set(exclude)
        scene = getattr(self._graph, "scene", None)
        scene_obj = scene() if callable(scene) else None
        if scene_obj is None:
            return []
        node_cls = type(next(iter(exclude))) if exclude else None
        rects = []
        for item in scene_obj.items():
            if item in exclude:
                continue
            if node_cls is not None:
                if not isinstance(item, node_cls):
                    continue
            elif not (hasattr(item, "_width") and hasattr(item, "_height")):
                continue
            rects.append((item.pos().x(), item.pos().y(), item._width, item._height))
        return rects

    def _materialize_children(self, parent, children, default_relationship):
        """Create the whole transform subtree, then lay it out downward.

        All cards (including nested grandchildren) are created before placement
        so their real content heights and the surrounding graph are taken into
        account in a single Maltego-style, top-down layout pass.
        """

        graph = self._graph
        occupied = self._occupied_rects(exclude={parent})
        created_nodes = []

        def build(parent_node, defs, inherited_relationship):
            specs = []
            for cd in defs:
                child = graph.add_node(parent_node.pos(), cd.entity_type)
                child.title = cd.title
                child.content = cd.content
                child.evidence = cd.evidence
                child.update()
                created_nodes.append(child)

                graph.add_edge(
                    parent_node, child, source_port="bottom", target_port="top"
                )
                relationship = cd.relationship or inherited_relationship
                if relationship:
                    for edge in child._edges:
                        if edge.target == child or edge.source == child:
                            edge.relationship_type = relationship
                            edge.update()

                specs.append(
                    {
                        "id": child.id,
                        "size": (child._width, child._height),
                        "children": (
                            build(child, cd.children, relationship)
                            if cd.children
                            else []
                        ),
                    }
                )
            return specs

        root_rect = (
            parent.pos().x(),
            parent.pos().y(),
            parent._width,
            parent._height,
        )
        specs = build(parent, children, default_relationship)
        positions = child_tree_positions(root_rect, specs, occupied=occupied)
        for node in created_nodes:
            pos = positions.get(node.id)
            if pos is not None:
                node.setPos(pos[0], pos[1])
        return created_nodes

    def get_all_types(self):
        return self._registry.get_all_types()


__all__ = [
    "ChildNodeDef",
    "GraphTransformController",
    "TransformDef",
    "TransformResult",
]
