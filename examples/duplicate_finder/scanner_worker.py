"""Filesystem producer for the duplicate_finder example.

The scanner knows only about paths and the scan queue. It does not query
knowledge, fingerprint files, or attempt to suppress repeated scans.
"""

from collections.abc import Callable, Iterable, Iterator
from pathlib import Path

from persistedqueue import Queue

from .contracts import ScanResult


def discover_files(root: str | Path) -> Iterator[Path]:
    """Yield regular files recursively under one independent scan root."""
    root = Path(root)
    if not root.is_dir():
        raise NotADirectoryError(root)
    for path in root.rglob("*"):
        if path.is_file():
            yield path


def scan_worker(
    root: str | Path,
    scan_queue: Queue,
    *,
    serialize: Callable[[ScanResult], bytes],
    discover: Callable[[str | Path], Iterable[Path]] = discover_files,
) -> int:
    """Post one serialized ScanResult per discovered file.

    Returns the number of successfully posted messages. A posting failure
    propagates to the caller; previously posted messages remain in the queue.

    The caller owns MessageBus lifecycle and worker concurrency. The
    serialization callback must match the scan consumer's decoder.
    """
    count = 0
    for path in discover(root):
        payload = serialize(ScanResult(path=str(path)))
        scan_queue.post(payload)
        count += 1
    return count
