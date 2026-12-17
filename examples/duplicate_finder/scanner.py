"""Coordinate concurrent filesystem scanners for the duplicate_finder demo.

The caller supplies a posting queue and filesystem roots. Each root is
processed by one scanner task; at most DEFAULT_SCANNER_TEAM_SIZE tasks run
concurrently unless the caller specifies another team size.
"""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import pickle
from collections.abc import Iterable

from persistedqueue import Queue

from .scanner_worker import scan_worker


DEFAULT_SCANNER_TEAM_SIZE = 2


def scan_folders(
    queue: Queue,
    folders: Iterable[str | Path],
    team_size: int = DEFAULT_SCANNER_TEAM_SIZE,
) -> list[int]:
    """Scan independent roots and post serialized ScanResult messages.

    Returns posted-message counts in the same order as the input folders.
    Scanning a root again intentionally posts its paths again; knowledge
    deduplication belongs to the fingerprint stage, not the scanner.
    """
    if not isinstance(team_size, int) or isinstance(team_size, bool) or team_size < 1:
        raise ValueError("team_size must be a positive integer")

    roots = list(folders)
    if not roots:
        return []

    with ThreadPoolExecutor(max_workers=min(len(roots), team_size)) as executor:
        return list(
            executor.map(
                lambda root: scan_worker(root, queue, serialize=pickle.dumps),
                roots,
            )
        )
