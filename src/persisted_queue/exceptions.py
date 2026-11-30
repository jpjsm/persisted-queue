"""
persisted_queue.exceptions

Custom exceptions for the PersistedQueue library.
"""


class PersistedQueueError(Exception):
    """Base class for all queue exceptions."""


class PersistedQueueClosedError(PersistedQueueError):
    """Raised when an operation is attempted on a closed queue."""


class InvalidJobStateError(PersistedQueueError):
    """Raised when a job is not in the expected state."""
