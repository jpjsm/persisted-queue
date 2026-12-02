# tests/test_phase4.py

from datetime import UTC, datetime, timedelta

import sqlite3

import pytest

from persistedqueue import MessageBus
from persistedqueue.message import Message
from persistedqueue.exceptions import (
    OwnershipError,
)


@pytest.fixture
def queue(tmp_path):
    db = tmp_path / "queue.db"

    bus = MessageBus(db)

    return bus.create_queue(
        "scan",
        max_retries=3,
        claim_timeout=300,
    )


# ============================================================
# worker ownership
# ============================================================


def test_claim_assigns_worker(
    tmp_path,
):
    db = tmp_path / "queue.db"

    bus = MessageBus(db)

    queue = bus.create_queue("scan")

    queue.post(b"payload")

    message = queue.claim(worker="worker-1")

    assert isinstance(message, Message)

    conn = sqlite3.connect(db)

    try:
        row = conn.execute(
            """
            SELECT claimed_by
            FROM envelopes
            WHERE message_id = ?
            """,
            (message.id,),
        ).fetchone()
    finally:
        conn.close()

    assert row[0] == "worker-1"


def test_claim_records_claim_time(
    tmp_path,
):
    db = tmp_path / "queue.db"

    bus = MessageBus(db)

    queue = bus.create_queue("scan")

    queue.post(b"payload")

    message = queue.claim(worker="worker-1")

    assert isinstance(message, Message)

    conn = sqlite3.connect(db)

    try:
        row = conn.execute(
            """
            SELECT claimed_at
            FROM envelopes
            WHERE message_id = ?
            """,
            (message.id,),
        ).fetchone()
    finally:
        conn.close()

    assert row[0] is not None


# ============================================================
# single active claim
# ============================================================


def test_worker_can_only_hold_one_claim(
    queue,
):
    queue.post(b"one")
    queue.post(b"two")

    first = queue.claim(worker="worker-1")

    second = queue.claim(worker="worker-1")

    assert first is not None
    assert second is None


def test_different_workers_can_claim_different_messages(
    queue,
):
    queue.post(b"one")
    queue.post(b"two")

    first = queue.claim(worker="worker-1")

    second = queue.claim(worker="worker-2")

    assert first is not None
    assert second is not None

    assert first.id != second.id


def test_worker_can_claim_again_after_complete(
    queue,
):
    queue.post(b"one")
    queue.post(b"two")

    first = queue.claim(worker="worker-1")

    assert first is not None

    queue.complete(
        worker="worker-1",
        message=first,
    )

    second = queue.claim(worker="worker-1")

    assert second is not None


def test_worker_can_claim_again_after_fail(
    queue,
):
    queue.post(b"one")
    queue.post(b"two")

    first = queue.claim(worker="worker-1")

    assert first is not None

    queue.fail(
        worker="worker-1",
        message=first,
    )

    second = queue.claim(worker="worker-1")

    assert second is not None


# ============================================================
# ownership enforcement
# ============================================================


def test_owner_can_complete(
    queue,
):
    queue.post(b"payload")

    message = queue.claim(worker="worker-1")

    assert message is not None

    queue.complete(
        worker="worker-1",
        message=message,
    )


def test_non_owner_cannot_complete(
    queue,
):
    queue.post(b"payload")

    message = queue.claim(worker="worker-1")

    assert message is not None

    with pytest.raises(
        OwnershipError,
    ):
        queue.complete(
            worker="worker-2",
            message=message,
        )


def test_owner_can_fail(
    queue,
):
    queue.post(b"payload")

    message = queue.claim(worker="worker-1")

    assert message is not None

    queue.fail(
        worker="worker-1",
        message=message,
    )


def test_non_owner_cannot_fail(
    queue,
):
    queue.post(b"payload")

    message = queue.claim(worker="worker-1")

    assert message is not None

    with pytest.raises(
        OwnershipError,
    ):
        queue.fail(
            worker="worker-2",
            message=message,
        )


# ============================================================
# stale claim recovery
# ============================================================


def test_expired_claim_returns_to_pending(
    tmp_path,
):
    db = tmp_path / "queue.db"

    bus = MessageBus(db)

    queue = bus.create_queue(
        "scan",
        claim_timeout=300,
    )

    posted = queue.post(b"payload")

    claimed = queue.claim(worker="worker-1")

    assert claimed is not None

    conn = sqlite3.connect(db)

    try:
        expired = (datetime.now(UTC) - timedelta(seconds=301)).isoformat()

        conn.execute(
            """
            UPDATE envelopes
            SET claimed_at = ?
            WHERE message_id = ?
            """,
            (
                expired,
                claimed.id,
            ),
        )

        conn.commit()
    finally:
        conn.close()

    recovered = queue.claim(worker="worker-2")

    assert recovered is not None
    assert recovered.id == posted.id


def test_recovered_message_has_new_owner(
    tmp_path,
):
    db = tmp_path / "queue.db"

    bus = MessageBus(db)

    queue = bus.create_queue(
        "scan",
        claim_timeout=300,
    )

    posted = queue.post(b"payload")

    claimed = queue.claim(worker="worker-1")

    assert claimed is not None

    conn = sqlite3.connect(db)

    try:
        expired = (datetime.now(UTC) - timedelta(seconds=301)).isoformat()

        conn.execute(
            """
            UPDATE envelopes
            SET claimed_at = ?
            WHERE message_id = ?
            """,
            (
                expired,
                claimed.id,
            ),
        )

        conn.commit()
    finally:
        conn.close()

    recovered = queue.claim(worker="worker-2")

    assert recovered is not None

    conn = sqlite3.connect(db)

    try:
        row = conn.execute(
            """
            SELECT claimed_by
            FROM envelopes
            WHERE message_id = ?
            """,
            (posted.id,),
        ).fetchone()
    finally:
        conn.close()

    assert row[0] == "worker-2"


def test_recovery_survives_restart(
    tmp_path,
):
    db = tmp_path / "queue.db"

    bus = MessageBus(db)

    queue = bus.create_queue(
        "scan",
        claim_timeout=300,
    )

    posted = queue.post(b"payload")

    claimed = queue.claim(worker="worker-1")

    assert claimed is not None

    conn = sqlite3.connect(db)

    try:
        expired = (datetime.now(UTC) - timedelta(seconds=301)).isoformat()

        conn.execute(
            """
            UPDATE envelopes
            SET claimed_at = ?
            WHERE message_id = ?
            """,
            (
                expired,
                claimed.id,
            ),
        )

        conn.commit()
    finally:
        conn.close()

    bus.close()

    bus = MessageBus(db)

    queue = bus.get_queue("scan")

    recovered = queue.claim(worker="worker-2")

    assert recovered is not None
    assert recovered.id == posted.id
