"""Tests for duplicate_finder knowledge persistence."""

from concurrent.futures import ThreadPoolExecutor
import sqlite3
from threading import Barrier

import pytest

from duplicate_finder.knowledge import Knowledge


@pytest.fixture
def knowledge(tmp_path):
    store = Knowledge(tmp_path / "knowledge.db")
    store.initialize()
    return store


def test_initialize_creates_database(tmp_path):
    database = tmp_path / "nested" / "knowledge.db"
    store = Knowledge(database)
    store.initialize()

    assert database.is_file()
    with sqlite3.connect(database) as connection:
        columns = {row[1] for row in connection.execute("PRAGMA table_info(Files_information)")}
    assert columns == {"File_id", "File_path", "File_Fingerprint", "File_ContentHash"}


def test_initialize_preserves_existing_knowledge(knowledge):
    assert knowledge.record_file("id-1", "a.txt", "fp-1") == []
    knowledge.initialize()
    assert knowledge.contains("id-1")
    assert knowledge.get_path("id-1") == "a.txt"


def test_record_file_without_collision(knowledge):
    assert knowledge.record_file("id-1", "a.txt", "fp-1") == []
    assert knowledge.contains("id-1")
    assert not knowledge.contains("missing")


def test_collision_includes_first_file(knowledge):
    assert knowledge.record_file("id-1", "a.txt", "same-fp") == []
    assert knowledge.record_file("id-2", "b.txt", "same-fp") == ["id-1", "id-2"]


def test_distinct_fingerprints_do_not_collide(knowledge):
    assert knowledge.record_file("id-1", "a.txt", "fp-1") == []
    assert knowledge.record_file("id-2", "b.txt", "fp-2") == []


def test_repeated_file_is_not_modified_or_rescheduled(knowledge):
    knowledge.record_file("id-1", "original.txt", "fp-1")
    knowledge.record_file("id-2", "second.txt", "fp-1")
    knowledge.set_content_hash("id-1", "hash-1")

    assert knowledge.record_file("id-1", "changed.txt", "different-fp") == []
    assert knowledge.get_path("id-1") == "original.txt"
    assert knowledge.record_file("id-3", "third.txt", "fp-1") == ["id-2", "id-3"]
    assert knowledge.get_duplicates() == {}


def test_get_path_unknown_file(knowledge):
    assert knowledge.get_path("missing") is None


def test_set_content_hash_is_write_once(knowledge):
    knowledge.record_file("id-1", "a.txt", "fp-1")
    knowledge.set_content_hash("id-1", "hash-1")
    knowledge.set_content_hash("id-1", "hash-1")
    with pytest.raises(ValueError, match="Conflicting content hash"):
        knowledge.set_content_hash("id-1", "different-hash")


def test_set_content_hash_rejects_unknown_file(knowledge):
    with pytest.raises(KeyError, match="Unknown file_id"):
        knowledge.set_content_hash("missing", "hash-1")


def test_collision_excludes_already_hashed_members(knowledge):
    knowledge.record_file("id-1", "a.txt", "same-fp")
    assert knowledge.record_file("id-2", "b.txt", "same-fp") == ["id-1", "id-2"]
    knowledge.set_content_hash("id-1", "full-hash")
    assert knowledge.record_file("id-3", "c.txt", "same-fp") == ["id-2", "id-3"]


def test_duplicates_require_matching_non_null_hashes(knowledge):
    for file_id, path, fingerprint in (
        ("id-1", "a.txt", "fp-1"),
        ("id-2", "b.txt", "fp-1"),
        ("id-3", "c.txt", "fp-2"),
        ("id-4", "d.txt", "fp-3"),
    ):
        knowledge.record_file(file_id, path, fingerprint)
    knowledge.set_content_hash("id-1", "shared-hash")
    knowledge.set_content_hash("id-2", "shared-hash")
    knowledge.set_content_hash("id-3", "unique-hash")
    assert knowledge.get_duplicates() == {"shared-hash": ["a.txt", "b.txt"]}


def test_reset_clears_records_but_preserves_schema(knowledge):
    knowledge.record_file("id-1", "a.txt", "fp-1")
    knowledge.reset()
    assert not knowledge.contains("id-1")
    assert knowledge.get_duplicates() == {}
    assert knowledge.record_file("id-2", "b.txt", "fp-2") == []


def test_concurrent_same_file_is_inserted_once(knowledge):
    workers = 8
    barrier = Barrier(workers)

    def insert(_):
        barrier.wait()
        return knowledge.record_file("same-id", "a.txt", "same-fp")

    with ThreadPoolExecutor(max_workers=workers) as executor:
        results = list(executor.map(insert, range(workers)))

    assert results == [[]] * workers
    with sqlite3.connect(knowledge.database_path) as connection:
        count = connection.execute("SELECT COUNT(*) FROM Files_information").fetchone()[0]
    assert count == 1


def test_concurrent_collision_is_detected(knowledge):
    barrier = Barrier(2)

    def insert(item):
        file_id, path = item
        barrier.wait()
        return knowledge.record_file(file_id, path, "same-fp")

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(insert, [("id-1", "a.txt"), ("id-2", "b.txt")]))

    assert sorted(map(len, results)) == [0, 2]
    assert {"id-1", "id-2"} == set(next(result for result in results if result))
