"""
persisted_queue.queue

SQLite-backed persistent FIFO queue.

This module contains the PersistedQueue class. The queue is designed to be:

    - Persistent
    - Thread-safe
    - Simple
    - Dependency-free

Version 0.1 currently implements only queue initialization and database setup.
Version 0.5 should implement:
    post()
    claim()
    complete()
    fail()
    stats()
    row → Job mapping
    JSON serialization
    state validation
"""

from __future__ import annotations

import sqlite3
import threading
from pathlib import Path

from .exceptions import PersistedQueueClosedError


class PersistedQueue:
    """
    SQLite-backed persistent FIFO queue.

    Parameters
    ----------
    database:
        Path to the SQLite database file.
    """

    def __init__(self, database: str | Path):

        self._database = Path(database)

        self._lock = threading.RLock()

        self._condition = threading.Condition(self._lock)

        self._closed = False

        self._conn = sqlite3.connect(
            self._database,
            check_same_thread=False,
        )

        self._conn.row_factory = sqlite3.Row

        self._configure_database()

        self._create_schema()

    # ------------------------------------------------------------------
    # Context manager support
    # ------------------------------------------------------------------

    def __enter__(self) -> "PersistedQueue":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def close(self) -> None:
        """
        Close the queue.

        Safe to call multiple times.
        """

        with self._lock:

            if self._closed:
                return

            self._conn.close()

            self._closed = True

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _ensure_open(self) -> None:
        """
        Raise if the queue has already been closed.
        """

        if self._closed:
            raise PersistedQueueClosedError("The queue has been closed.")

    def _configure_database(self) -> None:
        """
        Configure SQLite for queue usage.
        """

        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA synchronous=NORMAL")
        self._conn.execute("PRAGMA foreign_keys=ON")

    def _create_schema(self) -> None:
        """
        Create the database schema if it does not already exist.
        """

        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS jobs
            (
                id INTEGER PRIMARY KEY AUTOINCREMENT,

                payload TEXT NOT NULL,

                status TEXT NOT NULL,

                retry_count INTEGER NOT NULL DEFAULT 0,

                worker TEXT,

                created TEXT NOT NULL,

                claimed TEXT,

                finished TEXT,

                error TEXT
            )
            """)

        self._conn.commit()
