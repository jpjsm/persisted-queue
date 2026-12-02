# PersistedQueue
### A Durable Message Bus for Independent Worker Groups

---

## Design Manifesto

**As simple as possible, but no simpler.**

PersistedQueue exists to solve one problem exceptionally well:

> Persist and coordinate durable messages exchanged between independent worker groups running on a single computer.

Everything in the design should support that goal.

Whenever multiple implementations are possible, the more boring implementation wins.

PersistedQueue treats payloads as opaque bytes and performs no serialization, deserialization, content inspection, deduplication, or schema validation.

---

# Core Concepts

## MessageBus
Owns persistence, transactions, synchronization, recovery, and queue management.

## Queue
A durable destination for messages.

## Message
Immutable application data.

## Envelope (Internal)
Infrastructure metadata used to deliver messages reliably.

---

# Database Schema

## queues

```sql
CREATE TABLE queues
(
    name TEXT PRIMARY KEY,
    max_retries INTEGER NOT NULL,
    claim_timeout INTEGER NOT NULL
);
```

## messages

```sql
CREATE TABLE messages
(
    id TEXT PRIMARY KEY,
    payload TEXT NOT NULL,
    created_at TEXT NOT NULL
);
```

## envelopes

```sql
CREATE TABLE envelopes
(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    queue_name TEXT NOT NULL,
    message_id TEXT NOT NULL,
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

## Envelope States

```text
PENDING
CLAIMED
COMPLETED
DEAD
```

## Indexes

```sql
CREATE INDEX idx_envelope_claim
ON envelopes(queue_name, state, id);
```

---

# Message Lifecycle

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

# Transaction Model

## Post

```text
BEGIN
INSERT message
INSERT envelope
COMMIT
```

## Claim

```text
BEGIN IMMEDIATE
recover stale claims
find oldest pending message
mark claimed
COMMIT
```

## Complete

```text
BEGIN
verify ownership
mark completed
COMMIT
```

## Fail

```text
BEGIN
increment retry count
return to pending or dead
COMMIT
```

## Worker Recovery

Expired claims are automatically returned to `PENDING` before new work is claimed.

## Application Transactions

```python
with bus.transaction():
    message = scan.claim()
    hashes.post(payload)
    scan.complete(message)
```

All operations commit or roll back together.

---

# Concurrency Guarantees

PersistedQueue guarantees:

- Exclusive active ownership
- Durable storage
- Atomic state transitions
- FIFO processing
- Consistent retry accounting

Delivery guarantee:

> At-least-once delivery with durable storage and exclusive active ownership.

---

# Reference Implementation Constraints

The v1 implementation intentionally limits scope.

These constraints are design decisions, not temporary omissions.

## Platform Constraints

- SQLite is the only supported storage engine.
- One process, many threads.
- Multiple processes are not a design goal.
- WAL mode is required.

## API Constraints

- Synchronous API only.
- No asyncio API.
- No network protocol.
- No RPC layer.

## Delivery Constraints

- At-least-once delivery.
- FIFO queue ordering.
- Exclusive active ownership.
- Automatic stale-claim recovery.

## Serialization Constraints

- JSON payloads only.
- No pickle.
- No custom serializers in v1.

## Explicitly Out of Scope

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
