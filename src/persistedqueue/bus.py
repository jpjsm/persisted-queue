from __future__ import annotations

import sqlite3
from pathlib import Path
from threading import RLock

from .exceptions import (
    QueueAlreadyExistsError,
    QueueClosedError,
    QueueNotFoundError,
)
from .queue import Queue
from .schema import SCHEMA


class MessageBus:
    """
    PersistedQueue MessageBus.

    Responsibilities:
    - Own SQLite connection
    - Create schema
    - Manage queues
    - Coordinate queue operations
    """

    def __init__(self, database: str | Path):
        self._closed = False
        self._lock = RLock()

        self._connection = sqlite3.connect(
            database,
            check_same_thread=False,
        )

        self._configure_sqlite()
        self._create_schema()

    def _configure_sqlite(self) -> None:
        self._connection.execute("PRAGMA journal_mode=WAL")
        self._connection.execute("PRAGMA foreign_keys=ON")

    def _create_schema(self) -> None:
        with self._connection:
            self._connection.executescript(SCHEMA)

    def _ensure_open(self) -> None:
        if self._closed:
            raise QueueClosedError("MessageBus is closed.")

    def create_queue(
        self,
        name: str,
        *,
        max_retries: int = 3,
        claim_timeout: int = 300,
    ) -> Queue:
        self._ensure_open()

        with self._lock:
            existing = self._connection.execute(
                """
                SELECT 1
                FROM queues
                WHERE name = ?
                """,
                (name,),
            ).fetchone()

            if existing is not None:
                raise QueueAlreadyExistsError(f"Queue '{name}' already exists.")

            self._connection.execute(
                """
                INSERT INTO queues (
                    name,
                    max_retries,
                    claim_timeout
                )
                VALUES (?, ?, ?)
                """,
                (
                    name,
                    max_retries,
                    claim_timeout,
                ),
            )

            self._connection.commit()

        return Queue(
            bus=self,
            name=name,
            max_retries=max_retries,
            claim_timeout=claim_timeout,
        )

    def get_queue(self, name: str) -> Queue:
        self._ensure_open()

        row = self._connection.execute(
            """
            SELECT
                max_retries,
                claim_timeout
            FROM queues
            WHERE name = ?
            """,
            (name,),
        ).fetchone()

        if row is None:
            raise QueueNotFoundError(f"Queue '{name}' does not exist.")

        return Queue(
            bus=self,
            name=name,
            max_retries=row[0],
            claim_timeout=row[1],
        )

    def list_queues(self) -> list[Queue]:
        self._ensure_open()

        rows = self._connection.execute("""
            SELECT
                name,
                max_retries,
                claim_timeout
            FROM queues
            ORDER BY name
            """).fetchall()

        return [
            Queue(
                bus=self,
                name=name,
                max_retries=max_retries,
                claim_timeout=claim_timeout,
            )
            for name, max_retries, claim_timeout in rows
        ]

    def close(self) -> None:
        if self._closed:
            return

        self._connection.close()
        self._closed = True

    def __enter__(self) -> "MessageBus":
        self._ensure_open()
        return self

    def __exit__(
        self,
        exc_type,
        exc,
        tb,
    ) -> None:
        self.close()
