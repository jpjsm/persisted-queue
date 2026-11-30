# PersistedQueue

## Design Manifesto

> **As simple as possible, but no simpler.**
>
> Our design philosophy is inspired by Albert Einstein's observation:
>
> *"It can scarcely be denied that the supreme goal of all theory is to make the irreducible basic elements as simple and as few as possible without having to surrender the adequate representation of a single datum of experience."*
>
> Popularized in a more concise form by Roger Sessions:
>
> *"Things should be as simple as they can be, but not simpler."*

### Why this project exists

PersistedQueue exists to solve one problem exceptionally well:

> **Move durable messages between independent worker groups running on a single computer.**

It is not a distributed system.

It is not a task scheduler.

It is not a workflow engine.

It is not a replacement for RabbitMQ, Kafka, Celery, or Redis.

It is intentionally small.

Its purpose is to provide a reliable, durable, thread-safe message bus that allows independent components of an application to communicate without knowing about each other.

The entire library should remain understandable by a single developer in a single evening.

If reading the complete source requires more than a cup of coffee, we have failed.

---

## Philosophy

PersistedQueue favors:

- simplicity over features
- readability over cleverness
- durability over maximum throughput
- explicit behavior over hidden magic
- composition over inheritance

Every design decision should support these principles.

---

## Mental Model

The library is based on one simple idea:

**Workers never communicate with each other.**

Workers communicate only through messages.

```txt
Producer
    │
    ▼
Mailbox
    │
    ▼
Consumer
```

A consumer may create additional messages for other mailboxes.

From these simple interactions, complete processing pipelines emerge.

---

## Core Concepts

The library is built around only three public concepts.

### MessageBus

Owns the persistent storage.

Responsible for:

- database connection
- transactions
- recovery
- durability

The MessageBus knows nothing about the application's business logic.

---

### Mailbox

Represents a logical destination for messages.

Examples:

- scan
- hash
- content
- compare
- duplicates

Mailboxes do not know where messages come from, nor where they will go next.

Their only responsibility is to persist messages and make them available for retrieval.

When a worker receives a message, the message remains associated with the mailbox while it is being processed. The mailbox records that the message has been claimed by a worker, preventing other workers from claiming it simultaneously.

When processing completes successfully, the worker acknowledges the message and it is removed from the mailbox.

If processing fails, the worker reports the failure. The message may then be retried, moved to another mailbox, or left in a failed state, depending on the application's policy.

---

### Message

A Message is an immutable piece of information.

It contains:

- payload
- metadata
- lifecycle information

Messages are never modified.

Applications produce new messages instead of changing old ones.

---

## Message Lifecycle

Every message follows exactly one lifecycle.

```txt
NEW
    │
receive()
    │
    ▼
CLAIMED
    │
    ├──────────────┐
    ▼              ▼
complete()      fail()
    │              │
    ▼              ▼
COMPLETED       FAILED
```

Retry is **not** another state.

Retry creates another processing attempt.

---

## Public API Philosophy

Public APIs should read like English.

Example:

```python
bus = MessageBus("pipeline.db")

scan = bus.mailbox("scan")
hash = bus.mailbox("hash")

message = scan.receive()

payload = hash_file(message.payload)

hash.send(payload)

scan.complete(message)
```

Method names should describe actions.

Objects should represent nouns.

---

## Transactions

Related operations should succeed or fail together.

Example:

```pseudo
receive message
compute hash
send new message
complete original message
```

Whenever possible, these operations should execute inside a single transaction.

Partial work is worse than failed work.

---

## Thread Safety

The library is designed for:

- one process
- many threads

Multiple worker threads may safely use the same MessageBus.

The library is responsible for synchronization.

Applications should not need explicit locking.

---

## Serialization

Messages are stored as JSON.

Reasons:

- human readable
- portable
- language independent
- easy to inspect
- easy to debug

The library intentionally avoids pickle.

---

## Error Handling

Errors should never be hidden.

Invalid operations should raise meaningful exceptions.

Recoverable conditions should be explicit.

Silent failures are bugs.

---

## Non-goals

PersistedQueue intentionally does **not** provide:

- distributed messaging
- networking
- scheduling
- priorities
- delayed messages
- replication
- encryption
- authentication
- message routing
- publish/subscribe
- automatic scaling

Those features belong in other systems.

---

## The Boring Rule

Whenever two implementations are possible,
the more boring one wins.

Boring software is easier to understand.

Boring software is easier to debug.

Boring software survives longer.

---

## Success

This project succeeds if a developer can:

- understand the architecture in one evening
- explain it on a whiteboard in ten minutes
- trust it with millions of messages
- forget it exists because it simply works

When the library disappears into the background,
it has achieved its purpose.
