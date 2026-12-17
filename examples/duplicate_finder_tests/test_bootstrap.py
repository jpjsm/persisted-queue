import pytest

from duplicate_finder.bootstrap import (
    bootstrap,
    SCAN_QUEUE,
    HASH_QUEUE,
)


def test_bootstrap_creates_queues(tmp_path):
    database = tmp_path / "queues.db"

    bus, scan_queue, hash_queue = bootstrap(database)

    try:
        assert database.exists()
        assert scan_queue.name == SCAN_QUEUE
        assert hash_queue.name == HASH_QUEUE

        assert {q.name for q in bus.list_queues()} == {
            SCAN_QUEUE,
            HASH_QUEUE,
        }
    finally:
        bus.close()


def test_bootstrap_is_idempotent(tmp_path):
    database = tmp_path / "queues.db"

    bus, _, _ = bootstrap(database)
    bus.close()

    bus, scan_queue, hash_queue = bootstrap(database)

    try:
        assert scan_queue.name == SCAN_QUEUE
        assert hash_queue.name == HASH_QUEUE
        assert len(bus.list_queues()) == 2
    finally:
        bus.close()


def test_bootstrap_preserves_messages(tmp_path):
    database = tmp_path / "queues.db"
    payload = b"test-file-path"

    bus, scan_queue, _ = bootstrap(database)

    try:
        scan_queue.post(payload)
    finally:
        bus.close()

    bus, scan_queue, _ = bootstrap(database)

    try:
        message = scan_queue.claim("test-worker")

        assert message is not None
        assert message.payload == payload

        scan_queue.complete("test-worker", message)
    finally:
        bus.close()


def test_bootstrap_preserves_queue_configuration(tmp_path):
    database = tmp_path / "queues.db"

    bus, _, _ = bootstrap(database)

    try:
        original = bus.get_queue(SCAN_QUEUE)
        original_retries = original.max_retries
        original_timeout = original.claim_timeout
    finally:
        bus.close()

    bus, scan_queue, _ = bootstrap(database)

    try:
        assert scan_queue.max_retries == original_retries
        assert scan_queue.claim_timeout == original_timeout
    finally:
        bus.close()
