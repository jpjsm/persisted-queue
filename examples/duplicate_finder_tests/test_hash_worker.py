"""Integration tests for duplicate_finder full-hash workers.

Uses real files, SQLite knowledge storage, and PersistedQueue messages.
"""

import pickle
import sqlite3

import pytest

from duplicate_finder.bootstrap import bootstrap
from duplicate_finder.contracts import HashRequest
from duplicate_finder.hash_worker import hash_worker, process_hash
from duplicate_finder.knowledge import Knowledge
from duplicate_finder.utilities import file_fingerprint, full_file_hash, get_file_id


@pytest.fixture
def pipeline(tmp_path):
    knowledge = Knowledge(tmp_path / "knowledge.db")
    knowledge.initialize()
    bus, _, hash_queue = bootstrap(tmp_path / "queues.db")
    try:
        yield knowledge, hash_queue
    finally:
        bus.close()


def register(knowledge, path):
    file_id = get_file_id(str(path))
    knowledge.record_file(file_id, str(path), file_fingerprint(path))
    return file_id


def enqueue(queue, file_id):
    queue.post(pickle.dumps(HashRequest(file_id=file_id)))


def stored_hash(knowledge, file_id):
    with sqlite3.connect(knowledge.database_path) as connection:
        row = connection.execute(
            "SELECT File_ContentHash FROM Files_information WHERE File_id = ?",
            (file_id,),
        ).fetchone()
    return row[0] if row else None


def test_empty_hash_queue(pipeline):
    knowledge, queue = pipeline
    assert hash_worker(queue, knowledge, "hash-1") == 0


def test_hash_worker_updates_known_file(tmp_path, pipeline):
    knowledge, queue = pipeline
    path = tmp_path / "file.bin"
    path.write_bytes(b"content to hash")
    file_id = register(knowledge, path)
    enqueue(queue, file_id)

    assert hash_worker(queue, knowledge, "hash-1") == 1
    assert stored_hash(knowledge, file_id) == full_file_hash(path)
    assert queue.claim("test-reader") is None


def test_hash_worker_processes_multiple_requests(tmp_path, pipeline):
    knowledge, queue = pipeline
    ids = []
    for index in range(3):
        path = tmp_path / f"file-{index}.bin"
        path.write_bytes(f"content-{index}".encode())
        file_id = register(knowledge, path)
        ids.append((file_id, path))
        enqueue(queue, file_id)

    assert hash_worker(queue, knowledge, "hash-1") == 3
    for file_id, path in ids:
        assert stored_hash(knowledge, file_id) == full_file_hash(path)


def test_identical_files_receive_same_full_hash(tmp_path, pipeline):
    knowledge, queue = pipeline
    paths = [tmp_path / "a.bin", tmp_path / "b.bin"]
    ids = []
    for path in paths:
        path.write_bytes(b"identical content")
        ids.append(register(knowledge, path))
        enqueue(queue, ids[-1])

    assert hash_worker(queue, knowledge, "hash-1") == 2
    assert stored_hash(knowledge, ids[0]) == stored_hash(knowledge, ids[1])
    assert list(knowledge.get_duplicates().values()) == [sorted(map(str, paths))]


def test_repeated_hash_request_is_idempotent(tmp_path, pipeline):
    knowledge, queue = pipeline
    path = tmp_path / "file.bin"
    path.write_bytes(b"unchanged")
    file_id = register(knowledge, path)
    enqueue(queue, file_id)
    enqueue(queue, file_id)

    assert hash_worker(queue, knowledge, "hash-1") == 2
    assert stored_hash(knowledge, file_id) == full_file_hash(path)


def test_unknown_file_id_raises(pipeline):
    knowledge, queue = pipeline
    with pytest.raises(KeyError, match="Unknown file_id"):
        process_hash(HashRequest(file_id="missing"), knowledge)


def test_invalid_payload_fails_message(pipeline):
    knowledge, queue = pipeline
    queue.post(pickle.dumps("not a HashRequest"))
    with pytest.raises(TypeError, match="Expected HashRequest"):
        hash_worker(queue, knowledge, "hash-1")


def test_unknown_file_request_fails_message(pipeline):
    knowledge, queue = pipeline
    enqueue(queue, "missing")
    with pytest.raises(KeyError, match="Unknown file_id"):
        hash_worker(queue, knowledge, "hash-1")


def test_hash_request_survives_bus_reopen(tmp_path):
    knowledge = Knowledge(tmp_path / "knowledge.db")
    knowledge.initialize()
    path = tmp_path / "file.bin"
    path.write_bytes(b"persisted request")
    file_id = register(knowledge, path)
    database = tmp_path / "queues.db"

    bus, _, queue = bootstrap(database)
    try:
        enqueue(queue, file_id)
    finally:
        bus.close()

    bus, _, queue = bootstrap(database)
    try:
        assert hash_worker(queue, knowledge, "hash-1") == 1
        assert stored_hash(knowledge, file_id) == full_file_hash(path)
    finally:
        bus.close()
