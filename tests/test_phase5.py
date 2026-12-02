# tests/test_phase5.py

import pytest

from persistedqueue import MessageBus
from persistedqueue.exceptions import TransactionError


@pytest.fixture
def bus(tmp_path):
    db = tmp_path / "queue.db"

    return MessageBus(db)


# ============================================================
# commit behavior
# ============================================================


def test_post_commits(
    bus,
):
    queue = bus.create_queue("scan")

    with bus.transaction():
        queue.post(b"payload")

    message = queue.claim(worker="worker-1")

    assert message is not None


def test_post_rolls_back(
    bus,
):
    queue = bus.create_queue("scan")

    with pytest.raises(RuntimeError):
        with bus.transaction():
            queue.post(b"payload")

            raise RuntimeError()

    assert (
        queue.claim(
            worker="worker-1",
        )
        is None
    )


# ============================================================
# multiple operations
# ============================================================


def test_multiple_posts_commit_together(
    bus,
):
    queue = bus.create_queue("scan")

    with bus.transaction():
        queue.post(b"one")
        queue.post(b"two")
        queue.post(b"three")

    assert (
        queue.claim(
            worker="worker-1",
        )
        is not None
    )

    assert (
        queue.claim(
            worker="worker-2",
        )
        is not None
    )

    assert (
        queue.claim(
            worker="worker-3",
        )
        is not None
    )


def test_multiple_posts_roll_back_together(
    bus,
):
    queue = bus.create_queue("scan")

    with pytest.raises(RuntimeError):
        with bus.transaction():
            queue.post(b"one")
            queue.post(b"two")
            queue.post(b"three")

            raise RuntimeError()

    assert (
        queue.claim(
            worker="worker-1",
        )
        is None
    )


# ============================================================
# claim rollback
# ============================================================


def test_claim_rolls_back(
    bus,
):
    queue = bus.create_queue("scan")

    queue.post(b"payload")

    with pytest.raises(RuntimeError):
        with bus.transaction():
            message = queue.claim(worker="worker-1")

            assert message is not None

            raise RuntimeError()

    message = queue.claim(worker="worker-2")

    assert message is not None


# ============================================================
# complete rollback
# ============================================================


def test_complete_rolls_back(
    bus,
):
    queue = bus.create_queue("scan")

    queue.post(b"payload")

    message = queue.claim(worker="worker-1")

    assert message is not None

    with pytest.raises(RuntimeError):
        with bus.transaction():
            queue.complete(
                worker="worker-1",
                message=message,
            )

            raise RuntimeError()

    queue.complete(
        worker="worker-1",
        message=message,
    )


# ============================================================
# fail rollback
# ============================================================


def test_fail_rolls_back(
    bus,
):
    queue = bus.create_queue(
        "scan",
        max_retries=3,
    )

    queue.post(b"payload")

    message = queue.claim(worker="worker-1")

    assert message is not None

    with pytest.raises(RuntimeError):
        with bus.transaction():
            queue.fail(
                worker="worker-1",
                message=message,
            )

            raise RuntimeError()

    queue.complete(
        worker="worker-1",
        message=message,
    )


# ============================================================
# atomic behavior
# ============================================================


def test_claim_and_complete_commit_together(
    bus,
):
    queue = bus.create_queue("scan")

    queue.post(b"payload")

    with bus.transaction():
        message = queue.claim(worker="worker-1")

        assert message is not None

        queue.complete(
            worker="worker-1",
            message=message,
        )

    assert (
        queue.claim(
            worker="worker-2",
        )
        is None
    )


def test_claim_and_complete_roll_back_together(
    bus,
):
    queue = bus.create_queue("scan")

    queue.post(b"payload")

    with pytest.raises(RuntimeError):
        with bus.transaction():
            message = queue.claim(worker="worker-1")

            assert message is not None

            queue.complete(
                worker="worker-1",
                message=message,
            )

            raise RuntimeError()

    message = queue.claim(worker="worker-2")

    assert message is not None


# ============================================================
# transaction rules
# ============================================================


def test_nested_transactions_not_allowed(
    bus,
):
    with bus.transaction():
        with pytest.raises(
            TransactionError,
        ):
            with bus.transaction():
                pass


def test_empty_transaction(
    bus,
):
    with bus.transaction():
        pass
