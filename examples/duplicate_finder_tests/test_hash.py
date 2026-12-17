"""Tests for duplicate_finder full-hash team orchestration."""

from threading import Lock
import sqlite3
import time

import pytest

from duplicate_finder.bootstrap import bootstrap
from duplicate_finder.fingerprint import fingerprint_queue
from duplicate_finder.hash import DEFAULT_HASH_TEAM_SIZE, hash_queue_items
from duplicate_finder.knowledge import Knowledge
from duplicate_finder.scanner import scan_folders
from duplicate_finder.utilities import FULL_HASH_THRESHOLD


@pytest.fixture
def pipeline(tmp_path):
    knowledge = Knowledge(tmp_path / "knowledge.db")
    knowledge.initialize()
    bus, scan_queue, hash_queue = bootstrap(tmp_path / "queues.db")
    try:
        yield knowledge, scan_queue, hash_queue
    finally:
        bus.close()


def create_large_roots(tmp_path, count, content=None):
    roots = []
    for index in range(count):
        root = tmp_path / f"root-{index}"
        root.mkdir()
        path = root / f"file-{index}.bin"
        path.write_bytes(
            content
            if content is not None
            else bytes([index + 1]) * (FULL_HASH_THRESHOLD + 1)
        )
        roots.append(root)
    return roots


def count_hashed(knowledge):
    with sqlite3.connect(knowledge.database_path) as connection:
        return connection.execute(
            "SELECT COUNT(*) FROM Files_information WHERE File_ContentHash IS NOT NULL"
        ).fetchone()[0]


def test_default_team_size():
    assert DEFAULT_HASH_TEAM_SIZE == 2


def test_empty_hash_queue(pipeline):
    knowledge, _, hash_queue = pipeline
    assert hash_queue_items(hash_queue, knowledge) == [0, 0]


def test_full_pipeline_large_duplicates(tmp_path, pipeline):
    knowledge, scan_queue, hash_queue = pipeline
    roots = create_large_roots(tmp_path, 2, content=b"z" * (FULL_HASH_THRESHOLD + 1))

    assert sum(scan_folders(scan_queue, roots)) == 2
    assert sum(fingerprint_queue(scan_queue, hash_queue, knowledge)) == 2
    assert knowledge.get_duplicates() == {}

    counts = hash_queue_items(hash_queue, knowledge)
    assert len(counts) == 2
    assert sum(counts) == 2
    assert count_hashed(knowledge) == 2
    expected_paths = sorted(str(root / f"file-{i}.bin") for i, root in enumerate(roots))
    assert list(knowledge.get_duplicates().values()) == [expected_paths]
    assert hash_queue.claim("test-reader") is None


def test_different_large_files_not_reported_as_duplicates(tmp_path, pipeline):
    knowledge, scan_queue, hash_queue = pipeline
    roots = create_large_roots(tmp_path, 3)
    scan_folders(scan_queue, roots)
    assert sum(fingerprint_queue(scan_queue, hash_queue, knowledge)) == 3
    assert sum(hash_queue_items(hash_queue, knowledge)) == 0
    assert count_hashed(knowledge) == 0
    assert knowledge.get_duplicates() == {}


def test_custom_team_size(tmp_path, pipeline):
    knowledge, scan_queue, hash_queue = pipeline

    roots = create_large_roots(
        tmp_path,
        4,
        content=b"x" * (FULL_HASH_THRESHOLD + 1),
    )

    scan_folders(scan_queue, roots)

    assert sum(fingerprint_queue(scan_queue, hash_queue, knowledge)) == 4

    counts = hash_queue_items(
        hash_queue,
        knowledge,
        team_size=3,
    )

    assert len(counts) == 3

    # Hash requests are intentionally NOT deduplicated.
    #
    # When a new file joins an existing fingerprint collision group,
    # the fingerprint worker may enqueue previously discovered files
    # whose full hashes are still NULL.
    #
    # Consequently, four unique files can generate more than four
    # hash requests (nine in our original test run).
    #
    # This example demonstrates PersistedQueue and idempotent workers,
    # not optimized duplicate detection.
    #
    # Verify that at least four messages were processed, while the
    # knowledge database confirms exactly four unique hashed files.

    assert sum(counts) >= 4
    assert count_hashed(knowledge) == 4

    duplicates = knowledge.get_duplicates()

    assert len(duplicates) == 1
    assert len(next(iter(duplicates.values()))) == 4

    assert hash_queue.claim("test-reader") is None


def test_second_hash_pass_is_empty(tmp_path, pipeline):
    knowledge, scan_queue, hash_queue = pipeline
    roots = create_large_roots(tmp_path, 2, content=b"a" * (FULL_HASH_THRESHOLD + 1))
    scan_folders(scan_queue, roots)
    fingerprint_queue(scan_queue, hash_queue, knowledge)
    assert sum(hash_queue_items(hash_queue, knowledge)) == 2
    assert hash_queue_items(hash_queue, knowledge) == [0, 0]


@pytest.mark.parametrize("team_size", [0, -1, 1.5, "2", None, True])
def test_invalid_team_size(pipeline, team_size):
    knowledge, _, hash_queue = pipeline
    with pytest.raises(ValueError, match="team_size"):
        hash_queue_items(hash_queue, knowledge, team_size=team_size)


def test_worker_ids_and_concurrency_limit(monkeypatch):
    """Verify worker identifiers and actual concurrent execution."""

    from threading import Barrier
    from duplicate_finder import hash as hash_module

    def run_team(team_size):
        barrier = Barrier(team_size)
        seen_ids = []
        lock = Lock()

        def measured_worker(queue, knowledge, worker_id):
            with lock:
                seen_ids.append(worker_id)

            # Every worker must reach this point before
            # any worker can complete.
            barrier.wait(timeout=10)

            return 1

        monkeypatch.setattr(
            hash_module,
            "hash_worker",
            measured_worker,
        )

        counts = hash_module.hash_queue_items(
            None,
            None,
            team_size=team_size,
        )

        assert counts == [1] * team_size

        assert set(seen_ids) == {f"hash-{index + 1}" for index in range(team_size)}

    run_team(2)
    run_team(3)
