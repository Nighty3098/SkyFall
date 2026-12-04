"""Edge/corner resize support for frameless windows."""

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtWidgets import QApplication, QWidget

_EDGE_MARGIN = 6


class WindowResizeFilter(QObject):
    """Enable resizing a frameless window by dragging any edge or corner."""

    def __init__(self, window):
        super().__init__(window)
        self._window = window
        self._edges = Qt.Edge(0)
        self._cursor_shape = None

    def install(self):
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)
        self._enable_mouse_tracking(self._window)

    def _enable_mouse_tracking(self, widget):
        try:
            widget.setMouseTracking(True)
            for child in widget.findChildren(object):
                if hasattr(child, "setMouseTracking"):
                    child.setMouseTracking(True)
        except RuntimeError:
            pass

    def _window_alive(self):
        try:
            self._window.objectName()
            return True
        except RuntimeError:
            return False

    def eventFilter(self, obj, event):
        window = self._window
        if not self._window_alive():
            return super().eventFilter(obj, event)
        if window.isMaximized() or window.isFullScreen():
            if self._cursor_shape is not None:
                self._unset_cursor()
            return super().eventFilter(obj, event)

        etype = event.type()
        if etype == QEvent.Type.ChildAdded and hasattr(event, "child"):
            child = event.child()
            if hasattr(child, "setMouseTracking"):
                child.setMouseTracking(True)
                for sub in child.findChildren(object):
                    if hasattr(sub, "setMouseTracking"):
                        sub.setMouseTracking(True)
            return super().eventFilter(obj, event)

        if etype not in (
            QEvent.Type.HoverMove,
            QEvent.Type.MouseMove,
            QEvent.Type.MouseButtonPress,
            QEvent.Type.Leave,
        ):
            return super().eventFilter(obj, event)

        widget = obj if isinstance(obj, QWidget) else None
        if widget is None or not (widget is window or window.isAncestorOf(widget)):
            return super().eventFilter(obj, event)

        if etype == QEvent.Type.Leave and widget is window:
            self._unset_cursor()
            return super().eventFilter(obj, event)

        try:
            global_pos = event.globalPosition().toPoint()
        except AttributeError:
            return super().eventFilter(obj, event)

        local = window.mapFromGlobal(global_pos)
        rect = window.rect()
        on_window = rect.contains(local)
        edges = self._edges_at(local, rect) if on_window else Qt.Edge(0)

        if etype == QEvent.Type.MouseButtonPress:
            if event.button() == Qt.MouseButton.LeftButton and edges:
                handle = window.windowHandle()
                if handle is not None and handle.startSystemResize(edges):
                    self._unset_cursor()
                    return True
            return super().eventFilter(obj, event)

        if on_window and edges:
            self._set_cursor(edges)
        elif self._edges:
            self._unset_cursor()

        return super().eventFilter(obj, event)

    def _edges_at(self, pos, rect):
        edges = Qt.Edge(0)
        margin = _EDGE_MARGIN
        x, y = pos.x(), pos.y()
        left = x <= margin
        right = x >= rect.width() - margin
        top = y <= margin
        bottom = y >= rect.height() - margin

        if left:
            edges |= Qt.Edge.LeftEdge
        if right:
            edges |= Qt.Edge.RightEdge
        if top:
            edges |= Qt.Edge.TopEdge
        if bottom:
            edges |= Qt.Edge.BottomEdge
        return edges

    def _set_cursor(self, edges):
        cursor = self._cursor_for_edges(edges)
        if self._cursor_shape == cursor:
            self._edges = edges
            return
        app = QApplication.instance()
        if app is None:
            return
        if self._cursor_shape is None:
            app.setOverrideCursor(cursor)
        else:
            app.changeOverrideCursor(cursor)
        self._cursor_shape = cursor
        self._edges = edges

    def _unset_cursor(self):
        if self._cursor_shape is None:
            self._edges = Qt.Edge(0)
            return
        app = QApplication.instance()
        if app is not None:
            app.restoreOverrideCursor()
        self._cursor_shape = None
        self._edges = Qt.Edge(0)

    @staticmethod
    def _cursor_for_edges(edges):
        left = bool(edges & Qt.Edge.LeftEdge)
        right = bool(edges & Qt.Edge.RightEdge)
        top = bool(edges & Qt.Edge.TopEdge)
        bottom = bool(edges & Qt.Edge.BottomEdge)

        if (top and left) or (bottom and right):
            return Qt.CursorShape.SizeFDiagCursor
        if (top and right) or (bottom and left):
            return Qt.CursorShape.SizeBDiagCursor
        if left or right:
            return Qt.CursorShape.SizeHorCursor
        if top or bottom:
            return Qt.CursorShape.SizeVerCursor
        return Qt.CursorShape.ArrowCursor
