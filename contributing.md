# Contributing to PersistedQueue

First of all, thank you for considering contributing to PersistedQueue.

Whether you are fixing a typo, improving the documentation, reporting a bug, suggesting an enhancement, or contributing code, your time and effort are sincerely appreciated.

This document describes the conventions followed by the project. They are intended to keep the codebase simple, consistent, and enjoyable to maintain.

---

## Project Philosophy

PersistedQueue follows one fundamental principle:

> **As simple as possible, but no simpler.**

Every contribution should preserve this philosophy.

When multiple valid solutions exist, prefer the one that is:

* easier to understand
* easier to maintain
* easier to explain
* less surprising

The goal is not to build the most feature-rich messaging library.

The goal is to build the most understandable one.

---

## Communication

Be respectful.

Assume good intentions.

Discuss ideas rather than people.

Constructive disagreement is welcome; personal criticism is not.

A well-reasoned discussion almost always produces a better design.

---

## Repository Structure

```
README.md
CONTRIBUTING.md
LICENSE

docs/
    en/
    es/

persisted_queue/

tests/
```

The project documentation is organized by language.

Additional languages may be added in the future without affecting the source code.

---

## Language Policy

English is the official language of the project.

The following are always written in English:

* source code
* identifiers
* comments
* commit messages
* issue discussions
* pull requests
* design documents
* API documentation

Documentation in other languages is encouraged.

Translations exist to improve accessibility for developers whose primary language is not English.

When a discrepancy exists between the English documentation and a translation, the English documentation is considered authoritative.

---

## Documentation

Documentation is treated as part of the project, not as an afterthought.

Major documents are versioned.

For every major document there is exactly one canonical version named:

```txt
design-final.md
api-final.md
schema-final.md
```

When a significant change is made:

1. Archive the previous version using the next version number.
2. Update the corresponding `*-final.md`.

Example:

```txt
design-v01.md
design-v02.md
design-final.md
```

The `*-final.md` file always represents the current design.

---

## Code Style

Code should prioritize readability over cleverness.

Prefer explicit code over implicit behavior.

Avoid unnecessary abstractions.

If a feature requires a lengthy explanation, reconsider whether the design can be simplified instead.

The code should feel boring—in the best possible sense.

---

## Public APIs

Public APIs are part of the project's long-term contract.

Before introducing or modifying a public API, ask:

* Does it read naturally?
* Is it obvious to a first-time user?
* Is the name consistent with the project's vocabulary?
* Can it remain stable for years?

Changing public APIs should be considered carefully.

---

## Design First

Significant architectural changes should begin with the documentation.

Update the design before updating the implementation.

Code should implement the design—not redefine it.

If an implementation reveals that the design is flawed, update the design first.

---

## Pull Requests

Small, focused pull requests are preferred.

Each pull request should address one logical change.

Whenever practical:

* update the documentation
* update the tests
* explain the motivation behind the change

---

## Testing

Every bug that is fixed should, whenever practical, include a regression test.

Every new feature should include tests demonstrating the intended behavior.

Behavior is more important than implementation details.

---

## The Boring Rule

Whenever two implementations are possible, the more boring one wins.

Boring software is easier to understand.

Boring software is easier to debug.

Boring software survives longer.

---

## Final Thought

PersistedQueue is intentionally small.

Keeping it small requires discipline.

Every contribution should make the project easier to understand—not merely add another feature.

If, years from now, a developer can read the code in a single evening and confidently explain its architecture on a whiteboard, then we have succeeded.
