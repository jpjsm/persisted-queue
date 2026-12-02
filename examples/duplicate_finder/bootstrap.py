from pathlib import Path
import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS content_identification
(
    file_id TEXT PRIMARY KEY,
    path TEXT NOT NULL,
    fingerprint BLOB NOT NULL,
    content_hash BLOB
);

CREATE INDEX IF NOT EXISTS idx_fingerprint_pathid
ON content_identification(
    fingerprint,
    file_id
);

CREATE INDEX IF NOT EXISTS idx_hash_pathid
ON content_identification(
    content_hash,
    file_id
);
"""


def bootstrap_database(database_path: str) -> None:
    connection = sqlite3.connect(database_path)

    try:
        connection.executescript(SCHEMA)
        connection.commit()
    finally:
        connection.close()


def bootstrap_queue(queue_path: str) -> None:
    Path(queue_path).mkdir(parents=True, exist_ok=True)


def bootstrap(
    database_path: str,
    hash_queue_path: str,
    duplicate_queue_path: str,
) -> None:
    bootstrap_database(database_path)
    bootstrap_queue(hash_queue_path)
    bootstrap_queue(duplicate_queue_path)
