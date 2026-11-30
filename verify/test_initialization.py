"""
Smoke test for Step 1 of PersistedQueue.

Run with:

    python tests/test_initialization.py
"""

from pathlib import Path
import sqlite3

from persisted_queue import PersistedQueue
from persisted_queue.exceptions import PersistedQueueClosedError

DB = Path("test_queue.db")


def cleanup():
    """
    Remove any SQLite files from previous runs.
    """
    for suffix in ("", "-wal", "-shm"):
        path = Path(str(DB) + suffix)
        if path.exists():
            path.unlink()


def print_tables():
    conn = sqlite3.connect(DB)

    tables = conn.execute("""
        SELECT name
        FROM sqlite_master
        WHERE type='table'
        ORDER BY name
    """).fetchall()

    print("\nTables:")

    for table in tables:
        print(f"   {table[0]}")

    conn.close()


def print_schema():
    conn = sqlite3.connect(DB)

    print("\nJobs table schema:")

    rows = conn.execute("PRAGMA table_info(jobs)").fetchall()

    for row in rows:
        print(row)

    conn.close()


def main():

    cleanup()

    print("=" * 60)
    print("PersistedQueue Initialization Test")
    print("=" * 60)

    print("\nCreating queue...")

    q = PersistedQueue(DB)

    print("SUCCESS")

    assert DB.exists()

    print("Database file exists.")

    print_tables()

    print_schema()

    print("\nClosing queue...")

    q.close()

    assert q.closed

    print("SUCCESS")

    print("\nClosing queue again...")

    q.close()

    assert q.closed

    print("SUCCESS")

    print("\nVerifying QueueClosedError...")

    try:
        q._ensure_open()

    except PersistedQueueClosedError:
        print("SUCCESS")

    else:
        raise RuntimeError("QueueClosedError was not raised.")

    print("\nTesting context manager...")

    with PersistedQueue(DB):
        print("Inside context manager")

    print("Context manager exited successfully.")

    cleanup()

    print("\nAll tests passed.")
    print("=" * 60)


if __name__ == "__main__":
    main()
