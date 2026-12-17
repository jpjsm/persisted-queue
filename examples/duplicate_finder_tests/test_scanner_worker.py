"""Integration tests for the duplicate_finder scanner producer.

Uses real filesystem trees and real PersistedQueue storage (no queue mocks).
"""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import pickle

import pytest

from duplicate_finder.bootstrap import bootstrap
from duplicate_finder.scanner_worker import discover_files, scan_worker


def encode_scan(scan):
    return pickle.dumps(scan)


def claim_paths(queue, expected_count, worker="scanner-test"):
    paths = []
    for _ in range(expected_count):
        message = queue.claim(worker)
        assert message is not None, "Expected another persisted scan message"
        scan = pickle.loads(message.payload)
        paths.append(Path(scan.path))
        queue.complete(worker, message)
    assert queue.claim(worker) is None
    return paths


@pytest.fixture
def queue_db(tmp_path):
    database = tmp_path / "queues.db"
    bus, scan_queue, _ = bootstrap(database)
    try:
        yield database, scan_queue
    finally:
        bus.close()


def test_discovers_nested_files(tmp_path):
    root = tmp_path / "root"
    nested = root / "nested"
    nested.mkdir(parents=True)
    (root / "a.txt").write_text("a")
    (nested / "b.txt").write_text("b")

    assert set(discover_files(root)) == {root / "a.txt", nested / "b.txt"}


def test_empty_directory_posts_nothing(tmp_path, queue_db):
    _, queue = queue_db
    root = tmp_path / "empty"
    root.mkdir()

    assert scan_worker(root, queue, serialize=encode_scan) == 0
    assert queue.claim("scanner-test") is None


def test_posts_one_message_per_file(tmp_path, queue_db):
    _, queue = queue_db
    root = tmp_path / "files"
    (root / "sub").mkdir(parents=True)
    (root / "a.txt").write_text("a")
    (root / "sub" / "b.txt").write_text("b")

    assert scan_worker(root, queue, serialize=encode_scan) == 2
    assert set(claim_paths(queue, 2)) == {root / "a.txt", root / "sub" / "b.txt"}


def test_repeated_scan_produces_repeated_messages(tmp_path, queue_db):
    _, queue = queue_db
    root = tmp_path / "files"
    root.mkdir()
    file_path = root / "a.txt"
    file_path.write_text("a")

    assert scan_worker(root, queue, serialize=encode_scan) == 1
    assert scan_worker(root, queue, serialize=encode_scan) == 1
    assert claim_paths(queue, 2) == [file_path, file_path]


def test_messages_survive_bus_reopen(tmp_path):
    root = tmp_path / "files"
    root.mkdir()
    file_path = root / "a.txt"
    file_path.write_text("a")
    database = tmp_path / "queues.db"

    bus, queue, _ = bootstrap(database)
    try:
        assert scan_worker(root, queue, serialize=encode_scan) == 1
    finally:
        bus.close()

    bus, queue, _ = bootstrap(database)
    try:
        assert claim_paths(queue, 1) == [file_path]
    finally:
        bus.close()


def test_concurrent_independent_roots(tmp_path, queue_db):
    _, queue = queue_db
    roots = [tmp_path / f"root-{i}" for i in range(3)]
    expected = set()
    for root in roots:
        root.mkdir()
        for index in range(4):
            file_path = root / f"file-{index}.txt"
            file_path.write_text(f"{root.name}:{index}")
            expected.add(file_path)

    with ThreadPoolExecutor(max_workers=3) as executor:
        counts = list(executor.map(
            lambda root: scan_worker(root, queue, serialize=encode_scan), roots
        ))

    assert counts == [4, 4, 4]
    assert set(claim_paths(queue, 12)) == expected


def test_missing_root_raises(tmp_path, queue_db):
    _, queue = queue_db
    with pytest.raises(NotADirectoryError):
        scan_worker(tmp_path / "missing", queue, serialize=encode_scan)
    assert queue.claim("scanner-test") is None
