"""Tests for duplicate_finder.scanner orchestration."""

from pathlib import Path
from threading import Lock
import pickle
import time

import pytest

from duplicate_finder.bootstrap import bootstrap
from duplicate_finder.scanner import DEFAULT_SCANNER_TEAM_SIZE, scan_folders


@pytest.fixture
def scan_queue(tmp_path):
    bus, queue, _ = bootstrap(tmp_path / "queues.db")
    try:
        yield queue
    finally:
        bus.close()


def make_roots(tmp_path, count):
    roots = []
    for index in range(count):
        root = tmp_path / f"root-{index}"
        root.mkdir()
        (root / f"file-{index}.txt").write_text(str(index))
        roots.append(root)
    return roots


def drain_paths(queue, count):
    paths = []
    for _ in range(count):
        message = queue.claim("test-reader")
        assert message is not None
        paths.append(Path(pickle.loads(message.payload).path))
        queue.complete("test-reader", message)
    assert queue.claim("test-reader") is None
    return paths


def test_default_team_size_is_two():
    assert DEFAULT_SCANNER_TEAM_SIZE == 2


def test_empty_folders_post_nothing(scan_queue):
    assert scan_folders(scan_queue, []) == []
    assert scan_queue.claim("test-reader") is None


def test_single_folder(scan_queue, tmp_path):
    roots = make_roots(tmp_path, 1)
    assert scan_folders(scan_queue, roots) == [1]
    assert drain_paths(scan_queue, 1) == [roots[0] / "file-0.txt"]


def test_multiple_folders_post_real_messages(scan_queue, tmp_path):
    roots = make_roots(tmp_path, 5)
    assert scan_folders(scan_queue, roots) == [1] * 5
    assert set(drain_paths(scan_queue, 5)) == {
        root / f"file-{i}.txt" for i, root in enumerate(roots)
    }


def test_repeated_scan_posts_again(scan_queue, tmp_path):
    roots = make_roots(tmp_path, 1)
    assert scan_folders(scan_queue, roots) == [1]
    assert scan_folders(scan_queue, roots) == [1]
    assert drain_paths(scan_queue, 2) == [roots[0] / "file-0.txt"] * 2


@pytest.mark.parametrize("team_size", [0, -1, 1.5, "2", None, True])
def test_invalid_team_size(scan_queue, team_size):
    with pytest.raises(ValueError, match="team_size"):
        scan_folders(scan_queue, [], team_size=team_size)


def test_custom_team_size(scan_queue, tmp_path):
    roots = make_roots(tmp_path, 3)
    assert scan_folders(scan_queue, roots, team_size=1) == [1, 1, 1]
    assert len(drain_paths(scan_queue, 3)) == 3


def test_worker_limit_and_result_order(monkeypatch):
    """Instrument the worker only to measure simultaneous tasks.

    Queue behavior is exercised separately by the integration tests above.
    """
    from duplicate_finder import scanner

    lock = Lock()
    active = 0
    peak = 0

    def measured_worker(root, queue, *, serialize):
        nonlocal active, peak
        with lock:
            active += 1
            peak = max(peak, active)
        time.sleep(0.025)
        with lock:
            active -= 1
        return int(root)

    monkeypatch.setattr(scanner, "scan_worker", measured_worker)
    assert scanner.scan_folders(None, list(range(6))) == list(range(6))
    assert peak == 2

    peak = 0
    assert scanner.scan_folders(None, list(range(6)), team_size=3) == list(range(6))
    assert peak == 3
