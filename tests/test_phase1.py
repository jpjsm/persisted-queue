import sqlite3

import pytest

from persistedqueue import MessageBus
from persistedqueue.exceptions import (
    QueueAlreadyExistsError,
    QueueClosedError,
    QueueNotFoundError,
)


def test_creates_database_file(tmp_path):
    db = tmp_path / "queue.db"

    MessageBus(db)

    assert db.exists()


def test_creates_required_tables(tmp_path):
    db = tmp_path / "queue.db"

    MessageBus(db)

    conn = sqlite3.connect(db)

    try:
        tables = {row[0] for row in conn.execute("""
                SELECT name
                FROM sqlite_master
                WHERE type = 'table'
                """)}
    finally:
        conn.close()

    assert "queues" in tables
    assert "messages" in tables
    assert "envelopes" in tables


def test_creates_required_index(tmp_path):
    db = tmp_path / "queue.db"

    MessageBus(db)

    conn = sqlite3.connect(db)

    try:
        indexes = {row[0] for row in conn.execute("""
                SELECT name
                FROM sqlite_master
                WHERE type = 'index'
                """)}
    finally:
        conn.close()

    assert "idx_envelope_claim" in indexes


def test_enables_wal_mode(tmp_path):
    db = tmp_path / "queue.db"

    MessageBus(db)

    conn = sqlite3.connect(db)

    try:
        mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
    finally:
        conn.close()

    assert mode.lower() == "wal"


def test_create_queue_returns_queue_object(tmp_path):
    db = tmp_path / "queue.db"

    bus = MessageBus(db)

    queue = bus.create_queue(
        "scan",
        max_retries=5,
        claim_timeout=60,
    )

    assert queue.name == "scan"
    assert queue.max_retries == 5
    assert queue.claim_timeout == 60


def test_create_queue_persists_queue(tmp_path):
    db = tmp_path / "queue.db"

    bus = MessageBus(db)

    bus.create_queue(
        "scan",
        max_retries=5,
        claim_timeout=60,
    )

    conn = sqlite3.connect(db)

    try:
        row = conn.execute(
            """
            SELECT
                max_retries,
                claim_timeout
            FROM queues
            WHERE name = ?
            """,
            ("scan",),
        ).fetchone()
    finally:
        conn.close()

    assert row == (5, 60)


def test_create_duplicate_queue_raises(tmp_path):
    db = tmp_path / "queue.db"

    bus = MessageBus(db)

    bus.create_queue("scan")

    with pytest.raises(QueueAlreadyExistsError):
        bus.create_queue("scan")


def test_get_queue_returns_existing_queue(tmp_path):
    db = tmp_path / "queue.db"

    bus = MessageBus(db)

    bus.create_queue(
        "scan",
        max_retries=7,
        claim_timeout=90,
    )

    queue = bus.get_queue("scan")

    assert queue.name == "scan"
    assert queue.max_retries == 7
    assert queue.claim_timeout == 90


def test_get_missing_queue_raises(tmp_path):
    db = tmp_path / "queue.db"

    bus = MessageBus(db)

    with pytest.raises(QueueNotFoundError):
        bus.get_queue("missing")


def test_list_queues_returns_empty_list(tmp_path):
    db = tmp_path / "queue.db"

    bus = MessageBus(db)

    assert bus.list_queues() == []


def test_list_queues_returns_all_queues(tmp_path):
    db = tmp_path / "queue.db"

    bus = MessageBus(db)

    bus.create_queue("scan")
    bus.create_queue("hashes")
    bus.create_queue("results")

    queues = bus.list_queues()

    names = {queue.name for queue in queues}

    assert names == {
        "scan",
        "hashes",
        "results",
    }


def test_reopen_database_preserves_queues(tmp_path):
    db = tmp_path / "queue.db"

    bus = MessageBus(db)

    bus.create_queue(
        "scan",
        max_retries=5,
        claim_timeout=60,
    )

    bus.close()

    bus = MessageBus(db)

    queue = bus.get_queue("scan")

    assert queue.name == "scan"
    assert queue.max_retries == 5
    assert queue.claim_timeout == 60


def test_close_is_idempotent(tmp_path):
    db = tmp_path / "queue.db"

    bus = MessageBus(db)

    bus.close()
    bus.close()


def test_create_queue_after_close_raises(tmp_path):
    db = tmp_path / "queue.db"

    bus = MessageBus(db)

    bus.close()

    with pytest.raises(QueueClosedError):
        bus.create_queue("scan")


def test_get_queue_after_close_raises(tmp_path):
    db = tmp_path / "queue.db"

    bus = MessageBus(db)

    bus.close()

    with pytest.raises(QueueClosedError):
        bus.get_queue("scan")


def test_list_queues_after_close_raises(tmp_path):
    db = tmp_path / "queue.db"

    bus = MessageBus(db)

    bus.close()

    with pytest.raises(QueueClosedError):
        bus.list_queues()


def test_context_manager_closes_bus(tmp_path):
    db = tmp_path / "queue.db"

    with MessageBus(db) as bus:
        bus.create_queue("scan")

    with pytest.raises(QueueClosedError):
        bus.list_queues()


@pytest.mark.parametrize(
    ("name", "max_retries", "claim_timeout"),
    [
        ("scan", 3, 300),
        ("hashes", 5, 60),
        ("results", 10, 600),
    ],
)
def test_create_queue_with_various_settings(
    tmp_path,
    name,
    max_retries,
    claim_timeout,
):
    db = tmp_path / "queue.db"

    bus = MessageBus(db)

    queue = bus.create_queue(
        name,
        max_retries=max_retries,
        claim_timeout=claim_timeout,
    )

    assert queue.name == name
    assert queue.max_retries == max_retries
    assert queue.claim_timeout == claim_timeout
