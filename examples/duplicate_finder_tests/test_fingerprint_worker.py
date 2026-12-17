"""Integration tests for the duplicate_finder fingerprint worker.

Uses real files, SQLite knowledge storage, and PersistedQueue instances.
"""

import pickle
import sqlite3

import pytest

from duplicate_finder.bootstrap import bootstrap
from duplicate_finder.contracts import HashRequest, ScanResult
from duplicate_finder.fingerprint_worker import fingerprint_worker
from duplicate_finder.knowledge import Knowledge
from duplicate_finder.utilities import FULL_HASH_THRESHOLD, get_file_id


@pytest.fixture
def pipeline(tmp_path):
    knowledge = Knowledge(tmp_path / "knowledge.db")
    knowledge.initialize()
    bus, scan_queue, hash_queue = bootstrap(tmp_path / "queues.db")
    try:
        yield knowledge, scan_queue, hash_queue
    finally:
        bus.close()


def post_scan(queue, path):
    queue.post(pickle.dumps(ScanResult(path=str(path))))


def get_record(knowledge, file_id):
    with sqlite3.connect(knowledge.database_path) as connection:
        return connection.execute(
            "SELECT File_path, File_Fingerprint, File_ContentHash "
            "FROM Files_information WHERE File_id = ?",
            (file_id,),
        ).fetchone()


def get_hash_requests(queue):
    requests = []
    while (message := queue.claim("hash-test-reader")) is not None:
        request = pickle.loads(message.payload)
        assert isinstance(request, HashRequest)
        requests.append(request)
        queue.complete("hash-test-reader", message)
    return requests


def test_empty_scan_queue(pipeline):
    knowledge, scan_queue, hash_queue = pipeline
    assert fingerprint_worker(scan_queue, hash_queue, knowledge, "fp-1") == 0
    assert get_hash_requests(hash_queue) == []


def test_new_file_is_recorded_without_hash_request(tmp_path, pipeline):
    knowledge, scan_queue, hash_queue = pipeline
    path = tmp_path / "one.txt"
    path.write_bytes(b"unique content")
    post_scan(scan_queue, path)

    assert fingerprint_worker(scan_queue, hash_queue, knowledge, "fp-1") == 1
    record = get_record(knowledge, get_file_id(str(path)))
    assert record is not None
    assert record[0] == str(path)
    assert record[1]
    assert record[2] is None
    assert get_hash_requests(hash_queue) == []


def test_repeated_scan_does_not_duplicate_knowledge(tmp_path, pipeline):
    knowledge, scan_queue, hash_queue = pipeline
    path = tmp_path / "repeat.txt"
    path.write_bytes(b"same file")
    post_scan(scan_queue, path)
    post_scan(scan_queue, path)

    assert fingerprint_worker(scan_queue, hash_queue, knowledge, "fp-1") == 2
    with sqlite3.connect(knowledge.database_path) as connection:
        count = connection.execute("SELECT COUNT(*) FROM Files_information").fetchone()[
            0
        ]
    assert count == 1
    assert get_hash_requests(hash_queue) == []


def test_distinct_small_files_do_not_collide(tmp_path, pipeline):
    knowledge, scan_queue, hash_queue = pipeline
    for name, content in (("a.txt", b"alpha"), ("b.txt", b"beta")):
        path = tmp_path / name
        path.write_bytes(content)
        post_scan(scan_queue, path)

    assert fingerprint_worker(scan_queue, hash_queue, knowledge, "fp-1") == 2
    assert knowledge.get_duplicates() == {}
    assert get_hash_requests(hash_queue) == []


def test_small_file_collision_populates_both_hashes(tmp_path, pipeline):
    knowledge, scan_queue, hash_queue = pipeline
    paths = [tmp_path / "a.txt", tmp_path / "b.txt"]
    for path in paths:
        path.write_bytes(b"identical small content")
        post_scan(scan_queue, path)

    assert fingerprint_worker(scan_queue, hash_queue, knowledge, "fp-1") == 2
    first = get_record(knowledge, get_file_id(str(paths[0])))
    second = get_record(knowledge, get_file_id(str(paths[1])))
    assert first[1] == second[1]
    assert first[2] == second[2] == first[1]
    assert knowledge.get_duplicates() == {first[2]: sorted(map(str, paths))}
    assert get_hash_requests(hash_queue) == []


def test_third_small_duplicate_is_added_without_hash_queue(tmp_path, pipeline):
    knowledge, scan_queue, hash_queue = pipeline
    paths = [tmp_path / f"copy-{i}.bin" for i in range(3)]
    for path in paths:
        path.write_bytes(b"three identical files")
        post_scan(scan_queue, path)

    assert fingerprint_worker(scan_queue, hash_queue, knowledge, "fp-1") == 3
    hashes = [get_record(knowledge, get_file_id(str(path)))[2] for path in paths]
    assert hashes[0] is not None
    assert len(set(hashes)) == 1
    assert len(next(iter(knowledge.get_duplicates().values()))) == 3
    assert get_hash_requests(hash_queue) == []


def test_large_collision_enqueues_both_file_ids(tmp_path, pipeline):
    knowledge, scan_queue, hash_queue = pipeline
    paths = [tmp_path / "large-a.bin", tmp_path / "large-b.bin"]
    content = b"z" * (FULL_HASH_THRESHOLD + 1)
    for path in paths:
        path.write_bytes(content)
        post_scan(scan_queue, path)

    assert fingerprint_worker(scan_queue, hash_queue, knowledge, "fp-1") == 2
    requests = get_hash_requests(hash_queue)
    assert len(requests) == 2
    assert {request.file_id for request in requests} == {
        get_file_id(str(path)) for path in paths
    }
    assert all(
        get_record(knowledge, get_file_id(str(path)))[2] is None for path in paths
    )
    assert knowledge.get_duplicates() == {}


def test_repeated_large_scan_does_not_enqueue_again(tmp_path, pipeline):
    knowledge, scan_queue, hash_queue = pipeline
    paths = [tmp_path / "a.bin", tmp_path / "b.bin"]
    for path in paths:
        path.write_bytes(b"q" * (FULL_HASH_THRESHOLD + 1))
        post_scan(scan_queue, path)

    assert fingerprint_worker(scan_queue, hash_queue, knowledge, "fp-1") == 2
    assert len(get_hash_requests(hash_queue)) == 2
    for path in paths:
        post_scan(scan_queue, path)
    assert fingerprint_worker(scan_queue, hash_queue, knowledge, "fp-1") == 2
    assert get_hash_requests(hash_queue) == []


def test_invalid_payload_fails_claimed_message(pipeline):
    knowledge, scan_queue, hash_queue = pipeline
    scan_queue.post(pickle.dumps("not a ScanResult"))
    with pytest.raises(TypeError, match="Expected ScanResult"):
        fingerprint_worker(scan_queue, hash_queue, knowledge, "fp-1")
    assert get_hash_requests(hash_queue) == []
