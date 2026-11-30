# PersistedQueue Implementation Plan

## Purpose

This document translates the design specification into an implementation roadmap.

The objective of v1 is to deliver a durable, thread-safe, SQLite-backed message bus that supports:

- Persistent messages
- Multiple queues
- Exclusive message ownership
- Retry handling
- Worker crash recovery
- Transaction support

---

# Public API

## MessageBus

```python
bus = MessageBus('pipeline.db')
```

Responsibilities:

- Own SQLite connection
- Create schema
- Manage queues
- Manage transactions
- Ensure thread safety

Methods:

```python
queue(name, *, max_retries=3, claim_timeout=300)
transaction()
close()
```

---

## Queue

```python
scan = bus.queue('scan')
```

Methods:

```python
post(payload)
claim(worker=None)
complete(message)
fail(message, reason=None)
```

---

## Message

```python
@dataclass(frozen=True, slots=True)
class Message:
    id: str
    payload: Any
    created_at: datetime
```

No processing state is exposed publicly.

---

# Internal Models

## Envelope

Tracks delivery state.

Fields:

- queue_name
- message_id
- state
- retry_count
- claimed_by
- claimed_at
- finished_at
- last_error

---

# SQLite Schema

## queues

```sql
CREATE TABLE queues (
    name TEXT PRIMARY KEY,
    max_retries INTEGER NOT NULL,
    claim_timeout INTEGER NOT NULL
);
```

## messages

```sql
CREATE TABLE messages (
    id TEXT PRIMARY KEY,
    payload TEXT NOT NULL,
    created_at TEXT NOT NULL
);
```

## envelopes

```sql
CREATE TABLE envelopes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    queue_name TEXT NOT NULL,
    message_id TEXT NOT NULL,
    state TEXT NOT NULL,
    retry_count INTEGER NOT NULL DEFAULT 0,
    claimed_by TEXT,
    claimed_at TEXT,
    finished_at TEXT,
    last_error TEXT
);
```

---

# State Machine

```text
PENDING
  |
claim
  v
CLAIMED
  |   |  fail
  |
complete
  |
  v
COMPLETED
```

Fail path:

```text
CLAIMED
   |
fail
   |
retry available?
   |
 yes ---> PENDING
   |
 no
   v
 DEAD
```

---

# Transaction Boundaries

## Post Message

Atomic operations:

1. Insert message
2. Insert envelope

## Claim Message

Atomic operations:

1. Recover stale claims
2. Select oldest pending message
3. Mark claimed

## Complete Message

Atomic operations:

1. Verify state
2. Verify ownership
3. Mark completed

## Fail Message

Atomic operations:

1. Verify ownership
2. Increase retry count
3. Move to PENDING or DEAD

---

# Worker Recovery

Before every claim:

1. Find stale CLAIMED messages
2. Compare claimed_at with claim_timeout
3. Return expired messages to PENDING

This guarantees crashed workers cannot permanently hold messages.

---

# Exception Hierarchy

```python
PersistedQueueError
├── QueueClosedError
├── QueueNotFoundError
├── MessageNotFoundError
├── InvalidStateError
├── OwnershipError
├── SerializationError
└── TransactionError
```

---

# Thread Safety Strategy

Implementation:

- Single shared SQLite connection
- RLock protecting writes
- WAL mode enabled
- BEGIN IMMEDIATE for claim operations

Guarantee:

A message cannot be simultaneously claimed by two workers.

---

# Unit Test Matrix

## Bus Tests

- create database
- create queue
- reopen existing database
- close bus

## Queue Tests

- post message
- claim message
- FIFO ordering
- complete message
- fail message
- retry tracking
- dead message handling

## Recovery Tests

- stale claim recovery
- worker timeout handling

## Transaction Tests

- rollback on failure
- commit on success

## Concurrency Tests

- multiple workers competing
- single ownership guarantee

## Serialization Tests

- valid JSON payload
- invalid payload rejection

---

# Milestones

## Phase 1

- schema creation
- MessageBus
- Queue creation

## Phase 2

- post
- claim
- complete
- fail

## Phase 3

- retry support
- dead state
- crash recovery

## Phase 4

- transaction API
- concurrency tests

## Phase 5

- documentation polish
- performance validation
- release v1.0.0

---

# Definition of Done

PersistedQueue v1 is complete when:

- All public APIs are implemented.
- All documented state transitions are enforced.
- Crash recovery passes tests.
- Retry handling passes tests.
- Concurrency tests pass.
- Documentation matches implementation.
- The complete codebase can be understood in a single evening.
