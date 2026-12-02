# Duplicate Finder Pipeline Implementation Plan

## Purpose

Build an incremental duplicate-discovery system that scales to:

- 1,000,000 files
- 750 GB+
- continuously growing datasets

while minimizing SHA256 operations.

### Example Assumptions

To keep the implementation focused on PersistedQueue concepts,
the example intentionally adopts the following assumptions:

- A path uniquely identifies a file.
- Files do not change after they are discovered.
- A previously fingerprinted path is considered already known.

The implementation does not perform file change detection,
metadata signature validation, rename tracking, or content
reverification.

### Filesystem Assumptions

To keep the implementation focused on PersistedQueue usage, the
scanner accepts the result of:

    path.is_file()

without additional filesystem analysis.

The example does not attempt to detect or specially handle:

- symbolic links
- hard links
- junctions
- named pipes
- sockets
- device files

Real-world applications should determine whether such filesystem
objects should be processed, skipped, dereferenced, or handled by
specialized logic.

## Phase 1

### Project Bootstrap

Deliver:

- example project structure
- contracts
- serialization helpers
- queue bootstrap

Files:

```text
contracts.py
bootstrap.py
```

Contracts:

```python
ScanResult
FingerprintResult
HashRequest
```

#### Acceptance Tests

- test_contracts_round_trip()
- test_bootstrap_creates_database()
- test_bootstrap_creates_hash_queue()
- test_bootstrap_creates_duplicate_queue()

#### Definition of Done

- All acceptance tests pass.

---

## Phase 2

### File Discovery

Deliver:

- filesystem scanners
- root folder configuration

Output:

```python
ScanResult
```

Queue:

```text
PersistedQueue(path)
```

#### Acceptance Tests

- test_scanner_discovers_files()
- test_scanner_discovers_nested_files()
- test_scanner_posts_scan_requests()

#### Definition of Done

- All discovered files result in ScanResult messages.
- All acceptance tests pass.

---

## Phase 3

### Fingerprint Generation

Deliver:

- fingerprint workers
- fingerprint generation

Input:

```python
ScanResult
```

Output:

```python
FingerprintResult
```

Queue:

```text
PersistedQueue(path,fingerprint)
```

#### Acceptance Tests

- test_fingerprint_worker_claims_scan_request()
- test_fingerprint_worker_generates_fingerprint()
- test_fingerprint_worker_posts_result()
- test_fingerprint_worker_completes_scan_message()
- test_fingerprint_transaction_is_atomic()

#### Definition of Done

- Fingerprint generation and queue transition tests pass.

---

## Phase 4

### Fingerprint Collection

Deliver:

- fingerprint collector
- content_identification table

Responsibilities:

- persist fingerprints
- detect collisions

#### Acceptance Tests

- test_collector_inserts_fingerprint()
- test_first_occurrence_creates_no_hash_work()
- test_second_occurrence_creates_hash_work()
- test_third_occurrence_creates_hash_work_for_new_file_only()

#### Definition of Done

- Fingerprint collisions generate HashRequest messages.
- Unique files generate no hashing work.
- All unit tests are passed.

---

## Phase 5

### Hash Scheduling

Deliver:

- HashRequest generation
- collision-driven scheduling

Logic:

```sql
SELECT
    file_id,
    path
FROM content_identification
WHERE
    fingerprint = ?
    AND content_hash IS NULL;
```

#### Acceptance Tests

- test_hash_worker_updates_content_hash()
- test_hash_only_occurs_for_collision_candidates()
- test_hash_worker_completes_hash_request()

#### Definition of Done:

- Only collision candidates are scheduled for hashing
- All unit tests are passed.

---

## Phase 6

### Hash Updater

Deliver:

- SHA256 generation
- database updates

Input:

```python
HashRequest
```

Output:

```text
content_hash updated
```

#### Acceptance Tests

- test_duplicate_reporter_finds_duplicate_group()
- test_duplicate_reporter_ignores_unique_files()

#### Definition of Done:

- hashes persisted
- duplicate candidates verified

---

## Phase 7

### Duplicate Reporting

Deliver:

- reporting queries
- console output
- exports

Definition of Done:

- duplicate groups displayed

---

## Phase 8

### Failure Simulation

Deliver:

- worker crashes
- retries
- recovery testing

Definition of Done:

- no work loss
- retries observed
- stale-claim recovery verified

---

## Success Metrics

The implementation is complete when:

- fingerprints are generated for all files
- SHA256 is generated only when collisions occur
- duplicate groups are identified correctly
- queues survive crashes
- workers recover automatically
- duplicate reporting is reproducible
- PersistedQueue clearly demonstrates value as a durable work coordinator
