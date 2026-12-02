import sqlite3

from duplicate_finder.bootstrap import bootstrap


def test_bootstrap_creates_database(tmp_path):
    database = tmp_path / "duplicates.db"
    hash_queue = tmp_path / "hash_queue"
    duplicate_queue = tmp_path / "duplicate_queue"

    bootstrap(
        str(database),
        str(hash_queue),
        str(duplicate_queue),
    )

    connection = sqlite3.connect(database)
    tables = connection.execute("""
        SELECT name
        FROM sqlite_master
        WHERE type='table'
        """).fetchall()

    assert tables


def test_bootstrap_creates_hash_queue(tmp_path):
    database = tmp_path / "duplicates.db"
    hash_queue = tmp_path / "hash_queue"
    duplicate_queue = tmp_path / "duplicate_queue"

    bootstrap(
        str(database),
        str(hash_queue),
        str(duplicate_queue),
    )

    assert hash_queue.exists()


def test_bootstrap_creates_duplicate_queue(tmp_path):
    database = tmp_path / "duplicates.db"
    hash_queue = tmp_path / "hash_queue"
    duplicate_queue = tmp_path / "duplicate_queue"

    bootstrap(
        str(database),
        str(hash_queue),
        str(duplicate_queue),
    )

    assert duplicate_queue.exists()
