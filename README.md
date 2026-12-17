# Persisted Queue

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

### Building and Validation

For instructions on building, inspecting, installing, and
validating PersistedQueue distributions, see the
[Build and Validation Guide](docs/en/BUILD-AND-VALIDATION