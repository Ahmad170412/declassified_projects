"""Thread-safe in-memory state for intercepted flows."""

from __future__ import annotations

import threading
import time

from .models import (
    PENDING_STATES,
    TERMINAL_STATES,
    FlowRecord,
    FlowState,
    RequestModel,
    ResponseModel,
)


class FlowStore:
    """Owns all flow records and coordinates proxy-thread / UI-thread access."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._condition = threading.Condition(self._lock)
        self._flows: dict[str, FlowRecord] = {}
        self._order: list[str] = []
        self._sequence = 0

    # -- lifecycle ---------------------------------------------------------

    def add_intercepted(self, flow_id: str, request: RequestModel) -> FlowRecord:
        with self._condition:
            self._sequence += 1
            record = FlowRecord(
                id=flow_id,
                sequence=self._sequence,
                state=FlowState.INTERCEPTED,
                original_request=request.clone(),
                request=request.clone(),
            )
            self._flows[flow_id] = record
            self._order.append(flow_id)
            self._condition.notify_all()
            return record.clone()

    # -- reads -------------------------------------------------------------

    def get(self, flow_id: str) -> FlowRecord | None:
        with self._condition:
            record = self._flows.get(flow_id)
            return record.clone() if record is not None else None

    def state(self, flow_id: str) -> FlowState | None:
        with self._condition:
            record = self._flows.get(flow_id)
            return record.state if record is not None else None

    def count(self) -> int:
        with self._condition:
            return len(self._flows)

    def all_flows(self) -> list[FlowRecord]:
        with self._condition:
            return [self._flows[flow_id].clone() for flow_id in self._order]

    # -- updates -----------------------------------------------------------

    def update_request(self, flow_id: str, request: RequestModel) -> FlowRecord | None:
        """Store an edited request. Only allowed while still intercepted."""
        with self._condition:
            record = self._flows.get(flow_id)
            if record is None or record.state not in (
                FlowState.INTERCEPTED,
                FlowState.MODIFIED,
            ):
                return None
            record.request = request.clone()
            record.state = (
                FlowState.MODIFIED if record.modified else FlowState.INTERCEPTED
            )
            record.updated_at = time.time()
            self._condition.notify_all()
            return record.clone()

    def mark_sending(self, flow_id: str) -> FlowRecord | None:
        with self._condition:
            record = self._flows.get(flow_id)
            if record is None or record.state not in (
                FlowState.INTERCEPTED,
                FlowState.MODIFIED,
            ):
                return None
            record.state = FlowState.SENDING
            record.updated_at = time.time()
            self._condition.notify_all()
            return record.clone()

    def mark_auto_forwarded(self, flow_id: str) -> FlowRecord | None:
        with self._condition:
            record = self._flows.get(flow_id)
            if record is None or record.state not in (
                FlowState.INTERCEPTED,
                FlowState.MODIFIED,
            ):
                return None
            record.state = FlowState.SENDING
            record.updated_at = time.time()
            self._condition.notify_all()
            return record.clone()

    def mark_dropped(self, flow_id: str) -> FlowRecord | None:
        with self._condition:
            record = self._flows.get(flow_id)
            if record is None or record.state not in PENDING_STATES:
                return None
            record.state = FlowState.DROPPED
            record.updated_at = time.time()
            self._condition.notify_all()
            return record.clone()

    def set_response(self, flow_id: str, response: ResponseModel) -> FlowRecord | None:
        with self._condition:
            record = self._flows.get(flow_id)
            if record is None:
                return None
            if record.state == FlowState.DROPPED:
                return record.clone()
            record.response = response.clone()
            record.state = FlowState.RESPONDED
            record.error = None
            record.updated_at = time.time()
            self._condition.notify_all()
            return record.clone()

    def set_error(self, flow_id: str, message: str) -> FlowRecord | None:
        with self._condition:
            record = self._flows.get(flow_id)
            if record is None:
                return None
            if record.state == FlowState.DROPPED:
                return record.clone()
            record.error = message
            record.state = FlowState.ERROR
            record.updated_at = time.time()
            self._condition.notify_all()
            return record.clone()

    # -- waiting -----------------------------------------------------------

    def wait_for_completion(self, flow_id: str, timeout: float) -> FlowRecord | None:
        """Block until the flow reaches a terminal state or the timeout expires."""
        deadline = time.monotonic() + max(timeout, 0.0)
        with self._condition:
            while True:
                record = self._flows.get(flow_id)
                if record is None:
                    return None
                if record.state in TERMINAL_STATES:
                    return record.clone()
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return record.clone()
                self._condition.wait(remaining)
