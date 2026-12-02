# exceptions.py
"""
persisted_queue.exceptions

Custom exceptions for the PersistedQueue library.
"""


class PersistedQueueError(Exception):
    pass


class QueueNotFoundError(PersistedQueueError):
    pass


class QueueAlreadyExistsError(PersistedQueueError):
    pass


class QueueClosedError(PersistedQueueError):
    pass


class MessageNotFoundError(PersistedQueueError):
    pass


class InvalidStateError(PersistedQueueError):
    pass


# class OwnershipError(PersistedQueueError):
#     pass


# class TransactionError(PersistedQueueError):
#     pass
