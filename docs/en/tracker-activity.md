# Tracker

## Assessment: 2026-11-30 11:15

Based on the design document, the current codebase is still aligned with an earlier "job queue" design, while the final design has evolved toward a `Mailbox → Message → Envelope` model. Before implementing everything, I would recommend deciding whether to:

1. Finish the current Job-based queue (smallest effort).
1. Refactor to match the final design document (better long-term alignment).
Since you asked to complete the coding and unit tests, I'll assume you want a v1 implementation based on the current source structure, while gradually moving toward the manifesto requirements. The observations below are derived from design-final and the current sources.

### Current gaps

MailBox currently only:

```txt
opens SQLite
creates schema
closes database
```

Missing core operations:

```txt
post()
claim()
complete()
fail()
stats()
row → Job mapping
JSON serialization
state validation
unit tests
```

---

### Suggested MailBox API

```python
mailbox.post(payload)

job = mailbox.claim(worker="worker-1")

mailbox.complete(job)

mailbox.fail(job, "hash failed")

stats = mailbox.stats()
```

This is consistent with the design philosophy in `design-final`.

---

### Additional Exceptions

Extend `exceptions.py`

```python
class JobNotFoundError(MailBoxError):
    """Job does not exist."""

class EmptyQueueError(MailBoxError):
    """No jobs available."""

class SerializationError(MailBoxError):
    """Payload serialization failed."""
```

### MailBox Missing Operations

```python
import json
from datetime import datetime

from .models import JobStatus

def post(self, payload) -> int:
    self._ensure_open()

    encoded = json.dumps(payload)

    cursor = self._conn.execute(
        """
        INSERT INTO jobs
        (
            payload,
            status,
            created
        )
        VALUES (?, ?, ?)
        """,
        (
            encoded,
            JobStatus.PENDING,
            datetime.utcnow().isoformat(),
        ),
    )

    self._conn.commit()
    return cursor.lastrowid

def claim(self, worker: str | None = None) -> Job | None:
    """FIFO behavior"""
    self._ensure_open()

    with self._lock:

        row = self._conn.execute(
            """
            SELECT *
            FROM jobs
            WHERE status = ?
            ORDER BY id
            LIMIT 1
            """,
            (JobStatus.PENDING,),
        ).fetchone()

        if row is None:
            return None

        claimed = datetime.utcnow().isoformat()

        self._conn.execute(
            """
            UPDATE jobs
            SET
                status=?,
                worker=?,
                claimed=?
            WHERE id=?
            """,
            (
                JobStatus.PROCESSING,
                worker,
                claimed,
                row["id"],
            ),
        )

        self._conn.commit()

        return self._load_job(row["id"])

def complete(self, job: Job) -> None:
    self._ensure_open()

    current = self._load_job(job.id)

    if current.status != JobStatus.PROCESSING:
        raise InvalidJobStateError(
            "Only PROCESSING jobs may be completed."
        )

    self._conn.execute(
        """
        UPDATE jobs
        SET
            status=?,
            finished=?
        WHERE id=?
        """,
        (
            JobStatus.DONE,
            datetime.utcnow().isoformat(),
            job.id,
        ),
    )

    self._conn.commit()

def fail(self, job: Job, error: str) -> None:
    self._ensure_open()

    current = self._load_job(job.id)

    if current.status != JobStatus.PROCESSING:
        raise InvalidJobStateError(
            "Only PROCESSING jobs may fail."
        )

    self._conn.execute(
        """
        UPDATE jobs
        SET
            status=?,
            finished=?,
            error=?
        WHERE id=?
        """,
        (
            JobStatus.FAILED,
            datetime.utcnow().isoformat(),
            error,
            job.id,
        ),
    )

    self._conn.commit()

def _load_job(self, job_id: int) -> Job:
    row = self._conn.execute(
        "SELECT * FROM jobs WHERE id=?",
        (job_id,),
    ).fetchone()

    if row is None:
        raise JobNotFoundError(job_id)

    return Job(
        id=row["id"],
        payload=json.loads(row["payload"]),
        status=JobStatus(row["status"]),
        retry_count=row["retry_count"],
        worker=row["worker"],
        created=self._parse(row["created"]),
        claimed=self._parse(row["claimed"]),
        finished=self._parse(row["finished"]),
        error=row["error"],
    )

@staticmethod
def _parse(value):
    if value is None:
        return None

    return datetime.fromisoformat(value)
```

---

### Stats Support

```python
def stats(self) -> QueueStats:

    rows = self._conn.execute(
        """
        SELECT status, COUNT(*)
        FROM jobs
        GROUP BY status
        """
    ).fetchall()

    counts = {r[0]: r[1] for r in rows}

    return QueueStats(
        pending=counts.get(JobStatus.PENDING, 0),
        processing=counts.get(JobStatus.PROCESSING, 0),
        done=counts.get(JobStatus.DONE, 0),
        failed=counts.get(JobStatus.FAILED, 0),
        total=sum(counts.values()),
    )
```

---

### Unit Tests

> **Note**: requires PyTest.

```python
import pytest

from persisted_queue import MailBox

from persisted_queue.exceptions import MailBoxClosedError

def test_database_created(tmp_path):

    db = tmp_path / "queue.db"

    with MailBox(db):
        pass

    assert db.exists()


def test_post_returns_id(tmp_path):

    db = tmp_path / "queue.db"

    with MailBox(db) as q:
        job_id = q.post({"name": "file.txt"})

    assert job_id == 1


def test_claim_job(tmp_path):

    db = tmp_path / "queue.db"

    with MailBox(db) as q:

        q.post({"value": 123})

        job = q.claim(worker="worker1")

        assert job is not None
        assert job.status.name == "PROCESSING"
        assert job.worker == "worker1"


def test_complete_job(tmp_path):

    db = tmp_path / "queue.db"

    with MailBox(db) as q:

        q.post({"x": 1})

        job = q.claim()

        q.complete(job)

        stats = q.stats()

        assert stats.done == 1


def test_fail_job(tmp_path):

    with MailBox(tmp_path / "queue.db") as q:

        q.post({"item": 1})

        job = q.claim()

        q.fail(job, "boom")

        stats = q.stats()

        assert stats.failed == 1


def test_fifo_order(tmp_path):

    with MailBox(tmp_path / "queue.db") as q:

        q.post({"id": 1})
        q.post({"id": 2})
        q.post({"id": 3})

        assert q.claim().payload["id"] == 1
        assert q.claim().payload["id"] == 2
        assert q.claim().payload["id"] == 3


def test_closed_queue_raises(tmp_path):

    q = MailBox(tmp_path / "queue.db")

    q.close()

    with pytest.raises(MailBoxClosedError):
        q.post({"x": 1})


```

---

### Bigger issue

The final design document describes:

```txt
MessageBus
multiple named mailboxes
immutable messages
internal envelopes
message completion removes work from mailbox
```

Your current schema is still a single-queue jobs table. mailbox and models are therefore only partially aligned with design-final.

## Assessment: 2026-11-30 11:53

### Prompt

you're right !!

Let's make sure the final goal and the code are aligned.

### Response

#### final-goal

`PersistedQueue` exists to solve one problem exceptionally well:

> **Persist and coordinate durable messages exchanged between independent worker groups running on a single computer.**

What it is **not**:

- It is not a distributed system.
- It is not a task scheduler.
- It is not a workflow engine.
- It is not a replacement for RabbitMQ, Kafka, Celery, or Redis.

What **it is**:

- It is intentionally small.
- Its purpose is to provide a reliable, durable, thread-safe message bus that allows independent components of an application to communicate without knowing about each other.

- ! **PersistedQueue** owns the messaging infrastructure.
- !  **Applications** own the workflow.

The library never knows:

- what a Message means
- what a worker does
- why a Message exists

Its only responsibility is to guarantee that Messages are stored, claimed, and acknowledged reliably.

How could I make a good design around this, so when a worker takes a message sees to it to complete the job or _"return back the message to the queue"_ if the worker fails for any reason; however messages should able to retry a fixed number of times (the retry definition is a queue definition).

I have tried to remove the 'MailBox' paradigm from the code and documentation.

You tell me what you want to do next:

- propose the "new design" from ground zero
- review updated documentation, source code, and  propose what's next?

### Response

I would choose:

> Option 1: **propose the new design from ground zero**

    The reason is simple: your current design document is much better than the current code, but I think both the original Mailbox model and the current Job model are still carrying assumptions from traditional task queues.

Your stated goal is actually narrower and cleaner:

> Durable messages exchanged between independent worker groups on a single machine.

That's not a queue library. That's a **single-process durable message bus**.

---

#### First principle

The biggest design question is:

> **What happens when a worker claims a message?**

There are only three realistic models.

##### Model A - Delete on claim

```txt
PENDING
  |
claim()
  |
deleted
```

Model review: **BAD**

Reasoning: Worker crashes -> `message lost`

Status: **Reject**

---

##### Model B - Claim ownership

```txt
PENDING
    |
claim()
    |
CLAIMED
    |
 +--------+
 |        |
ack() fail()
 |        |
DONE   PENDING
```

Model review: **Desirable**

Reasoning:

```txt
This is essentially RabbitMQ's ACK model.
Very boring.
Very reliable.
I would strongly recommend this.
```

Status: **Recommended**

#### Second principle

The application owns workflow.

Therefore:

```python
message = queue.claim()

scan_file(message.payload)

queue.complete(message)
```

and

```python
message = queue.claim()

try:
    scan_file(message.payload)
    queue.complete(message)

except Exception:
    queue.fail(message)
```

The queue never knows:

```python
max retries?
dead letter?
send to another queue?
retry now?
retry later?
```

except...

you introduced a requirement:

> retry count belongs to the queue definition

> **I actually like that.**

That means:

```python
files = bus.queue(
    "files",
    max_retries=3,
)
```

- The queue owns retries.
- The application owns processing.

---

#### Third principle

Remove Job

Completely.

The design document is correct. 

Use:

```Python
Message
Envelope (internal)
```

##### Public Model

###### Message

```python
@dataclass(frozen=True, slots=True)
class Message:
    id: str
    payload: Any
    created: datetime
```

> **Nothing else.**

No:

```txt
status
worker
retries
error
attempts
```

Those belong to infrastructure.

---

###### Envelope (Internal Model)

```python
@dataclass
class Envelope:
    id: int

    queue: str

    state: State

    message_id: str

    claimed_by: str | None

    retry_count: int

    created: datetime

    claimed: datetime | None

    finished: datetime | None

    error: str | None
```

Applications never see this.

Ever.

---

###### MessageBus

This should be your primary object.

```python
bus = MessageBus("pipeline.db")
```

because persistence belongs to the bus.

###### Queue

```python
files = bus.queue("files")
hashes = bus.queue("hashes")
```

A queue is lightweight.

Basically:

```python
class Queue:
    def __init__(self, bus, name):
        ...
```

Nothing more.

---

Public API:

- Producer:

```txt
    files.post(
        {
            "path": "/tmp/a.txt"
        }
    )
```

- Worker:

```python
    message = files.claim()
```

- Success:

```python
    files.complete(message)
```

- Failure:

```python
    files.fail(message)
```

> That's the whole API.
>
> Literally.

---

##### Retry design

> _This is where most queue systems become ugly._

I would keep:

- PENDING
- CLAIMED
- COMPLETED

only.

**No** `FAILED` STATE.

Why?

A failed processing attempt is not a message state.

It is an attempt outcome.

The message either:

- `still needs processing`

or

- `is completed`

So:

- `queue.fail(message)`

internally becomes:

- `retry_count += 1`

If:

- `retry_count < max_retries`
then:

- `CLAIMED → PENDING`

Otherwise:

- `CLAIMED → DEAD`

Real lifecycle:

```txt
PENDING
   |
claim
   |
CLAIMED
   |
 +--------------------+
 |                    |
complete             fail
 |                    |
COMPLETED        retry_count +1
                     |
     +---------------+
     |
retry available?
     |
 yes -> PENDING
 no
     |
     v
    DEAD
```

---

##### Worker crash recovery

This is the most important feature.

- Not retries.
- Not JSON.

> **This**.

Suppose:

- `message = queue.claim()`

And worker crashes.

Now:

- `message stuck in CLAIMED`

forever! --> **Bad**

Add claim timeout

Example:

- `claim_timeout=300` seconds.

Before every claim:

- `recover_stale_claims()`

Internally:

```SQL
UPDATE envelopes
SET state='pending'
WHERE
    state='claimed'
    AND claimed_at < timeout
```

> **Now worker crashes do not matter.**

This is the feature that truly makes the queue durable.

---

### Database schema

I would already move toward this:

```SQL
CREATE TABLE messages
(
    id TEXT PRIMARY KEY,
    payload TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE envelopes
(
    id INTEGER PRIMARY KEY,

    queue_name TEXT NOT NULL,

    message_id TEXT NOT NULL,

    state TEXT NOT NULL,

    retry_count INTEGER NOT NULL,

    claimed_by TEXT,

    claimed_at TEXT,

    finished_at TEXT,

    error TEXT,

    FOREIGN KEY(message_id)
        REFERENCES messages(id)
);

```

### What I would do next

Before writing another line of code, I would rewrite the design around exactly 4 concepts:

1. MessageBus
1. Queue
1. Message
1. Envelope (internal)

and completely remove:

- Job
- JobStatus
- Mailbox
- QueueStats

from the domain language.`

Then define:

#### v1 features

```txt
✅ SQLite
✅ JSON messages
✅ persistent storage
✅ thread-safe
✅ claim
✅ complete
✅ automatic retries
✅ stale claim recovery
✅ multiple queues
```

#### v2 features

```txt
✅ dead-letter queue
✅ transactions
✅ queue statistics
✅ batch claim
```

#### Explicitly **out of scope**

```txt
❌ scheduling
❌ delay messages
❌ priorities
❌ pub/sub
❌ distributed workers
❌ networking
❌ clustering
❌ multiple processes
```

I think this version is much closer to the philosophy you're trying to express: a boring, durable, SQLite-backed message bus that a single developer can understand in one evening.

## Assessment: 2026-11-30 13:51

### Prompts

- Generate a markdown file with the final design
- Generate a markdown file with the design implementation plan

### Response

- [PersistedQueue Design Document v21](<./PersistedQueue Design Document-v21.md>)
- [PersistedQueue Implementation Plan-v21](<./PersistedQueue Implementation Plan-v21.md>)

## Assessment: 2026-11-30 15:45

### Prompt

- `Let's begin with phase 1 in 'implementation plan'.`

### Response

Let's start with Phase 1 from PersistedQueue Implementation Plan-v21.md>: schema creation, MessageBus, and Queue creation.

#### Phase 1 Goal

Deliver the minimum foundation:

- Create/open SQLite database
- Create required schema automatically
- Enable WAL mode
- Implement MessageBus
- Implement queue registration/loading
- Implement basic Queue object
- No message operations yet (post, claim, etc. come in Phase 2)

#### Suggested Project Structure

```txt
persistedqueue/
├── __init__.py
├── bus.py
├── queue.py
├── models.py
├── schema.py
├── exceptions.py
└── transaction.py
```

```python
# exceptions.py

class PersistedQueueError(Exception):
    pass


class QueueClosedError(PersistedQueueError):
    pass


class QueueNotFoundError(PersistedQueueError):
    pass


class MessageNotFoundError(PersistedQueueError):
    pass


class InvalidStateError(PersistedQueueError):
    pass


class OwnershipError(PersistedQueueError):
    pass


class SerializationError(PersistedQueueError):
    pass


class TransactionError(PersistedQueueError):
    pass
```

