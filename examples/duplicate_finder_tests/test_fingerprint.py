"""Tests for the duplicate_finder fingerprint-team coordinator."""

from threading import Lock
import sqlite3
import time

import pytest

from duplicate_finder.bootstrap import bootstrap
from duplicate_finder.fingerprint import (
    DEFAULT_FINGERPRINT_TEAM_SIZE,
    fingerprint_queue,
)
from duplicate_finder.knowledge import Knowledge
from duplicate_finder.scanner import scan_folders


@pytest.fixture
def pipeline(tmp_path):
    knowledge = Knowledge(tmp_path / "knowledge.db")
    knowledge.initialize()
    bus, scan_queue, hash_queue = bootstrap(tmp_path / "queues.db")
    try:
        yield knowledge, scan_queue, hash_queue
    finally:
        bus.close()


def create_roots(tmp_path, count):
    roots = []
    for index in range(count):
        root = tmp_path / f"root-{index}"
        root.mkdir()
        (root / f"file-{index}.txt").write_bytes(f"distinct-{index}".encode())
        roots.append(root)
    return roots


def count_knowledge(knowledge):
    with sqlite3.connect(knowledge.database_path) as connection:
        return connection.execute("SELECT COUNT(*) FROM Files_information").fetchone()[0]


def test_default_team_size():
    assert DEFAULT_FINGERPRINT_TEAM_SIZE == 2


def test_empty_queue_returns_zero_counts(pipeline):
    knowledge, scan_queue, hash_queue = pipeline
    assert fingerprint_queue(scan_queue, hash_queue, knowledge) == [0, 0]


def test_single_file_from_real_scanner(tmp_path, pipeline):
    knowledge, scan_queue, hash_queue = pipeline
    roots = create_roots(tmp_path, 1)
    assert scan_folders(scan_queue, roots) == [1]

    counts = fingerprint_queue(scan_queue, hash_queue, knowledge)
    assert len(counts) == 2
    assert sum(counts) == 1
    assert count_knowledge(knowledge) == 1
    assert scan_queue.claim("test-reader") is None
    assert hash_queue.claim("test-reader") is None


def test_multiple_roots_create_unique_knowledge(tmp_path, pipeline):
    knowledge, scan_queue, hash_queue = pipeline
    roots = create_roots(tmp_path, 6)
    assert sum(scan_folders(scan_queue, roots)) == 6

    counts = fingerprint_queue(scan_queue, hash_queue, knowledge)
    assert len(counts) == DEFAULT_FINGERPRINT_TEAM_SIZE
    assert sum(counts) == 6
    assert count_knowledge(knowledge) == 6


def test_repeated_scans_do_not_duplicate_knowledge(tmp_path, pipeline):
    knowledge, scan_queue, hash_queue = pipeline
    roots = create_roots(tmp_path, 3)
    scan_folders(scan_queue, roots)
    scan_folders(scan_queue, roots)

    assert sum(fingerprint_queue(scan_queue, hash_queue, knowledge)) == 6
    assert count_knowledge(knowledge) == 3
    assert sum(fingerprint_queue(scan_queue, hash_queue, knowledge)) == 0


def test_small_file_duplicates_are_reported(tmp_path, pipeline):
    knowledge, scan_queue, hash_queue = pipeline
    roots = create_roots(tmp_path, 2)
    (roots[0] / "file-0.txt").write_bytes(b"identical")
    (roots[1] / "file-1.txt").write_bytes(b"identical")
    scan_folders(scan_queue, roots)

    assert sum(fingerprint_queue(scan_queue, hash_queue, knowledge)) == 2
    assert list(knowledge.get_duplicates().values()) == [
        sorted([str(roots[0] / "file-0.txt"), str(roots[1] / "file-1.txt")])
    ]
    assert hash_queue.claim("test-reader") is None


def test_custom_team_size(tmp_path, pipeline):
    knowledge, scan_queue, hash_queue = pipeline
    scan_folders(scan_queue, create_roots(tmp_path, 4))
    counts = fingerprint_queue(scan_queue, hash_queue, knowledge, team_size=3)
    assert len(counts) == 3
    assert sum(counts) == 4
    assert count_knowledge(knowledge) == 4


@pytest.mark.parametrize("team_size", [0, -1, 1.5, "2", None, True])
def test_invalid_team_size(pipeline, team_size):
    knowledge, scan_queue, hash_queue = pipeline
    with pytest.raises(ValueError, match="team_size"):
        fingerprint_queue(scan_queue, hash_queue, knowledge, team_size=team_size)


def test_worker_ids_and_concurrency_limit(monkeypatch):
    """Instrument the worker only to measure simultaneous coordinator calls."""
    from duplicate_finder import fingerprint

    lock = Lock()
    active = 0
    peak = 0
    seen_ids = []

    def measured_worker(scan_queue, hash_queue, knowledge, worker_id):
        nonlocal active, peak
        with lock:
            active += 1
            peak = max(peak, active)
            seen_ids.append(worker_id)
        time.sleep(0.04)
        with lock:
            active -= 1
        return 1

    monkeypatch.setattr(fingerprint, "fingerprint_worker", measured_worker)
    assert fingerprint.fingerprint_queue(None, None, None) == [1, 1]
    assert peak == 2
    assert set(seen_ids) == {"fingerprint-1", "fingerprint-2"}

    peak = 0
    seen_ids.clear()
    assert fingerprint.fingerprint_queue(None, None, None, team_size=3) == [1, 1, 1]
    assert peak == 3
    assert set(seen_ids) == {"fingerprint-1", "fingerprint-2", "fingerprint-3"}
