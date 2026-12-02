# PersistedQueue

> **A Durable Message Bus for Independent Worker Groups**

---

## Design Manifesto

**As simple as possible, but no simpler.**

PersistedQueue exists to solve one problem exceptionally well:

> Persist and coordinate durable messages exchanged between independent worker groups running on a single computer, in a single process.

Everything in the design should support that goal.

Whenever multiple implementations are possible, the more boring implementation wins.

PersistedQueue treats payloads as opaque bytes and performs no serialization, deserialization, content inspection, deduplication, or schema validation.

---

## Core Concepts

### MessageBus
Owns persistence, transactions, synchronization, recovery, and queue management.

### Queue
A durable destination for messages.

### Message
Immutable application data.

### Envelope (Internal)
Infrastructure metadata used to deliver messages reliably.

### Worker

A worker represents a processing slot within a worker group.

Workers are identified by a unique name supplied during claim,
complete, and fail operations.

Examples:

scanner-1
scanner-2
hasher-1
hasher-2

A worker may own at most one actively claimed message at a time.

Ownership is tracked by the Envelope and is never stored inside
the Message.

Workers exist to coordinate pipeline processing and crash recovery.

---

## Worker Ownership Rules

PersistedQueue models pipeline workers as processing slots.

### Single Active Claim

A worker may own zero or one actively claimed message.

Valid:

worker-1 owns no messages

worker-1 -> message A

Invalid:

worker-1 -> message A
worker-1 -> message B

A worker that already owns a claimed message cannot claim another
message until ownership is released.

#### Claim Behavior

A worker that already owns an actively claimed message may not
claim another message.

When a claim is attempted by a worker that already owns a
CLAIMED message, PersistedQueue returns no message.

Example:

message1 = queue.claim(worker="scanner-1")

message2 = queue.claim(worker="scanner-1")

message2 is None

This behavior treats "worker already busy" the same way as
"no work available".

Applications may repeatedly attempt to claim work without
needing to distinguish between these situations.

A worker becomes eligible to claim another message when
ownership is released through:

- complete()
- fail()
- stale-claim recovery

### Ownership

Ownership is stored in the Envelope:

- claimed_by
- claimed_at

Ownership is assigned during claim.

### Ownership Release

Ownership is released when:

- complete()
- fail() returning the message to PENDING
- stale-claim recovery

### Ownership Validation

Only the owning worker may successfully invoke:

- complete(worker, message)
- fail(worker, message)
Operations attempted by a different worker raise OwnershipError.

### Worker Independence

Different workers may simultaneously own different messages.

Example:

worker-A1 -> message 100
worker-A2 -> message 101
worker-A3 -> message 102

This allows parallel processing within a worker group while
preventing a single worker from accumulating multiple active
messages.

worker-A1 cannot simultaneously own message 103 until ownership
of message 100 is released.

### Recovery Interaction

Expired claims lose ownership.

Recovered messages are returned to:

state = PENDING
claimed_by = NULL
claimed_at = NULL

The next worker to claim the message becomes the new owner.

---

## Database Schema

### queues

```sql
CREATE TABLE queues
(
    name TEXT PRIMARY KEY,
    max_retries INTEGER NOT NULL,
    claim_timeout INTEGER NOT NULL
);
```

### messages

```sql
CREATE TABLE messages
(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    payload BLOB NOT NULL,
    created_at TEXT NOT NULL
);
```

### envelopes

```sql
CREATE TABLE envelopes
(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    queue_name TEXT NOT NULL,
    message_id INTEGER NOT NULL,
    state TEXT NOT NULL,
    retry_count INTEGER NOT NULL DEFAULT 0,
    claimed_by TEXT,
    claimed_at TEXT,
    finished_at TEXT,
    last_error TEXT,
    FOREIGN KEY(queue_name) REFERENCES queues(name),
    FOREIGN KEY(message_id) REFERENCES messages(id)
);
```

#### Envelope States

```text
PENDING
CLAIMED
COMPLETED
DEAD
```

### Indexes

```sql
CREATE INDEX idx_envelope_claim
ON envelopes(queue_name, state, id);
```

---

## Message Lifecycle

```text
PENDING
   |
 claim
   |
CLAIMED
 /      complete fail
 |        |
COMPLETED PENDING
           |
      retries exhausted
           |
          DEAD
```

---

## Transaction Model

### Post

```text
BEGIN
INSERT message
INSERT envelope
COMMIT
```

### Claim

```text
BEGIN IMMEDIATE
recover stale claims
find oldest pending message
mark claimed
COMMIT
```

### Complete

```text
BEGIN
verify ownership
mark completed
COMMIT
```

### Fail

```text
BEGIN
verify ownership
increment retry count
return to pending or dead
COMMIT
```

### Worker Recovery

Expired claims are automatically returned to `PENDING` before new work is claimed.

### Application Transactions

```python
with bus.transaction():
    message = scan.claim(worker="scanner-1")
    hashes.post(payload)
    scan.complete(
        worker="scanner-1",
        message=message,
    )
```

All operations commit or roll back together.

---

## Concurrency Guarantees

PersistedQueue guarantees:

- A worker may own at most one active message at a time.
- Exclusive active ownership
- Durable storage
- Atomic state transitions
- FIFO processing
- Consistent retry accounting

Delivery guarantee:

> At-least-once delivery with durable storage and exclusive active ownership.

---

## Reference Implementation Constraints

The v1 implementation intentionally limits scope.

These constraints are design decisions, not temporary omissions.

### Platform Constraints

- SQLite is the only supported storage engine.
- One process, many threads.
- Multiple processes are not a design goal.
- WAL mode is required.

### API Constraints

- Synchronous API only.
- No asyncio API.
- No network protocol.
- No RPC layer.

### Delivery Constraints

- At-least-once delivery.
- FIFO queue ordering.
- Exclusive active ownership.
- Automatic stale-claim recovery.

### Payload Constraints

- Payloads are stored as opaque bytes.
- PersistedQueue performs no serialization.
- PersistedQueue performs no deserialization.
- Applications are responsible for payload encoding and decoding.

### Explicitly Out of Scope

- Delayed messages
- Scheduled messages
- Priorities
- Publish/subscribe
- Message routing
- Dead-letter queues
- Workflow orchestration
- Distributed messaging
- Clustering
- Replication
- Multi-node coordination

Any feature that complicates the mental model must justify its existence against the project's primary goal:

> Reliable, durable message exchange between independent worker groups on a single machine.
