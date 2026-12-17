"""Coordinate the duplicate_finder fingerprint worker team.

This batch-oriented coordinator drains currently claimable scan messages.
Run it after scanner producers finish. An empty queue is not a reliable
shutdown signal while producers may still be posting messages.
"""

from concurrent.futures import ThreadPoolExecutor

from persistedqueue import Queue

from .fingerprint_worker import fingerprint_worker
from .knowledge import Knowledge


DEFAULT_FINGERPRINT_TEAM_SIZE = 2


def fingerprint_queue(
    scan_queue: Queue,
    hash_queue: Queue,
    knowledge: Knowledge,
    team_size: int = DEFAULT_FINGERPRINT_TEAM_SIZE,
) -> list[int]:
    """Drain claimable scan messages with a team of fingerprint workers.

    Returns one completed-message count per worker, in worker-id order.
    The caller owns MessageBus and Knowledge initialization/lifecycles.

    This is intended for a finite batch after all scanners have finished.
    It does not wait for future messages or retry delayed claims.
    """
    if isinstance(team_size, bool) or not isinstance(team_size, int) or team_size < 1:
        raise ValueError("team_size must be a positive integer")

    with ThreadPoolExecutor(max_workers=team_size) as executor:
        return list(
            executor.map(
                lambda index: fingerprint_worker(
                    scan_queue,
                    hash_queue,
                    knowledge,
                    f"fingerprint-{index + 1}",
                ),
                range(team_size),
            )
        )
