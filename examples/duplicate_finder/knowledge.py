"""
Knowledge persistence for the duplicate_finder example.

This module owns the knowledge database.

Responsibilities:
- Initialize and reset the knowledge database.
- Record newly discovered files.
- Detect fingerprint collisions.
- Store full-content hashes.
- Retrieve confirmed duplicate groups.

Assumptions:
- Files are immutable for the duration of the demonstration.
- File_id uniquely identifies a file by its path.
- Existing file records are never reprocessed or overwritten.

This module has no dependency on PersistedQueue.
"""

import sqlite3
from pathlib import Path
from contextlib import contextmanager
from collections.abc import Generator

SCHEMA = """
CREATE TABLE IF NOT EXISTS Files_information
(
    File_id TEXT PRIMARY KEY,
    File_path TEXT NOT NULL,
    File_Fingerprint TEXT NOT NULL,
    File_ContentHash TEXT
);

CREATE INDEX IF NOT EXISTS idx_fingerprint
ON Files_information(File_Fingerprint, File_id);

CREATE INDEX IF NOT EXISTS idx_content_hash
ON Files_information(File_ContentHash, File_id);
"""


class Knowledge:
    """
    Persistent knowledge about discovered files.

    Each operation uses its own SQLite connection,
    allowing independent workers to access the database.
    """

    def __init__(self, database_path: str | Path):
        self.database_path = Path(database_path)

    @contextmanager
    def _connect(self) -> Generator[sqlite3.Connection, None, None]:
        connection = sqlite3.connect(
            self.database_path,
            timeout=30.0,
        )

        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def initialize(self) -> None:
        """
        Initialize the knowledge database.

        Safe to call repeatedly.
        Existing knowledge is preserved.
        """
        self.database_path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        with self._connect() as connection:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.executescript(SCHEMA)

    def reset(self) -> None:
        """
        Remove all accumulated knowledge.

        Must only be called when workers are stopped.
        The database schema is preserved.
        """
        with self._connect() as connection:
            connection.execute("DELETE FROM Files_information")

    def contains(self, file_id: str) -> bool:
        """
        Determine whether a file is already known.

        Workers can use this check to avoid calculating
        fingerprints for previously discovered files.
        """
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT 1
                FROM Files_information
                WHERE File_id = ?
                """,
                (file_id,),
            ).fetchone()

        return row is not None

    def record_file(
        self,
        file_id: str,
        path: str,
        fingerprint: str,
    ) -> list[str]:
        """
        Record a previously unknown file.

        Existing records are never modified.

        If the new file creates or extends a fingerprint
        collision group, return the file_ids of all group
        members that still require full-content hashes.

        Returns an empty list when:
        - The file was already known.
        - No fingerprint collision exists.

        Insertion and collision detection are performed
        within a single SQLite write transaction.
        """
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")

            cursor = connection.execute(
                """
                INSERT OR IGNORE INTO Files_information
                (
                    File_id,
                    File_path,
                    File_Fingerprint
                )
                VALUES (?, ?, ?)
                """,
                (file_id, path, fingerprint),
            )

            # Previously known file: nothing to do.
            if cursor.rowcount == 0:
                return []

            rows = connection.execute(
                """
                SELECT
                    File_id,
                    File_ContentHash
                FROM Files_information
                WHERE File_Fingerprint = ?
                ORDER BY File_id
                """,
                (fingerprint,),
            ).fetchall()

            # No fingerprint collision.
            if len(rows) < 2:
                return []

            # Return only files requiring full hashing.
            return [
                existing_id
                for existing_id, content_hash in rows
                if content_hash is None
            ]

    def get_path(self, file_id: str) -> str | None:
        """
        Retrieve the path associated with a file_id.

        Returns None if the file is unknown.
        """
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT File_path
                FROM Files_information
                WHERE File_id = ?
                """,
                (file_id,),
            ).fetchone()

        return row[0] if row else None

    def set_content_hash(
        self,
        file_id: str,
        content_hash: str,
    ) -> None:
        """
        Store the full-content hash for a known file.

        A previously stored content hash is preserved.
        Repeated identical updates are harmless.
        """
        with self._connect() as connection:
            cursor = connection.execute(
                """
                UPDATE Files_information
                SET File_ContentHash = ?
                WHERE File_id = ?
                  AND File_ContentHash IS NULL
                """,
                (content_hash, file_id),
            )

            if cursor.rowcount == 0:
                row = connection.execute(
                    """
                    SELECT File_ContentHash
                    FROM Files_information
                    WHERE File_id = ?
                    """,
                    (file_id,),
                ).fetchone()

                if row is None:
                    raise KeyError(f"Unknown file_id: {file_id}")

                if row[0] != content_hash:
                    raise ValueError(
                        f"Conflicting content hash for " f"file_id: {file_id}"
                    )

    def get_duplicates(self) -> dict[str, list[str]]:
        """
        Retrieve confirmed duplicate groups.

        A duplicate group contains at least two files
        sharing the same non-NULL full-content hash.

        Returns:
            {
                content_hash: [path1, path2, ...],
                ...
            }
        """
        with self._connect() as connection:
            rows = connection.execute("""
                SELECT
                    File_ContentHash,
                    File_path
                FROM Files_information
                WHERE File_ContentHash IN
                (
                    SELECT File_ContentHash
                    FROM Files_information
                    WHERE File_ContentHash IS NOT NULL
                    GROUP BY File_ContentHash
                    HAVING COUNT(*) > 1
                )
                ORDER BY File_ContentHash, File_path
                """).fetchall()

        duplicates: dict[str, list[str]] = {}

        for content_hash, path in rows:
            duplicates.setdefault(content_hash, []).append(path)

        return duplicates

    def count_files(self) -> int:
        with self._connect() as connection:
            return connection.execute(
                "SELECT COUNT(*) FROM Files_information"
            ).fetchone()[0]
