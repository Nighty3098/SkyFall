"""Structured result bus shared by controllers, persistence, graph and reports."""

from __future__ import annotations

from dataclasses import dataclass, field

from PySide6.QtCore import QObject, Signal


@dataclass
class ModuleResult:
    module: str
    target: str
    payload: dict = field(default_factory=dict)
    markdown: str = ""
    kind: str = "result"
    entity_type: str | None = None
    entity_value: str | None = None
    params: dict = field(default_factory=dict)
    run_id: str = ""
    started_at: str = ""
    finished_at: str = ""
    status: str = "completed"
    app_version: str = ""


class ResultBus(QObject):
    resultReady = Signal(object)  # noqa: N815

    def publish(self, result: ModuleResult) -> None:
        self.resultReady.emit(result)

    def subscribe(self, callback) -> None:
        self.resultReady.connect(callback)

    def unsubscribe(self, callback) -> None:
        self.resultReady.disconnect(callback)


RESULT_BUS = ResultBus()
