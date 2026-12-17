# Duplicate Finder: a PersistedQueue example

> **This is a demonstration of `PersistedQueue`, not a production file-deduplication tool.**
>
> File discovery, fingerprinting, and hashing provide a familiar workload for showing how independent workers exchange durable messages through persistent queues.

## The idea

A worker discovers work and posts a message to a queue. Another worker claims that message, performs its task, and may post new work to another queue:

```text
Filesystem roots
      |
      v
Scanner workers (producers)
      |
      v
[ scan queue: pickled ScanResult(path) ]
      |
      v
Fingerprint workers (consumers + producers)
      |                         |
      |                         +--> SQLite knowledge database
      v
[ hash queue: pickled HashRequest(file_id) ]
      |
      v
Full-hash workers (consumers)
      |
      +----------------------------> SQLite knowledge database

CLI stats command ----------------> SQLite knowledge database (read only)
```

**The queues store work; the knowledge database stores results.** The example uses two named queues (`scan` and `hash`) managed by a `MessageBus`. The SQLite knowledge database is separate from the bus's own persistence storage.

## What PersistedQueue demonstrates here

- **Multiple producers:** scanner tasks traverse independent filesystem roots and post serialized paths to the same queue.
- **Multiple consumers:** a team of fingerprint workers claims messages from `scan`; a team of hash workers claims messages from `hash`.
- **Durable messages:** posted work survives closing and reopening the message bus.
- **Explicit acknowledgment:** a worker completes a message after successful processing, or marks it failed when processing raises an exception.
- **Independent stages:** scanners do not need to know how fingerprints are calculated; hash workers receive only file IDs and retrieve paths from knowledge.
- **Idempotent application behavior:** scanning a folder again creates new scan messages but does not create duplicate knowledge records. Repeated identical full-hash updates are safe.

`PersistedQueue` does **not** automatically deduplicate application messages. Several hash requests for the same file may be queued as a fingerprint collision group grows. That is intentional in this example: the lesson is durable work coordination and idempotent consumers, not optimized hash scheduling.

## Quick start

Requirements: a Python environment with this repository and its project dependencies installed (including `PersistedQueue`, BLAKE3, and Base94). The example package `duplicate_finder` must be importable. Run the commands below from the repository root in **Windows CMD** using the same environment as the tests.

### 1. Initialize a fresh demonstration

```cmd
python -m duplicate_finder.cli init
```

`init` **deletes and recreates** the dedicated `.duplicate_finder` state directory in the current working directory. It initializes the knowledge database and the two queues. **Stop all demo workers before running it.** Do not point `--state-dir` at a directory containing unrelated data.

### 2. Run the pipeline

```cmd
python -m duplicate_finder.cli run C:\Photos D:\Archive
```

Pass one or more filesystem roots. Each root is scanned recursively. The command prints counts of discovered scan messages, completed fingerprint messages, and completed hash messages. **Hash-message counts may exceed the number of unique hashed files** because repeated hash requests are allowed.

You can run the command again, with the same or different folders:

```cmd
python -m duplicate_finder.cli run C:\Photos
```

Repeated scans post messages again, but previously known file IDs are not inserted or fingerprinted again. The database accumulates knowledge across runs until the next `init`.

### 3. View the results

```cmd
python -m duplicate_finder.cli stats
```

The report shows:

- **Unique files:** number of known file IDs.
- **Duplicate groups:** groups with at least two files sharing a non-NULL full-content hash.
- **Files in duplicate groups:** total files in those groups, **including the first file** of each group.
- **Group members:** file paths listed under each confirmed duplicate group.

To keep demo data elsewhere, pass `--state-dir` **before** the subcommand, consistently for all three commands:

```cmd
python -m duplicate_finder.cli --state-dir C:\Temp\pq-demo init
python -m duplicate_finder.cli --state-dir C:\Temp\pq-demo run C:\Photos
python -m duplicate_finder.cli --state-dir C:\Temp\pq-demo stats
```

If `python -m duplicate_finder.cli` cannot locate the package, install the project in your development environment or configure the example's package directory on `PYTHONPATH`. The test suite's import configuration may differ from direct module execution.

## How the stages work

### Scanner team

`scanner.py` coordinates scanner tasks; `scanner_worker.py` processes one root. By default, up to **two** scanners run at once (`DEFAULT_SCANNER_TEAM_SIZE = 2`), limited further by the number of roots. Each file produces a pickled `ScanResult(path)` in the `scan` queue. Scanners do not consult knowledge and do not attempt to remove repeated paths.

### Fingerprint team

`fingerprint.py` coordinates fingerprint workers (default team size **two**). Each worker claims a scan message, derives a path-based `file_id`, skips IDs already in knowledge, and otherwise calculates and records a fingerprint. If a fingerprint collision appears, it processes the members without content hashes:

- For sufficiently small files, the fingerprint is already the full-content BLAKE3 hash and can be copied into `File_ContentHash`.
- For larger files, the worker posts a pickled `HashRequest(file_id)` to the `hash` queue. The first file in a collision group must also be handled.

On success the scan message is completed; on processing error it is failed.

### Full-hash team

`hash.py` coordinates hash workers (default team size **two**). A worker claims a `HashRequest`, looks up its path in knowledge, calculates the full BLAKE3 content hash, updates the corresponding row, and completes the message. It produces no further queue messages.

### Knowledge and reporting

`knowledge.py` owns the example's separate SQLite database and operations. `File_id` is the primary key; `File_ContentHash` stays NULL until a fingerprint collision warrants confirmation. `stats.py` only reads and summarizes knowledge. A matching fingerprint alone is **not** a reported duplicate group: at least two matching non-NULL content hashes are required.

## Batch execution and scope

The current CLI runs **three finite stages in order**:

1. Finish scanning (scanner workers can run concurrently).
2. Drain the scan queue (fingerprint workers can run concurrently).
3. Drain the hash queue (full-hash workers can run concurrently).

Thus, **workers within each stage are concurrent, but the three stages are not currently running simultaneously** in the CLI. The persistent queues still separate their responsibilities and survive reopening. A continuously running, overlapping pipeline would require coordinated shutdown and handling for temporarily empty queues; this demo does not implement that orchestration.

Other deliberate boundaries:

- Files are assumed **immutable** for the demonstration. No file-stat signatures, change tracking, rename handling, or deletion handling.
- Paths identify files for the lifetime of the demo; rescanning an already known ID does not update its record.
- This is **not** a file cleanup tool: it never deletes, moves, or rewrites discovered files.
- The knowledge database commit and posting a follow-up hash request are **not one atomic transaction**. A crash between them can leave an unscheduled hash request. Queue durability should not be confused with end-to-end crash-atomic workflow recovery.
- Pickle is used for messages created and consumed by this trusted local example. **Do not unpickle data from untrusted producers.**
- The `init` command is destructive for the selected demo state directory. Use a dedicated location.

## Explore the code and tests

| Area | Implementation | Tests |
| --- | --- | --- |
| Bus and queues | `bootstrap.py` | `test_bootstrap.py` |
| Scanner workers and team | `scanner_worker.py`, `scanner.py` | `test_scanner_worker.py`, `test_scanner.py` |
| Fingerprint workers and team | `fingerprint_worker.py`, `fingerprint.py` | `test_fingerprint_worker.py`, `test_fingerprint.py` |
| Full-hash workers and team | `hash_worker.py`, `hash.py` | `test_hash_worker.py`, `test_hash.py` |
| Knowledge | `knowledge.py` | `test_knowledge.py` |
| Reporting | `stats.py` | `test_stats.py` |
| CLI and end-to-end run | `cli.py` | `test_cli.py` |

From the repository root:

```cmd
pytest examples\duplicate_finder_tests -v
```

The integration tests use temporary directories, real SQLite databases, and real `PersistedQueue` instances. They demonstrate message persistence across bus reopening, concurrent workers, repeated scans, collision handling, and complete reporting. In the verified development run, **101 tests passed**; use the current test output as the authority for your checkout.

## Takeaway

The duplicate finder is only the workload. The reusable pattern is:

**worker → persistent queue → worker → persistent queue → worker**

Each worker handles one responsibility, messages carry just enough information for the next stage, and `PersistedQueue` keeps work separate from application knowledge.

**END OF EXAMPLE.**
