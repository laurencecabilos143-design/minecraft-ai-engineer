"""A bounded, single-worker task queue for mobile control operations."""

from __future__ import annotations

import os
import queue
import threading
import time
from dataclasses import replace
from typing import Any, Callable, Mapping

from mcai.build.redaction import redact_build_output
from mcai.config.secrets import redact_mapping
from mcai.errors import McaiError

from .errors import ApiError, ConflictError, NotFoundError
from .models import (
    TASK_STATUSES,
    TaskOutcome,
    TaskRecord,
    TaskSubmission,
    new_task_id,
    now_iso,
)

_ACTIVE_STATUSES = frozenset({"queued", "running", "awaiting_approval"})


def _redact_value(value: Any, env: Mapping[str, str]) -> Any:
    if isinstance(value, Mapping):
        return {
            key: _redact_value(item, env)
            for key, item in redact_mapping(value).items()
        }
    if isinstance(value, (list, tuple)):
        return [_redact_value(item, env) for item in value]
    if isinstance(value, str):
        return redact_build_output(value, env)
    return value


class TaskManager:
    """Run one task at a time while HTTP requests remain responsive."""

    def __init__(
        self,
        execute: Callable[[TaskRecord], TaskOutcome],
        *,
        max_queued_tasks: int = 20,
        history_limit: int = 50,
        env: Mapping[str, str] | None = None,
    ) -> None:
        self.execute = execute
        self.max_queued_tasks = max(1, int(max_queued_tasks))
        self.history_limit = max(1, int(history_limit))
        self.env = os.environ if env is None else env
        self._tasks: dict[str, TaskRecord] = {}
        self._lock = threading.RLock()
        self._queue: queue.Queue[str | None] = queue.Queue(
            maxsize=self.max_queued_tasks
        )
        self._stop = threading.Event()
        self._worker: threading.Thread | None = None

    def submit(self, submission: TaskSubmission) -> TaskRecord:
        with self._lock:
            if self._stop.is_set():
                raise ConflictError("the mobile task queue is closed", code="queue_closed")
            if self._queue.qsize() >= self.max_queued_tasks:
                raise ConflictError(
                    "the mobile task queue is full; wait for a task to finish",
                    code="task_queue_full",
                )
            task = TaskRecord(
                task_id=new_task_id(),
                kind=submission.kind,
                goal=submission.goal,
            )
            self._tasks[task.task_id] = task
            self._trim_locked()
            self._queue.put_nowait(task.task_id)
            self._ensure_worker_locked()
            return task

    def get(self, task_id: str) -> TaskRecord:
        with self._lock:
            task = self._tasks.get(task_id)
            if task is None:
                raise NotFoundError(f"task not found: {task_id}")
            return task

    def list(self, limit: int | None = None) -> tuple[TaskRecord, ...]:
        with self._lock:
            tasks = sorted(
                self._tasks.values(),
                key=lambda item: (item.created_at, item.task_id),
                reverse=True,
            )
            selected = self.history_limit if limit is None else max(1, int(limit))
            return tuple(tasks[:selected])

    def counts(self) -> dict[str, int]:
        with self._lock:
            result = {status: 0 for status in TASK_STATUSES}
            for task in self._tasks.values():
                result[task.status] = result.get(task.status, 0) + 1
            return result

    def active(self) -> tuple[TaskRecord, ...]:
        with self._lock:
            return tuple(
                task
                for task in self._tasks.values()
                if task.status in _ACTIVE_STATUSES
            )

    def wait_for(self, task_id: str, *, timeout: float = 10.0) -> TaskRecord:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            task = self.get(task_id)
            if task.status not in {"queued", "running"}:
                return task
            time.sleep(0.02)
        return self.get(task_id)

    def close(self) -> None:
        self._stop.set()
        thread = self._worker
        if thread is not None and thread.is_alive():
            thread.join(timeout=2.0)

    def _ensure_worker_locked(self) -> None:
        if self._worker is not None and self._worker.is_alive():
            return
        self._worker = threading.Thread(
            target=self._run_loop,
            name="mcai-mobile-task-worker",
            daemon=True,
        )
        self._worker.start()

    def _run_loop(self) -> None:
        while not self._stop.is_set():
            try:
                task_id = self._queue.get(timeout=0.25)
            except queue.Empty:
                continue
            if task_id is None:
                break
            task = self._tasks.get(task_id)
            if task is None:
                continue
            self._update(
                task_id,
                status="running",
                phase="running",
                started_at=now_iso(),
            )
            try:
                outcome = self.execute(task)
                if outcome.status not in TASK_STATUSES:
                    outcome = TaskOutcome(
                        status="failed",
                        error=f"worker returned an invalid status: {outcome.status}",
                    )
            except ApiError as exc:
                outcome = TaskOutcome(
                    status="blocked" if exc.status >= 500 else "failed",
                    error=str(exc),
                )
            except McaiError as exc:
                outcome = TaskOutcome(status="failed", error=str(exc))
            except Exception:
                outcome = TaskOutcome(
                    status="failed",
                    error="the task worker encountered an internal error",
                )
            self._update(
                task_id,
                status=outcome.status,
                phase=outcome.phase,
                finished_at=now_iso(),
                proposal_id=outcome.proposal_id,
                run_id=outcome.run_id,
                experiment_id=outcome.experiment_id,
                build_report_id=outcome.build_report_id,
                error=redact_build_output(outcome.error, self.env),
                warnings=tuple(
                    redact_build_output(item, self.env) for item in outcome.warnings
                ),
                result=_redact_value(outcome.result, self.env),
            )

    def _update(self, task_id: str, **fields: Any) -> None:
        with self._lock:
            task = self._tasks.get(task_id)
            if task is None:
                return
            self._tasks[task_id] = replace(task, **fields)
            self._trim_locked()

    def _trim_locked(self) -> None:
        finished = [
            task
            for task in self._tasks.values()
            if task.status not in {"queued", "running"}
        ]
        if len(self._tasks) <= self.history_limit:
            return
        finished.sort(key=lambda item: (item.finished_at, item.created_at))
        remove_count = max(0, len(self._tasks) - self.history_limit)
        for task in finished[:remove_count]:
            self._tasks.pop(task.task_id, None)
