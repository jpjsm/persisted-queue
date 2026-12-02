# tests/test_phase3.py

from datetime import UTC, datetime

import pytest

from persistedqueue import MessageBus
from persistedqueue.message import Message
from persistedqueue.exceptions import (
    InvalidStateError,
    MessageNotFoundError,
)


@pytest.fixture
def queue(tmp_path):
    db = tmp_path / "queue.db"

    bus = MessageBus(db)

    return bus.create_queue(
        "scan",
        max_retries=3,
    )


# ============================================================
# fail()
# ============================================================


def test_fail_claimed_message(queue):
    queue.post(b"payload")

    message = queue.claim(worker="worker-1")

    assert message is not None

    queue.fail(worker="worker-1", message=message)


def test_fail_unknown_message_raises(
    queue,
):
    fake = Message(
        id=-1,
        payload=b"",
        created_at=datetime.now(UTC),
    )

    with pytest.raises(MessageNotFoundError):
        queue.fail(worker="worker-1", message=fake)


def test_fail_pending_message_raises(
    queue,
):
    message = queue.post(b"payload")

    with pytest.raises(InvalidStateError):
        queue.fail(worker="worker-1", message=message)


def test_fail_completed_message_raises(
    queue,
):
    queue.post(b"payload")

    claimed = queue.claim(worker="worker-1")

    assert claimed is not None

    queue.complete(worker="worker-1", message=claimed)

    with pytest.raises(InvalidStateError):
        queue.fail(worker="worker-1", message=claimed)


# ============================================================
# retry behavior
# ============================================================


def test_failed_message_can_be_reclaimed(
    queue,
):
    posted = queue.post(b"payload")

    claimed = queue.claim(worker="worker-1")

    assert claimed is not None

    queue.fail(worker="worker-1", message=claimed)

    reclaimed = queue.claim(worker="worker-1")

    assert reclaimed is not None
    assert reclaimed.id == posted.id


def test_failed_message_preserves_payload(
    queue,
):
    payload = b"payload"

    queue.post(payload)

    claimed = queue.claim(worker="worker-1")

    assert claimed is not None

    queue.fail(worker="worker-1", message=claimed)

    reclaimed = queue.claim(worker="worker-1")

    assert reclaimed is not None
    assert reclaimed.payload == payload


def test_failed_message_can_eventually_complete(
    queue,
):
    posted = queue.post(b"payload")

    claimed = queue.claim(worker="worker-1")

    assert claimed is not None

    queue.fail(worker="worker-1", message=claimed)

    reclaimed = queue.claim(worker="worker-1")

    assert reclaimed is not None
    assert reclaimed.id == posted.id

    queue.complete(worker="worker-1", message=reclaimed)

    assert queue.claim(worker="worker-1") is None


def test_retry_cycle_can_repeat_up_to_limit(
    queue,
):
    posted = queue.post(b"payload")

    for _ in range(queue.max_retries):
        claimed = queue.claim(worker="worker-1")

        assert claimed is not None
        assert claimed.id == posted.id

        queue.fail(worker="worker-1", message=claimed)


# ============================================================
# dead state
# ============================================================


def test_message_becomes_dead_after_max_retries(
    queue,
):
    queue.post(b"payload")

    for _ in range(queue.max_retries):
        claimed = queue.claim(worker="worker-1")

        assert claimed is not None

        queue.fail(worker="worker-1", message=claimed)

    assert queue.claim(worker="worker-1") is None


def test_dead_message_never_reappears(
    queue,
):
    posted = queue.post(b"payload")

    for _ in range(queue.max_retries):
        claimed = queue.claim(worker="worker-1")

        assert claimed is not None

        queue.fail(worker="worker-1", message=claimed)

    assert queue.claim(worker="worker-1") is None
    assert queue.claim(worker="worker-1") is None
    assert queue.claim(worker="worker-1") is None


def test_dead_message_does_not_block_later_messages(
    queue,
):
    dead = queue.post(b"dead")

    for _ in range(queue.max_retries):
        claimed = queue.claim(worker="worker-1")

        assert claimed is not None
        assert claimed.id == dead.id

        queue.fail(worker="worker-1", message=claimed)

    survivor = queue.post(b"survivor")

    claimed = queue.claim(worker="worker-1")

    assert claimed is not None
    assert claimed.id == survivor.id


# ============================================================
# ordering
# ============================================================


def test_failed_message_returns_to_front_of_queue(
    queue,
):
    first = queue.post(b"first")
    second = queue.post(b"second")

    claimed = queue.claim(worker="worker-1")

    assert claimed is not None
    assert claimed.id == first.id

    queue.fail(worker="worker-1", message=claimed)

    reclaimed = queue.claim(worker="worker-1")

    assert reclaimed is not None
    assert reclaimed.id == first.id


def test_retry_preserves_fifo_order_for_single_message(
    queue,
):
    posted = queue.post(b"payload")

    claimed = queue.claim(worker="worker-1")

    assert claimed is not None

    queue.fail(worker="worker-1", message=claimed)

    reclaimed = queue.claim(worker="worker-1")

    assert reclaimed is not None
    assert reclaimed.id == posted.id


# ============================================================
# end-to-end flows
# ============================================================


def test_fail_then_complete(
    queue,
):
    posted = queue.post(b"payload")

    claimed = queue.claim(worker="worker-1")

    assert claimed is not None

    queue.fail(worker="worker-1", message=claimed)

    reclaimed = queue.claim(worker="worker-1")

    assert reclaimed is not None
    assert reclaimed.id == posted.id

    queue.complete(worker="worker-1", message=reclaimed)

    assert queue.claim(worker="worker-1") is None


def test_multiple_failures_then_complete(
    queue,
):
    posted = queue.post(b"payload")

    for _ in range(2):
        claimed = queue.claim(worker="worker-1")

        assert claimed is not None

        queue.fail(worker="worker-1", message=claimed)

    reclaimed = queue.claim(worker="worker-1")

    assert reclaimed is not None
    assert reclaimed.id == posted.id

    queue.complete(worker="worker-1", message=reclaimed)

    assert queue.claim(worker="worker-1") is None


def test_retry_state_survives_restart(
    tmp_path,
):
    db = tmp_path / "queue.db"

    bus = MessageBus(db)

    queue = bus.create_queue(
        "scan",
        max_retries=3,
    )

    posted = queue.post(b"payload")

    claimed = queue.claim(worker="worker-1")

    assert claimed is not None

    queue.fail(worker="worker-1", message=claimed)

    bus.close()

    bus = MessageBus(db)

    queue = bus.get_queue("scan")

    reclaimed = queue.claim(worker="worker-1")

    assert reclaimed is not None
    assert reclaimed.id == posted.id


def test_dead_state_survives_restart(
    tmp_path,
):
    db = tmp_path / "queue.db"

    bus = MessageBus(db)

    queue = bus.create_queue(
        "scan",
        max_retries=3,
    )

    queue.post(b"payload")

    for _ in range(3):
        claimed = queue.claim(worker="worker-1")

        assert claimed is not None

        queue.fail(worker="worker-1", message=claimed)

    bus.close()

    bus = MessageBus(db)

    queue = bus.get_queue("scan")

    assert queue.claim(worker="worker-1") is None
