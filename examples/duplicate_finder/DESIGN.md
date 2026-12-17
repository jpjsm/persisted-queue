# Duplicate Finder: Architecture and Design

## Purpose

The Duplicate Finder is a **reference example of `PersistedQueue`**, not a production-grade file deduplication system.

It illustrates a reusable pattern:

**producer workers -> persistent queue -> consumer/producer workers -> persistent queue -> consumer workers**

A simple duplicate-file workflow gives each stage useful work to perform. The focus is on durable message exchange, independent responsibilities, concurrent workers within each stage, and idempotent application behavior.

For commands and setup instructions, see [README.md](README.md).

## Architecture

```text
Filesystem roots
      |
      v
Scanner workers
      |
      | ScanResult(path), serialized with pickle
      v
[ PersistedQueue: scan ]
      |
      v
Fingerprint workers ----------------> Knowledge (SQLite)
      |
      | HashRequest(file_id), serialized with pickle
      v
[ PersistedQueue: hash ]
      |
      v
Full-hash workers ------------------> Knowledge (SQLite)

CLI stats --------------------------> Knowledge (read-only queries)
```

There are **two persistent queues**, **three processing stages**, and **one separate knowledge database**.

### Work versus knowledge

- **Work** is represented by messages in queues. `MessageBus` and `Queue` own queue persistence, claims, completion, and failure handling.
- **Knowledge** is represented by file records in an application-owned SQLite database. `Knowledge` owns its schema and database operations.
- **Workers** connect the two without depending on queue-storage internals.

Queue persistence and knowledge persistence are separate concerns. A queue message is not itself a database record of a discovered file.

## Components and responsibilities

### Bootstrap (`bootstrap.py`)

`bootstrap()` opens a `MessageBus` and ensures the named `scan` and `hash` queues exist. It returns the bus and queue objects; its caller owns the bus lifecycle and closes it after use.

`bootstrap.py` does **not** create or modify the knowledge schema and does not directly manipulate queue storage files.

### Scanner workers (`scanner_worker.py`, `scanner.py`)

Each scanner processes one filesystem root recursively and posts a pickled `ScanResult(path)` for each discovered file.

Scanners do not consult the knowledge database, calculate fingerprints, or suppress repeated paths. Scanning the same folder twice intentionally posts new messages.

`scanner.py` coordinates the scanner team using `ThreadPoolExecutor`. Its default team size is **2**, and the actual number of concurrent scanner tasks is limited by `min(len(roots), team_size)`.

### Fingerprint workers (`fingerprint_worker.py`, `fingerprint.py`)

Each fingerprint worker:

1. Claims a `ScanResult` from the `scan` queue.
2. Derives a path-based `file_id`.
3. Skips processing if that ID is already known.
4. Otherwise calculates a fingerprint and records the file.
5. If the new record causes or extends a fingerprint collision, handles group members that still lack a content hash.
6. Completes the scan message on success, or fails it on an exception.

For files at or below `FULL_HASH_THRESHOLD`, the fingerprint is the full-content BLAKE3 hash. When such a file belongs to a collision group, its fingerprint can be stored directly as `File_ContentHash`.

For larger files, the worker posts a pickled `HashRequest(file_id)` to the `hash` queue. **The first file in a fingerprint collision group must be included**, even though its original insertion produced no hash work.

`fingerprint.py` coordinates a team of **2 workers by default**.

### Full-hash workers (`hash_worker.py`, `hash.py`)

Each full-hash worker:

1. Claims a `HashRequest(file_id)` from the `hash` queue.
2. Retrieves the file path from knowledge.
3. Calculates the full BLAKE3 content hash.
4. Stores the hash through `Knowledge.set_content_hash()`.
5. Completes or fails the claimed message.

A hash request contains **only the file ID**. The database, not the queue message, owns the file path. The hash worker produces no further messages.

`hash.py` coordinates a team of **2 workers by default**.

### Knowledge (`knowledge.py`)

Knowledge is stored in a separate SQLite database, configured with WAL mode. Each database operation uses a connection that is closed after use. Insertion and collision detection are coordinated using a SQLite write transaction.

The table is:

```sql
CREATE TABLE IF NOT EXISTS Files_information
(
    File_id TEXT PRIMARY KEY,
    File_path TEXT NOT NULL,
    File_Fingerprint TEXT NOT NULL,
    File_ContentHash TEXT
);
```

Indexes support lookup by fingerprint and content hash.

- `File_id` is a Base94-encoded BLAKE2b-16 digest of the path string.
- `File_path` is the stored path.
- `File_Fingerprint` is a Base94-encoded BLAKE3 fingerprint.
- `File_ContentHash` is NULL until a fingerprint collision warrants confirmation.

File records are **insert-only**: `INSERT OR IGNORE` prevents a repeated file ID from creating or replacing knowledge. Full-content hashes are **write-once**: identical repeated writes are harmless, while conflicting values are rejected.

For large files, fingerprints include file size and sampled content; a fingerprint match is a *candidate collision*, not proof of identical full contents. For small files, the fingerprint already covers the entire content.

### Statistics (`stats.py`)

Reporting reads knowledge without posting work. It exposes:

- **Unique files:** number of known file IDs.
- **Duplicate groups:** number of groups with at least two files sharing a non-NULL `File_ContentHash`.
- **Files in duplicate groups:** total number of members of those groups, including the first member of each group.
- **Duplicate details:** the file paths in each confirmed group.

Matching fingerprints alone are not reported as confirmed duplicate groups.

### CLI (`cli.py`)

The CLI offers three commands:

- `init`: clears the selected **dedicated demo state directory** and recreates queue and knowledge infrastructure. This is destructive and requires stopped workers.
- `run <folders...>`: scans the requested roots, processes the scan queue, then processes the hash queue. It preserves existing knowledge and can be run repeatedly.
- `stats`: reports known files and confirmed duplicate groups.

The default state directory is `.duplicate_finder`; `--state-dir` can select a different dedicated location.

## Execution model

The current CLI is deliberately **batch-oriented**:

1. Scanner tasks run concurrently until all requested roots are scanned.
2. Fingerprint workers concurrently drain currently claimable scan messages.
3. Full-hash workers concurrently drain currently claimable hash messages.
4. The CLI exits; `stats` can be run separately.

**The three stages do not overlap in time in the current CLI.** This distinction matters: an empty queue is not a valid shutdown signal if upstream producers may still post more messages. A continuously overlapping pipeline would need coordinated completion and shutdown; that is not implemented here.

Within each stage, `ThreadPoolExecutor` supplies worker concurrency. Queue claims distribute messages among workers, and successful processing is acknowledged explicitly.

## Idempotency and redundant work

The example intentionally does **not** deduplicate hash requests.

When another file joins a fingerprint collision group, multiple still-unhashed members may be scheduled again. Four unique files can therefore generate more than four hash messages. This is not a duplicate knowledge record: it is redundant *work* that idempotent consumers can safely process.

The distinction is tested explicitly:

- Completed-message counts measure queue work performed.
- `Knowledge.count_files()` measures unique known file records.
- Confirmed duplicate counts come from non-NULL full-content hashes.

This keeps the example focused on `PersistedQueue` rather than introducing pending-hash flags, scheduling indexes, or application-specific queue deduplication.

## Durability boundaries

`PersistedQueue` preserves posted messages across closing and reopening the bus, and supports explicit claim, complete, and fail operations. The tests exercise these behaviors against real persistence storage.

However, **a knowledge-database commit and a subsequent queue post are not one atomic transaction**. If a fingerprint worker commits a collision and crashes before posting its hash requests, some hash work can remain unscheduled. Because known file IDs are skipped on rescan, replaying that scan message alone does not repair the gap.

This example therefore demonstrates durable queues and idempotent processing, **not end-to-end crash-atomic workflow recovery**. A production system requiring that guarantee would need an explicit coordination mechanism.

## Deliberate assumptions and exclusions

To keep the demonstration small and understandable:

- Files are assumed **immutable** for the lifetime of the demonstration.
- A path-derived file ID is considered stable; file updates, replacements, renames, and deletions are not tracked.
- There are no file-stat signatures or filesystem change-monitoring features.
- Filesystem-specific object types, symbolic links, hard links, and junction behavior are not comprehensively modeled.
- Duplicate groups are reported, but files are **never** deleted, moved, or rewritten.
- Pickle is used only for trusted local messages; untrusted pickle payloads must not be deserialized.
- The demo does not attempt optimized deduplication scheduling or a continuously running pipeline.

These are scope decisions, not recommended defaults for every file-management application.

## Verification

The example's tests are under `examples/duplicate_finder_tests/`. They cover bootstrap, scanner teams, fingerprint teams, hash teams, knowledge, statistics, and the CLI.

Run from the repository root:

```cmd
pytest examples\duplicate_finder_tests -v
```

The reported completed development run had **101 passing tests**. Tests use temporary directories, real SQLite databases, and real `PersistedQueue` instances; targeted concurrency tests instrument workers to verify team behavior.

For the practical walkthrough, see [README.md](README.md).

## Design takeaway

**Worker -> queue -> worker -> queue -> worker.**

Keep messages small, give each worker one clear responsibility, let the queue own work persistence, and let the application own its knowledge.

**END OF EXAMPLE.**
