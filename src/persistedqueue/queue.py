# queue.py

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING

from .exceptions import (
    InvalidStateError,
    MessageNotFoundError,
    OwnershipError,
)
from .message import Message

if TYPE_CHECKING:
    from .bus import MessageBus


class Queue:
    """
    Represents a persisted queue.

    A Queue is the primary operational interface used by
    applications to post, claim, complete, and fail messages.

    Instances are created by MessageBus and should not be
    instantiated directly by application code.
    """

    @staticmethod
    def _normalize_payload(payload) -> bytes:
        try:
            return bytes(memoryview(payload))
        except TypeError as exc:
            raise TypeError("payload must support the buffer protocol") from exc

    def __init__(
        self,
        bus: MessageBus,
        name: str,
        max_retries: int,
        claim_timeout: int,
    ) -> None:
        self._bus = bus

        self.name = name
        self.max_retries = max_retries
        self.claim_timeout = claim_timeout

    def _recover_expired_claims(self) -> None:
        """
        Return expired CLAIMED messages back to PENDING.
        """

        now = datetime.now(UTC)

        rows = self._bus._connection.execute(
            """
            SELECT
                id,
                claimed_at
            FROM envelopes
            WHERE
                queue_name = ?
                AND state = 'CLAIMED'
                AND claimed_at IS NOT NULL
            """,
            (self.name,),
        ).fetchall()

        for envelope_id, claimed_at_text in rows:
            claimed_at = datetime.fromisoformat(claimed_at_text)

            age_seconds = (now - claimed_at).total_seconds()

            if age_seconds > self.claim_timeout:
                self._bus._connection.execute(
                    """
                    UPDATE envelopes
                    SET
                        state = 'PENDING',
                        claimed_by = NULL,
                        claimed_at = NULL
                    WHERE id = ?
                    """,
                    (envelope_id,),
                )

        self._commit_if_needed()

    def _commit_if_needed(self) -> None:
        """
        Commit immediately when no application transaction
        is active.

        When inside a bus.transaction() block, commit/rollback
        is controlled by the transaction manager.
        """

        if not self._bus._in_transaction:
            self._bus._connection.commit()

    def post(self, payload) -> Message:
        """
        Persist a new message into the queue.
        """

        self._bus._ensure_open()

        payload = self._normalize_payload(payload)

        created_at = datetime.now(UTC)

        with self._bus._lock:
            cursor = self._bus._connection.execute(
                """
                INSERT INTO messages
                (
                    payload,
                    created_at
                )
                VALUES (?, ?)
                """,
                (
                    payload,
                    created_at.isoformat(),
                ),
            )

            message_id = cursor.lastrowid

            self._bus._connection.execute(
                """
                INSERT INTO envelopes
                (
                    queue_name,
                    message_id,
                    state
                )
                VALUES (?, ?, 'PENDING')
                """,
                (
                    self.name,
                    message_id,
                ),
            )

            self._commit_if_needed()

        return Message(
            id=message_id,
            payload=payload,
            created_at=created_at,
        )

    def claim(self, worker: str) -> Message | None:
        """
        Claim the oldest pending message.
        """

        self._bus._ensure_open()

        with self._bus._lock:

            self._recover_expired_claims()

            has_claim = self._bus._connection.execute(
                """
                SELECT 1
                FROM envelopes
                WHERE
                    queue_name = ?
                    AND state = 'CLAIMED'
                    AND claimed_by = ?
                LIMIT 1
                """,
                (
                    self.name,
                    worker,
                ),
            ).fetchone()

            if has_claim is not None:
                return None

            row = self._bus._connection.execute(
                """
                SELECT
                    m.id,
                    m.payload,
                    m.created_at
                FROM envelopes e
                INNER JOIN messages m
                    ON m.id = e.message_id
                WHERE
                    e.queue_name = ?
                    AND e.state = 'PENDING'
                ORDER BY e.id
                LIMIT 1
                """,
                (self.name,),
            ).fetchone()

            if row is None:
                return None

            message_id, payload, created_at = row

            claimed_at = datetime.now(UTC).isoformat()

            self._bus._connection.execute(
                """
                UPDATE envelopes
                SET
                    state = 'CLAIMED',
                    claimed_by = ?,
                    claimed_at = ?
                WHERE
                    queue_name = ?
                    AND message_id = ?
                """,
                (
                    worker,
                    claimed_at,
                    self.name,
                    message_id,
                ),
            )

            self._commit_if_needed()

        return Message(
            id=message_id,
            payload=payload,
            created_at=datetime.fromisoformat(created_at),
        )

    def complete(
        self,
        worker: str,
        message: Message,
    ) -> None:
        """
        Mark a claimed message as completed.
        """

        self._bus._ensure_open()

        with self._bus._lock:
            row = self._bus._connection.execute(
                """
                SELECT
                    state,
                    claimed_by
                FROM envelopes
                WHERE
                    queue_name = ?
                    AND message_id = ?
                """,
                (
                    self.name,
                    message.id,
                ),
            ).fetchone()

            if row is None:
                raise MessageNotFoundError(f"Message {message.id} not found.")

            state, claimed_by = row

            if state != "CLAIMED":
                raise InvalidStateError(f"Cannot complete message in state '{state}'.")

            if claimed_by != worker:
                raise OwnershipError(
                    f"Message {message.id} is owned by "
                    f"'{claimed_by}', not '{worker}'."
                )

            self._bus._connection.execute(
                """
                UPDATE envelopes
                SET
                    state = 'COMPLETED',
                    finished_at = ?
                WHERE
                    queue_name = ?
                    AND message_id = ?
                """,
                (
                    datetime.now(UTC).isoformat(),
                    self.name,
                    message.id,
                ),
            )

            self._commit_if_needed()

    def fail(
        self,
        worker: str,
        message: Message,
    ) -> None:
        """
        Mark a claimed message as failed.

        If retries remain, the message returns to PENDING.

        If retries are exhausted, the message transitions
        to DEAD.
        """

        self._bus._ensure_open()

        with self._bus._lock:
            row = self._bus._connection.execute(
                """
                SELECT
                    state,
                    retry_count,
                    claimed_by
                FROM envelopes
                WHERE
                    queue_name = ?
                    AND message_id = ?
                """,
                (
                    self.name,
                    message.id,
                ),
            ).fetchone()

            if row is None:
                raise MessageNotFoundError(f"Message {message.id} not found.")

            state, retry_count, claimed_by = row

            if state != "CLAIMED":
                raise InvalidStateError(f"Cannot fail message in state '{state}'.")

            if claimed_by != worker:
                raise OwnershipError(
                    f"Message {message.id} is owned by "
                    f"'{claimed_by}', not '{worker}'."
                )

            retry_count += 1

            if retry_count >= self.max_retries:
                new_state = "DEAD"
                finished_at = datetime.now(UTC).isoformat()

                self._bus._connection.execute(
                    """
                    UPDATE envelopes
                    SET
                        state = ?,
                        retry_count = ?,
                        finished_at = ?
                    WHERE
                        queue_name = ?
                        AND message_id = ?
                    """,
                    (
                        new_state,
                        retry_count,
                        finished_at,
                        self.name,
                        message.id,
                    ),
                )
            else:
                self._bus._connection.execute(
                    """
                    UPDATE envelopes
                    SET
                        state = 'PENDING',
                        retry_count = ?,
                        claimed_by = NULL,
                        claimed_at = NULL,
                        finished_at = NULL
                    WHERE
                        queue_name = ?
                        AND message_id = ?
                    """,
                    (
                        retry_count,
                        self.name,
                        message.id,
                    ),
                )

            self._commit_if_needed()

    def __repr__(self) -> str:
        return (
            f"Queue("
            f"name={self.name!r}, "
            f"max_retries={self.max_retries}, "
            f"claim_timeout={self.claim_timeout}"
            f")"
        )
