# tests/test_phase2.py

from datetime import datetime, UTC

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

    return bus.create_queue("scan")


# ============================================================
# post()
# ============================================================


def test_post_empty_payload(queue):
    message = queue.post(b"")

    assert message.payload == b""


def test_empty_payload_survives_round_trip(queue):
    posted = queue.post(b"")

    claimed = queue.claim(worker="worker-1")

    assert claimed is not None
    assert claimed.id == posted.id
    assert claimed.payload == b""


def test_post_returns_message(queue):
    message = queue.post(b"hello")

    assert isinstance(message, Message)


def test_post_assigns_integer_id(queue):
    message = queue.post(b"hello")

    assert isinstance(message.id, int)
    assert message.id > 0


def test_post_generates_unique_ids(queue):
    m1 = queue.post(b"one")
    m2 = queue.post(b"two")

    assert m1.id != m2.id


def test_post_stores_payload(queue):
    payload = b"hello world"

    message = queue.post(payload)

    assert message.payload == payload


def test_post_assigns_timestamp(queue):
    message = queue.post(b"hello")

    assert isinstance(
        message.created_at,
        datetime,
    )


@pytest.mark.parametrize(
    "payload",
    [
        b"hello",
        bytearray(b"hello"),
        memoryview(b"hello"),
    ],
)
def test_post_accepts_bytes_like_payloads(
    queue,
    payload,
):
    queue.post(payload)


def test_post_normalizes_bytearray(queue):
    message = queue.post(bytearray(b"abc"))

    assert message.payload == b"abc"


def test_post_normalizes_memoryview(queue):
    message = queue.post(memoryview(b"abc"))

    assert message.payload == b"abc"


@pytest.mark.parametrize(
    "payload",
    [
        "hello",
        123,
        {"a": 1},
        ["a", "b"],
        object(),
        True,
        None,
    ],
)
def test_post_rejects_non_bytes_like_payloads(
    queue,
    payload,
):
    with pytest.raises(TypeError):
        queue.post(payload)


def test_post_preserves_binary_payload(
    queue,
):
    payload = bytes(
        [
            0x00,
            0x01,
            0x7F,
            0x80,
            0xFF,
        ]
    )

    message = queue.post(payload)

    assert message.payload == payload


# ============================================================
# claim()
# ============================================================


def test_claim_empty_queue_returns_none(queue):
    assert queue.claim(worker="worker-1") is None


def test_claim_returns_message(queue):
    queue.post(b"payload")

    message = queue.claim(worker="worker-1")

    assert isinstance(message, Message)


def test_claim_returns_first_posted_message(queue):
    first = queue.post(b"first")

    queue.post(b"second")

    claimed = queue.claim(worker="worker-1")

    assert claimed.id == first.id


def test_claim_returns_fifo_order(queue):
    m1 = queue.post(b"one")
    m2 = queue.post(b"two")
    m3 = queue.post(b"three")

    c1 = queue.claim(worker="worker-1")
    queue.complete(worker="worker-1", message=c1)

    c2 = queue.claim(worker="worker-1")
    queue.complete(worker="worker-1", message=c2)

    c3 = queue.claim(worker="worker-1")

    assert c1.id == m1.id
    assert c2.id == m2.id
    assert c3.id == m3.id


def test_claim_only_returns_pending_messages(
    queue,
):
    posted = queue.post(b"payload")

    first_claim = queue.claim(worker="worker-1")

    assert first_claim.id == posted.id

    second_claim = queue.claim(worker="worker-1")

    assert second_claim is None


def test_claim_preserves_payload(queue):
    payload = b"example payload"

    queue.post(payload)

    claimed = queue.claim(worker="worker-1")

    assert claimed.payload == payload


# ============================================================
# complete()
# ============================================================


def test_complete_claimed_message(queue):
    queue.post(b"payload")

    message = queue.claim(worker="worker-1")

    queue.complete(worker="worker-1", message=message)


def test_completed_message_is_not_claimable_again(
    queue,
):
    queue.post(b"payload")

    claimed = queue.claim(worker="worker-1")

    queue.complete(worker="worker-1", message=claimed)

    assert queue.claim(worker="worker-1") is None


def test_complete_unknown_message_raises(
    queue,
):
    fake = Message(
        id=-1,
        payload=b"",
        created_at=datetime.now(UTC),
    )

    with pytest.raises(MessageNotFoundError):
        queue.complete(worker="worker-1", message=fake)


def test_complete_pending_message_raises(
    queue,
):
    message = queue.post(b"payload")

    with pytest.raises(InvalidStateError):
        queue.complete(worker="worker-1", message=message)


def test_complete_same_message_twice_raises(
    queue,
):
    queue.post(b"payload")

    message = queue.claim(worker="worker-1")

    queue.complete(worker="worker-1", message=message)

    with pytest.raises(InvalidStateError):
        queue.complete(worker="worker-1", message=message)


# ============================================================
# End-to-end flows
# ============================================================


def test_post_claim_complete_flow(
    queue,
):
    posted = queue.post(b"payload")

    claimed = queue.claim(worker="worker-1")

    assert claimed.id == posted.id

    queue.complete(worker="worker-1", message=claimed)

    assert queue.claim(worker="worker-1") is None


def test_multiple_messages_end_to_end(
    queue,
):
    ids = []

    for value in range(5):
        message = queue.post(f"message-{value}".encode())

        ids.append(message.id)

    claimed_ids = []

    while True:
        message = queue.claim(worker="worker-1")

        if message is None:
            break

        claimed_ids.append(message.id)

        queue.complete(worker="worker-1", message=message)

    assert claimed_ids == ids


def test_messages_survive_bus_restart(
    tmp_path,
):
    db = tmp_path / "queue.db"

    bus = MessageBus(db)

    queue = bus.create_queue("scan")

    payload = b"survives restart"

    posted = queue.post(payload)

    bus.close()

    bus = MessageBus(db)

    queue = bus.get_queue("scan")

    claimed = queue.claim(worker="worker-1")

    assert isinstance(claimed, Message)
    assert claimed.id == posted.id
    assert claimed.payload == payload


def test_completed_messages_do_not_survive_as_pending(
    tmp_path,
):
    db = tmp_path / "queue.db"

    bus = MessageBus(db)

    queue = bus.create_queue("scan")

    queue.post(b"payload")

    message = queue.claim(worker="worker-1")

    if message is not None:
        queue.complete(worker="worker-1", message=message)

    bus.close()

    bus = MessageBus(db)

    queue = bus.get_queue("scan")

    message = queue.claim(worker="worker-1")

    assert message is None
