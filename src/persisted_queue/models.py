"""
persisted_queue.models

Core data models for the PersistedQueue library.

These models intentionally contain no SQLite-specific code.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any


class JobStatus(StrEnum):
    """
    Lifecycle states of a queued job.
    """

    PENDING = "pending"
    PROCESSING = "processing"
    DONE = "done"
    FAILED = "failed"


@dataclass(slots=True, frozen=True)
class Job:
    """
    Represents a job that has been claimed from the queue.

    Job instances are immutable. Methods such as queue.done(),
    queue.fail(), and queue.retry() modify the queue state in
    the database, not this object.
    """

    id: int
    payload: Any
    status: JobStatus

    retry_count: int = 0

    created: datetime | None = None
    claimed: datetime | None = None
    finished: datetime | None = None

    worker: str | None = None
    error: str | None = None

    @property
    def attempt(self) -> int:
        """
        Human-friendly attempt number.

        Returns:
            1 for the first execution,
            2 for the first retry,
            3 for the second retry,
            ...
        """
        return self.retry_count + 1


@dataclass(slots=True, frozen=True)
class QueueStats:
    """
    Summary of the current queue state.
    """

    pending: int = 0
    processing: int = 0
    done: int = 0
    failed: int = 0
    total: int = 0
