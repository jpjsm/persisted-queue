"""
Bootstrap the PersistedQueue infrastructure
for the duplicate_finder example.
"""

from pathlib import Path

from persistedqueue import MessageBus, Queue
from persistedqueue.exceptions import QueueAlreadyExistsError

SCAN_QUEUE = "scan"
HASH_QUEUE = "hash"


def ensure_queue(
    bus: MessageBus,
    name: str,
    *,
    max_retries: int = 3,
    claim_timeout: int = 300,
) -> Queue:
    """
    Return an existing queue or create it if necessary.
    """
    try:
        return bus.create_queue(
            name,
            max_retries=max_retries,
            claim_timeout=claim_timeout,
        )
    except QueueAlreadyExistsError:
        return bus.get_queue(name)


def bootstrap(
    database_path: str | Path,
) -> tuple[MessageBus, Queue, Queue]:
    """
    Initialize the message bus and ensure both
    pipeline queues exist.

    Returns:
        (bus, scan_queue, hash_queue)

    The caller owns the MessageBus lifecycle.
    """
    bus = MessageBus(database_path)

    try:
        scan_queue = ensure_queue(bus, SCAN_QUEUE)
        hash_queue = ensure_queue(bus, HASH_QUEUE)

        return bus, scan_queue, hash_queue

    except Exception:
        bus.close()
        raise
