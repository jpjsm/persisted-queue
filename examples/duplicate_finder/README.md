# Duplicate Finder Pipeline

A reference application demonstrating how to build a scalable,
incremental duplicate-discovery system using PersistedQueue.

The project is inspired by the Mediatheka Fingerprint workflow.

## Problem Statement

Given:

- ~1,000,000 files
- ~750 GB of data
- approximately 10% duplicate content
- continuously growing collections
- multiple source locations

Determine which files are true duplicates while minimizing
expensive hashing operations.

## Guiding Principle

Fingerprints are inexpensive.

SHA256 is expensive.

Therefore:

1. Fingerprint everything.
2. Hash only fingerprint collisions.
3. Report verified duplicates.

Most files should never be hashed.

### Example Assumptions

This example is intended to demonstrate PersistedQueue rather than
provide a production-ready file cataloging system.

For the lifetime of the example:

- A path uniquely identifies a file.
- Files are assumed not to change after discovery.
- If a path has previously been fingerprinted, the fingerprint is
  considered valid.

Real-world systems may use additional mechanisms such as file
metadata signatures, filesystem change journals, or content
verification to detect file modifications. Those concerns are
intentionally omitted to keep the example focused on PersistedQueue.

### Filesystem Assumptions

This example treats objects returned by:

    path.is_file()

as regular files suitable for processing.

The implementation intentionally ignores filesystem-specific
edge cases such as:

- symbolic links
- hard links
- junctions
- named pipes
- sockets
- device files
- other filesystem objects that may appear file-like

These concerns are omitted to keep the example focused on
PersistedQueue concepts.

Production systems should explicitly evaluate and handle these
cases according to their platform requirements and data integrity
needs.

## Architecture

```text
Filesystem Scanners
        │
        ▼
PersistedQueue(path)
        │
        ▼
Fingerprint Workers
        │
        ▼
PersistedQueue(path,fingerprint)
        │
        ▼
Fingerprint Collector
        │
        ▼
PersistedQueue(hash)
        │
        ▼
Hash Updater

--------------------------------

Duplicate Reporter
        │
        ▼
Query Duplicate Database
```

## PersistedQueue's Purpose

PersistedQueue is not used as a database.

PersistedQueue coordinates work.

Specifically:

### path queue

Coordinates fingerprint generation.

### fingerprint queue

Coordinates fingerprint collection.

### hash queue

Coordinates expensive SHA256 work.

All persistent knowledge lives in SQLite tables.

## Application Contracts

### ScanResult

```python
ScanResult(path)
```

Represents a file requiring fingerprint generation.

### FingerprintResult

```python
FingerprintResult(
    path_id,
    path,
    fingerprint,
)
```

Represents a generated content fingerprint.

### HashRequest

```python
HashRequest(
    path_id,
    path,
)
```

Represents a file that requires SHA256 verification.

## Serialization

PersistedQueue transports bytes only.

Applications perform serialization through:

```python
to_payload(...)
```

and:

```python
from_payload(...)
```

## Why This Example Exists

The purpose of this project is to demonstrate how
PersistedQueue supports real-world, long-running,
pipeline-oriented workflows where:

- work must survive crashes
- retries are required
- ownership matters
- transaction boundaries matter
- expensive operations should occur only when needed
