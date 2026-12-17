"""Coordinate the duplicate_finder full-hash worker team.

Batch-oriented: invoke after fingerprint producers finish posting hash
requests. Continuous pipeline operation needs coordinated shutdown.
"""

from concurrent.futures import ThreadPoolExecutor

from persistedqueue import Queue

from .hash_worker import hash_worker
from .knowledge import Knowledge


DEFAULT_HASH_TEAM_SIZE = 2


def hash_queue_items(
    hash_queue: Queue,
    knowledge: Knowledge,
    team_size: int = DEFAULT_HASH_TEAM_SIZE,
) -> list[int]:
    """Process currently claimable hash requests with a worker team.

    Returns completed-message counts in worker-id order.
    """
    if isinstance(team_size, bool) or not isinstance(team_size, int) or team_size < 1:
        raise ValueError("team_size must be a positive integer")

    with ThreadPoolExecutor(max_workers=team_size) as executor:
        return list(
            executor.map(
                lambda index: hash_worker(
                    hash_queue,
                    knowledge,
                    f"hash-{index + 1}",
                ),
                range(team_size),
            )
        )
