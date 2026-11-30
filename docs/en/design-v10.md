# Persisted Queue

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

---

## Why this project exists

`PersistedQueue` exists to solve one problem exceptionally well:

> **Persist and coordinate durable messages exchanged between independent worker groups running on a single computer.**

What it is **not**:

- It is not a distributed system.
- It is not a task scheduler.
- It is not a workflow engine.
- It is not a replacement for RabbitMQ, Kafka, Celery, or Redis.

What **it is**:

- It is intentionally small.
- Its purpose is to provide a reliable, durable, thread-safe message store that allows independent components of an application to communicate without knowing about each other.

The entire library should remain understandable by a single developer in a single evening.

> If reading the complete source requires more than a cup of coffee, we have failed. (🙈🙈 🍵🍵 🤣🤣... maybe you should pick a larger cup)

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

**Workers never communicate directly with each other.**

Workers communicate only through immutable messages.

```txt
Producer
    │
    ▼
Queue
    │
    ▼
Consumer
```

A worker knows only:

- the queue from which it claims messages
- the queue (or queuees) to which it posts new messages

Workers never know who produced a message, nor who will process the messages they create.

From these simple interactions, complete processing pipelines emerge.

---

## Core Concepts

PersistedQueue is built around three public concepts and one internal concept.

### Store

Owns the persistent storage.

Responsible for:

- database connection
- queue management
- transactions
- recovery
- durability

The Store knows nothing about the application's business logic.

---

### Queue

Represents a logical destination for messages.

Examples:

- scan
- hash
- content
- compare
- duplicates

Queues do not know where messages come from, nor where they will go next.

Their only responsibility is to persist messages and allow workers to claim them for processing.

When a worker claims a message, the message remains associated with its queue while it is being processed. The queue guarantees that no other worker can claim the same message simultaneously.

When processing completes successfully, the worker acknowledges the message and the queue removes it.

If processing fails, the worker reports the failure. The queue records that outcome and the application decides whether the message should be retried, moved to another queue, or considered permanently failed.

---

### Message

A Message is an immutable piece of application data.

It contains only information that belongs to the application.

Typical examples include:

- payload
- creation timestamp
- application-defined metadata

A Message never contains processing state.

Once a Message has been posted to a queue, neither producers nor workers can modify its contents.

Applications create new Messages instead of modifying existing ones.

---

### Envelope *(Internal)*

Every persisted Message is internally associated with an Envelope.

The Envelope contains the information required by the messaging infrastructure to manage the processing of a Message, including:

- queue association
- processing state
- ownership
- retry count
- timestamps
- failure information

Applications never interact with Envelopes directly.

This separation ensures that application data remains independent from the infrastructure responsible for transporting and tracking it.

---

## Envelope Lifecycle

Unlike Messages, Envelopes have a lifecycle.

```txt
PENDING
    │
claim()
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

Retry is not another state.

Retry represents another processing attempt of the same Message and is managed by the Envelope.

Messages themselves never change state.

---

## Public API Philosophy

Public APIs should read like English.

```python
store = Store("pipeline.db")

scan = store.queue("scan")
hash = store.queue("hash")

message = scan.claim()

payload = hash_file(message.payload)

hash.post(payload)

scan.complete(message)
```

Objects should represent nouns.

Methods should represent actions.

Applications work exclusively with Messages.

The existence of Envelopes is an implementation detail.

---

## Transactions

Related operations should succeed or fail together.

Example:

```text
claim message
compute hash
post new message
complete original message
```

Whenever possible, these operations should execute within a single transaction.

The library should never leave the system in a partially completed state.

Partial work is worse than failed work.

---

## Thread Safety

The library is designed for:

- one process
- many threads

Multiple worker threads may safely share the same Store.

The library is responsible for synchronization.

Applications should not need explicit locking.

---

## Serialization

Messages are serialized as JSON.

Reasons:

- human readable
- portable
- language independent
- easy to inspect
- easy to debug

The library owns serialization.

Applications own the structure and meaning of the payload.

PersistedQueue intentionally avoids `pickle`.

---

## Error Handling

Errors should never be hidden.

Invalid operations should raise meaningful exceptions.

Recoverable conditions should be explicit.

Silent failures are bugs.

---

## Ownership

PersistedQueue owns the messaging infrastructure.

Applications own the workflow.

The library never knows:

- what a Message means
- what a worker does
- why a Message exists

Its only responsibility is to guarantee that Messages are stored, claimed, and acknowledged reliably.

---

## Non-goals

PersistedQueue intentionally does **not** provide:

- distributed messaging
- networking
- scheduling
- workflow orchestration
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
- implement a new worker in less than an hour
- trust it with millions of messages
- forget it exists because it simply works

When the library disappears into the background,
it has achieved its purpose.
