# PersistedQueue
### A Durable Message Bus for Independent Worker Groups

---

## Design Manifesto

**As simple as possible, but no simpler.**

PersistedQueue exists to solve one problem exceptionally well:

> Persist and coordinate durable messages exchanged between independent worker groups running on a single computer.

Everything in the design should support that goal.

Whenever multiple implementations are possible, the more boring implementation wins.

Boring software is easier to understand, easier to debug, and more likely to survive for years.

---

# Why This Project Exists

Modern applications frequently consist of independent worker groups:

```text
Scanner
    ↓
Hasher
    ↓
Indexer
    ↓
Reporter
```

These workers need a way to exchange information safely.

PersistedQueue provides a durable communication layer between them.

Workers communicate by exchanging immutable messages through queues.

Workers never communicate directly.

Workers never depend on each other.

Workers never need to know who created a message or who will process it next.

---

# What PersistedQueue Is

PersistedQueue is:

- a durable message bus
- SQLite-backed
- thread-safe
- designed for a single process
- designed for multiple worker threads
- intentionally small
- easy to understand

PersistedQueue owns the messaging infrastructure.

Applications own the workflow.

---

# What PersistedQueue Is Not

PersistedQueue is not:

- a distributed system
- a workflow engine
- a task scheduler
- a message broker
- RabbitMQ
- Kafka
- Redis
- Celery
- a pub/sub system

If you need networking, clustering, replication, routing, election protocols, or distributed coordination, you are looking for a different project.

---

# Core Philosophy

PersistedQueue knows nothing about application behavior.

It never knows:

- what a message means
- which file is being processed
- what a worker does
- why a message exists

The application knows these things.

PersistedQueue only guarantees:

- messages are stored
- messages can be claimed
- messages can be completed
- failed attempts can be retried
- worker crashes do not lose messages

Nothing more.

Nothing less.

---

# Mental Model

Workers communicate exclusively through messages.

```text
Producer
    │
    ▼
 Queue
    │
    ▼
Consumer
```

A worker only knows:

- which queue it reads from
- which queue it writes to

A worker never knows:

- who produced a message
- who will process the message later

This separation allows complex processing pipelines to emerge from simple components.

---

# Core Concepts

PersistedQueue is built around four concepts.

## MessageBus

The MessageBus owns all persistence.

Responsibilities:

- SQLite connection
- transactions
- synchronization
- recovery
- queue management

Example:

```python
bus = MessageBus("pipeline.db")
```

The MessageBus knows nothing about application data.

## Queue

A Queue represents a durable destination for messages.

Examples:

```python
scan
hash
index
compare
duplicates
```

Queues do not know business logic.

Queues only manage message delivery.

## Message

A Message is immutable application data.

Messages may contain:

- payload
- creation timestamp
- message identifier

Messages never contain:

- retry counts
- worker ownership
- processing state
- failure information

## Envelope (Internal)

Every persisted Message is associated with an internal Envelope.

Applications never interact with Envelopes directly.

---

# Message Lifecycle

```text
          post()

             │

             ▼

         PENDING

             │

          claim()

             │

             ▼

         CLAIMED

        ╱        ╲

complete()      fail()

    │             │

    ▼             ▼

COMPLETED      PENDING
              (retry)
```

If retries are exhausted:

```text
CLAIMED
    │
 fail()
    │
    ▼
 DEAD
```

---

# Retry Model

Retries belong to the Queue configuration.

```python
scan = bus.queue("scan", max_retries=3)
```

A failed processing attempt does not create a failed message.

It creates another processing attempt.

---

# Worker Crash Recovery

Worker crashes are expected.

Every queue defines a claim timeout.

```python
scan = bus.queue(
    "scan",
    claim_timeout=300,
)
```

When the timeout expires the message becomes available again.

---

# Public API

## Producer

```python
scan.post({"path": "/tmp/report.pdf"})
```

## Consumer

```python
message = scan.claim()
```

## Success

```python
scan.complete(message)
```

## Failure

```python
scan.fail(message)
```

---

# Transactions

Related operations should succeed or fail together.

Partial work is worse than failed work.

---

# Serialization

Messages are stored as JSON.

PersistedQueue intentionally avoids pickle.

---

# Thread Safety

Designed for:

```text
One Process
Many Threads
```

---

# Error Handling

Errors must never be hidden.

Silent failure is a bug.

---

# Persistence Guarantees

Once `queue.post()` returns successfully, the message is durable.

Durability is more important than maximum throughput.

---

# Non-Goals

PersistedQueue intentionally does not provide:

- networking
- distributed messaging
- clustering
- replication
- delayed delivery
- scheduled messages
- priorities
- routing
- pub/sub
- workflow orchestration

---

# Success

PersistedQueue succeeds if a developer can:

- understand the architecture in one evening
- explain it on a whiteboard in ten minutes
- implement a worker in less than an hour
- safely process millions of messages
- trust messages not to disappear
- forget the library exists because it simply works

When PersistedQueue fades into the background and quietly moves messages reliably, it has achieved its purpose.
