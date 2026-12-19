# PersistedQueue

**A small, durable, SQLite-backed message bus for independent worker groups running on one computer.**

PersistedQueue helps components of a Python application exchange messages without needing to know about each other. It emphasizes persistence, explicit message handling, and a deliberately small API rather than distributed infrastructure.

**[Installation](#installation) · [Quick start](#quick-start) · [Persistence](#persistence-across-restarts) · [Consumer Validation](#consumer-validation) · [Core concepts](#how-it-works) · [Reference application](#reference-application-duplicate-finder) · [Documentation](#documentation) · [Issues](#reporting-bugs-and-requesting-features) · [Contributing](#contributing)**

## Installation

Requires **Python 3.12 or newer**. The library has been tested with Python 3.12; compatibility with newer versions is not yet independently verified.

```console
pip install persistedqueue
```

PersistedQueue has **no third-party runtime dependencies**. SQLite support comes from Python's standard library. Conda is **not** required to install or use the package.

## Quick start

The following example demonstrates the public PersistedQueue API. Save it as `quickstart.py` and run `python quickstart.py`:

```python
from persistedqueue import MessageBus


def main():
    bus = MessageBus(":memory:")
    try:
        queue = bus.create_queue("jobs")
        posted = queue.post(b"Hello, PersistedQueue!")

        claimed = queue.claim("worker-1")

        if claimed is not None:
            assert claimed == posted
            queue.complete("worker-1", claimed)
            print("Message processed successfully")
        else:
            print("[WARNING] No message available after posting")
    finally:
        bus.close()


if __name__ == "__main__":
    main()
```

Expected output:

```text
Message processed successfully
```

**Important:** `:memory:` is convenient for a smoke test but is **not durable across process restarts**. For a persisted queue, pass a filesystem database path to `MessageBus`, for example `MessageBus("jobs.sqlite3")`. Ensure that your application closes the bus when finished.

### What just happened?

1. `MessageBus` opened an SQLite database.
2. `create_queue("jobs")` created a named queue.
3. `post(...)` submitted a binary payload.
4. `claim("worker-1")` claimed work for a worker identifier.
5. `complete(...)` marked that claimed work complete.
6. `close()` released the bus resources.

The example is deliberately synchronous and minimal. Real applications need to decide what to do when no message is available and how to handle failures during processing.

## Persistence across restarts

The Quick Start uses `:memory:` to avoid creating a file. To retain messages after the bus closes, use a **file-backed SQLite database** instead. This example opens the database twice and claims the message using a new `MessageBus` instance.

Save as `example_02_persistence.py`:

```python
from pathlib import Path
from tempfile import TemporaryDirectory

from persistedqueue import MessageBus


def main():
    with TemporaryDirectory() as directory:
        database = str(Path(directory) / "jobs.sqlite3")

        # First session: post work and close without claiming it.
        bus = MessageBus(database)
        try:
            queue = bus.create_queue("jobs")
            posted = queue.post(b"This message survives reopening")
        finally:
            bus.close()

        # Second session: reopen the same file and recover the work.
        bus = MessageBus(database)
        try:
            queue = bus.get_queue("jobs")
            claimed = queue.claim("worker-1")
            if claimed is None:
                raise RuntimeError("No persisted message available")
            assert claimed == posted
            queue.complete("worker-1", claimed)
            print("Persisted message recovered successfully")
        finally:
            bus.close()


if __name__ == "__main__":
    main()
```

Expected output:

```text
Persisted message recovered successfully
```

The temporary directory makes this example repeatable without leaving database files behind. In a real application, choose a durable database path and manage its lifecycle explicitly. This demonstrates persistence across **bus instances**, not a simulated machine failure or an independent-process crash-recovery test.

## Consumer Validation

PersistedQueue's documentation examples are independently validated
against the published PyPI distribution.

Validation is performed in the
[`persistedqueue_test`](https://github.com/katedra-software/persistedqueue_test)
repository, using a separate Python environment without relying on
the PersistedQueue development source tree.

### Validated Examples

The following examples have been successfully executed against
**PersistedQueue 0.1.0** using **Python 3.12**:

- **[Example 01: Quick Start](https://github.com/katedra-software/persistedqueue_test/blob/main/examples/example_01_quickstart.py)**
  - Demonstrates message posting, claiming, and completion.
  - Validates basic `MessageBus` and `Queue` operations.
  - Uses an in-memory SQLite database.

- **[Example 02: Persistence](https://github.com/katedra-software/persistedqueue_test/blob/main/examples/example_02_persistence.py)**
  - Demonstrates SQLite-backed message persistence.
  - Verifies message survival across database closure and reopening.
  - Validates queue retrieval and message completion after reopening.

### Validation Philosophy

Every executable example included in this README should:

1. Have a corresponding implementation in `persistedqueue_test`.
2. Be executed against the published PersistedQueue distribution.
3. Produce the documented results.
4. Be revalidated when the library or its documentation changes.

This approach helps ensure that the documentation remains accurate,
practical, and independently verifiable.

## How it works

PersistedQueue coordinates **named queues** through a **message bus** backed by SQLite:

- **Message bus:** Entry point for opening the database and accessing queues.
- **Queue:** A named channel for posting, claiming, and completing messages.
- **Message:** A unit of work with a bytes payload and an identity.
- **Worker identifier:** Identifies the claimant so ownership can be enforced.
- **Retries and dead messages:** Support handling unsuccessful processing and bounded retry attempts.
- **Claim expiration and recovery:** Support reclaiming abandoned work.
- **Transactions:** Allow related queue operations to commit or roll back together.

The implementation and test suite cover FIFO behavior, persistence across restarts, ownership, retry limits, recovery, and transaction behavior. See the design documentation for the exact semantics and constraints rather than assuming this is a distributed task queue.

### What it is not

PersistedQueue is **not**:

- A distributed system.
- A task scheduler or workflow engine.
- A drop-in replacement for RabbitMQ, Kafka, Celery, or Redis.

It is intended for **independent components running on a single computer**. Choose a distributed messaging system if you need cross-host coordination or its associated operational guarantees.

## Reference application: Duplicate Finder

The repository includes a substantial reference application, **Duplicate Finder**, demonstrating multiple cooperating workers built around PersistedQueue. Rather than reproducing its implementation here, this README points to the runnable application and its own documentation. Start with the [example README](examples/duplicate_finder/README.md) for setup and usage; use the design document when you want to understand its architecture.

- [Duplicate Finder README](examples/duplicate_finder/README.md)
- [Duplicate Finder design](examples/duplicate_finder/DESIGN.md)
- [Example source code](examples/duplicate_finder/)
- [Example tests](examples/duplicate_finder_tests/)

The example has its **own dependencies**, including `blake3`. Those dependencies are **not** required to install the PersistedQueue library.

## Documentation

- [Build and validation guide](docs/en/BUILD-AND-VALIDATION.md): Building wheels and source distributions, checking metadata, and testing an installed package.
- [Design document v2.2](docs/en/PersistedQueue%20Design%20Document-v22.md): Design and behavioral details.
- [Implementation plan](docs/en/PersistedQueue%20Implementation%20Plan-v21.md): Development milestones and implementation context.
- [Contributing guide](contributing.md): Development and contribution guidance.

For API behavior beyond these introductory examples, consult the design documents and the [library tests](tests/), which exercise posting, claiming, completion, failures, worker ownership, and transactions. The [independent consumer-validation repository](https://github.com/katedra-software/persistedqueue_test) keeps documentation examples executable against published releases.

## Testing

From a checkout with the project's development dependencies installed, run:

```console
python -m pytest tests -v
```

The five-phase core regression suite passed **96 tests** on Python **3.12.16** for the initial 0.1.0 release. The reference application has a separate test suite:

```console
python -m pytest examples/duplicate_finder_tests -v
```

See [Build and validation](docs/en/BUILD-AND-VALIDATION.md) for the complete distribution verification procedure.

## Reporting bugs and requesting features

Use [GitHub Issues](https://github.com/katedra-software/persisted-queue/issues).

For a **bug report**, please include:

- PersistedQueue version (`pip show persistedqueue`), Python version, and operating system.
- A minimal reproducible example, preferably using a temporary SQLite database.
- Expected behavior and actual behavior.
- Relevant traceback or error messages, with secrets and private data removed.

For a **feature request**, explain the use case, the limitation you encountered, and why it fits the project's deliberately small, single-machine scope.

Before opening an issue, check whether a similar report already exists.

## Contributing

Bug fixes, documentation improvements, tests, and carefully scoped enhancements are welcome. Please read [contributing.md](contributing.md) before opening a pull request.

If you're proposing a substantial behavioral change, open an issue first so the trade-offs can be discussed before implementation.

## Design philosophy

PersistedQueue favors:

- Simplicity over features.
- Readability over cleverness.
- Durability over maximum throughput.
- Explicit behavior over hidden magic.
- Composition over inheritance.

Every design decision should support these principles.

> The entire library should remain understandable by a single developer in a single evening. If reading the complete source requires more than a cup of coffee, we have failed. (Or perhaps you should pick a larger cup. ☕😜)

## License

Distributed under the [MIT License](LICENSE).

Copyright (c) 2026 JP JOFRE SOFTWARE DEVELOPMENT AND CONSULTING LLC.

## About

**PersistedQueue** is published by **[Katedra Software](https://github.com/katedra-software)**, the software brand of **JP JOFRE SOFTWARE DEVELOPMENT AND CONSULTING LLC**.

- [Source repository](https://github.com/katedra-software/persisted-queue)
- [PyPI package](https://pypi.org/project/persistedqueue/)
