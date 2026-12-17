"""Full-content hashing consumer for the duplicate_finder example.

Files are assumed immutable during the demo. The knowledge database owns
paths; hash requests carry only file identifiers.
"""

import pickle

from persistedqueue import Queue

from .contracts import HashRequest
from .knowledge import Knowledge
from .utilities import full_file_hash


def process_hash(request: HashRequest, knowledge: Knowledge) -> None:
    """Compute and persist the full hash for one known file_id."""
    path = knowledge.get_path(request.file_id)
    if path is None:
        raise KeyError(f"Unknown file_id: {request.file_id}")

    content_hash = full_file_hash(path)
    knowledge.set_content_hash(request.file_id, content_hash)


def hash_worker(
    hash_queue: Queue,
    knowledge: Knowledge,
    worker_id: str,
) -> int:
    """Drain currently claimable HashRequest messages.

    An empty claim terminates this invocation, not necessarily a live
    pipeline. The orchestrator must coordinate producer completion.
    """
    completed = 0

    while (message := hash_queue.claim(worker_id)) is not None:
        try:
            request = pickle.loads(message.payload)
            if not isinstance(request, HashRequest):
                raise TypeError(
                    f"Expected HashRequest, got {type(request).__name__}"
                )
            process_hash(request, knowledge)
        except Exception:
            hash_queue.fail(worker_id, message)
            raise
        else:
            hash_queue.complete(worker_id, message)
            completed += 1

    return completed
