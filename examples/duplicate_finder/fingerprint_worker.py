"""Consume scanned paths, record fingerprints, and schedule full hashes.

Demo assumption: files do not change during processing.
This stage is not transactionally atomic across the knowledge DB and queue.
"""

import pickle
from pathlib import Path

from persistedqueue import Queue

from .contracts import HashRequest, ScanResult
from .knowledge import Knowledge
from .utilities import FULL_HASH_THRESHOLD, file_fingerprint, get_file_id


def process_fingerprint(
    scan: ScanResult,
    knowledge: Knowledge,
    hash_queue: Queue,
) -> None:
    """Process one ScanResult, including collision handling.

    Known file_ids are skipped. When a collision is discovered, all members
    without a content hash are handled, including the original member.
    """
    path = Path(scan.path)
    file_id = get_file_id(str(path))

    if knowledge.contains(file_id):
        return

    fingerprint = file_fingerprint(path)
    pending_ids = knowledge.record_file(file_id, str(path), fingerprint)

    for pending_id in pending_ids:
        pending_path = knowledge.get_path(pending_id)
        if pending_path is None:
            raise KeyError(f"Missing path for file_id: {pending_id}")

        if Path(pending_path).stat().st_size <= FULL_HASH_THRESHOLD:
            # For small files, file_fingerprint() hashes the entire content.
            # All members in this collision group share the fingerprint.
            knowledge.set_content_hash(pending_id, fingerprint)
        else:
            hash_queue.post(pickle.dumps(HashRequest(file_id=pending_id)))


def fingerprint_worker(
    scan_queue: Queue,
    hash_queue: Queue,
    knowledge: Knowledge,
    worker_id: str,
) -> int:
    """Consume currently claimable ScanResult messages.

    Returns number of completed messages. An empty claim ends this call,
    not necessarily the overall pipeline: orchestration must coordinate
    producer completion and any further polling.
    """
    completed = 0

    while (message := scan_queue.claim(worker_id)) is not None:
        try:
            scan = pickle.loads(message.payload)
            if not isinstance(scan, ScanResult):
                raise TypeError(f"Expected ScanResult, got {type(scan).__name__}")
            process_fingerprint(scan, knowledge, hash_queue)
        except Exception:
            scan_queue.fail(worker_id, message)
            raise
        else:
            scan_queue.complete(worker_id, message)
            completed += 1

    return completed
