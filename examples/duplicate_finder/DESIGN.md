# Duplicate Finder Pipeline Design

## Purpose

The Duplicate Finder Pipeline identifies verified duplicate files
while minimizing expensive SHA256 operations.

The system is intended to operate continuously as collections grow.

## Design Philosophy

Knowledge and work are different things.

PersistedQueue coordinates work.

SQLite stores knowledge.

### Example Assumptions

The purpose of this project is to demonstrate the PersistedQueue
workflow rather than solve every aspect of file lifecycle
management.

For the lifetime of the example:

- A path uniquely identifies a file.
- Files are assumed to be immutable after discovery.
- Existing fingerprint data is considered valid for an existing
  path.

As a consequence, the system does not attempt to detect file
replacement, file modification, renames, or other filesystem
change events.

### Filesystem Assumptions

The scanner implementation treats objects identified by:

    path.is_file()

as processable files.

For the purposes of this example, no distinction is made between
regular files and filesystem-specific objects that may also be
reported as files by the underlying platform.

The design intentionally ignores concerns such as:

- symbolic links
- hard links
- junctions
- named pipes
- sockets
- device files

The objective is to demonstrate the PersistedQueue workflow rather
than provide a complete filesystem abstraction layer.

## High-Level Flow

```text
File
    ↓
Fingerprint
    ↓
Fingerprint Collision?
    ↓
Hash
    ↓
Duplicate
```

Only files that participate in fingerprint collisions
are hashed.

## Core Components

### File Scanners

Discover files from one or more root folders.

Output:

```python
ScanResult
```

Responsibility:

```text
File discovery only.
```

---

### Fingerprint Workers

Consume:

```python
ScanResult
```

Produce:

```python
FingerprintResult
```

Responsibility:

```text
Generate inexpensive content fingerprints.
```

---

### Fingerprint Collector

Consumes:

```python
FingerprintResult
```

Maintains:

```text
Fingerprint Index
```

Acts as the system's first stateful component.

Responsibilities:

- Persist fingerprints
- Detect fingerprint collisions
- Schedule hash work

---

### Hash Updater

Consumes:

```python
HashRequest
```

Responsibilities:

- Generate SHA256
- Update hash data
- Verify duplicate candidates

---

### Duplicate Reporter

Produces:

- reports
- summaries
- exports
- future user interfaces

The reporter performs no discovery work.

It only queries persisted results.

## Persisted Knowledge

### Fingerprint Database

```sql
CREATE TABLE content_identification
(
    path_id TEXT PRIMARY KEY,
    path TEXT NOT NULL,
    fingerprint BLOB NOT NULL,
    content_hash BLOB
);
```

Indexes:

```sql
CREATE INDEX idx_fingerprint_pathid
ON content_identification(
    fingerprint,
    path_id
);
```

```sql
CREATE INDEX idx_hash_pathid
ON content_identification(
    content_hash,
    path_id
);
```

### Meaning of content_hash

```text
NULL
```

means:

```text
No reason to hash this file yet.
```

Not:

```text
Hash failed.
Hash pending.
```

A file remains unhashed until a fingerprint collision makes hashing worthwhile.

## Collision Detection

When a fingerprint is first observed:

```text
Store knowledge.
Do nothing else.
```

When a second file arrives with the same fingerprint:

```text
Collision detected.
```

The collector schedules hash work.

Example query:

```sql
SELECT
    path_id,
    path
FROM content_identification
WHERE
    fingerprint = ?
    AND content_hash IS NULL;
```

Only returned files require hashing.

## Incremental Operation

A file may remain unhashed for years.

This is intentional.

Example:

```text
2024:
    movie_a.mkv

Fingerprint:
    FP-001

No collision.
No hash.
```

```text
2044:
    movie_b.mkv

Fingerprint:
    FP-001
```

Now:

```text
Hash movie_a
Hash movie_b
```

for the first time.

This minimizes system cost over the lifetime of the collection.

## Architecture Principle

Fingerprints are proactive.

Hashes are reactive.

The system hashes only when new information suggests hashing
is worth performing.
