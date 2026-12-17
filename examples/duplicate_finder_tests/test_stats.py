"""Read-only reporting tests for duplicate_finder.stats."""

import pytest

from duplicate_finder.knowledge import Knowledge
from duplicate_finder.stats import KnowledgeStats, get_duplicate_groups, get_stats


@pytest.fixture
def knowledge(tmp_path):
    store = Knowledge(tmp_path / "knowledge.db")
    store.initialize()
    return store


def add_file(knowledge, file_id, path, fingerprint, content_hash=None):
    knowledge.record_file(file_id, path, fingerprint)
    if content_hash is not None:
        knowledge.set_content_hash(file_id, content_hash)


def test_empty_database(knowledge):
    assert get_stats(knowledge) == KnowledgeStats(0, 0, 0)
    assert get_duplicate_groups(knowledge) == {}


def test_unique_files_without_duplicates(knowledge):
    add_file(knowledge, "id-1", "a.txt", "fp-a")
    add_file(knowledge, "id-2", "b.txt", "fp-b")
    add_file(knowledge, "id-3", "c.txt", "fp-c")

    assert get_stats(knowledge) == KnowledgeStats(3, 0, 0)
    assert get_duplicate_groups(knowledge) == {}


def test_single_hashed_file_is_not_a_duplicate(knowledge):
    add_file(knowledge, "id-1", "a.txt", "fp-a", "hash-a")
    add_file(knowledge, "id-2", "b.txt", "fp-b")

    assert get_stats(knowledge) == KnowledgeStats(2, 0, 0)
    assert get_duplicate_groups(knowledge) == {}


def test_two_files_form_one_duplicate_group(knowledge):
    add_file(knowledge, "id-1", "b.txt", "same-fp", "shared-hash")
    add_file(knowledge, "id-2", "a.txt", "same-fp", "shared-hash")

    assert get_stats(knowledge) == KnowledgeStats(2, 1, 2)
    assert get_duplicate_groups(knowledge) == {
        "shared-hash": ["a.txt", "b.txt"]
    }


def test_multiple_groups_and_unmatched_files(knowledge):
    for file_id, path, fingerprint, content_hash in (
        ("id-1", "a.txt", "fp-1", "hash-1"),
        ("id-2", "b.txt", "fp-1", "hash-1"),
        ("id-3", "c.txt", "fp-1", "hash-1"),
        ("id-4", "d.txt", "fp-2", "hash-2"),
        ("id-5", "e.txt", "fp-2", "hash-2"),
        ("id-6", "f.txt", "fp-3", None),
        ("id-7", "g.txt", "fp-4", "hash-4"),
    ):
        add_file(knowledge, file_id, path, fingerprint, content_hash)

    assert get_stats(knowledge) == KnowledgeStats(7, 2, 5)
    assert get_duplicate_groups(knowledge) == {
        "hash-1": ["a.txt", "b.txt", "c.txt"],
        "hash-2": ["d.txt", "e.txt"],
    }


def test_matching_fingerprints_without_hashes_are_not_duplicates(knowledge):
    add_file(knowledge, "id-1", "a.txt", "same-fp")
    add_file(knowledge, "id-2", "b.txt", "same-fp")

    assert get_stats(knowledge) == KnowledgeStats(2, 0, 0)
    assert get_duplicate_groups(knowledge) == {}


def test_repeated_file_record_does_not_increase_counts(knowledge):
    add_file(knowledge, "id-1", "a.txt", "fp-1")
    add_file(knowledge, "id-1", "different.txt", "different-fp")

    assert get_stats(knowledge) == KnowledgeStats(1, 0, 0)


def test_reset_clears_reported_counts(knowledge):
    add_file(knowledge, "id-1", "a.txt", "same-fp", "hash-1")
    add_file(knowledge, "id-2", "b.txt", "same-fp", "hash-1")
    assert get_stats(knowledge) == KnowledgeStats(2, 1, 2)

    knowledge.reset()
    assert get_stats(knowledge) == KnowledgeStats(0, 0, 0)
    assert get_duplicate_groups(knowledge) == {}


def test_stats_does_not_modify_knowledge(knowledge):
    add_file(knowledge, "id-1", "a.txt", "fp-a")
    before = knowledge.get_path("id-1")
    first = get_stats(knowledge)
    second = get_stats(knowledge)

    assert first == second == KnowledgeStats(1, 0, 0)
    assert knowledge.get_path("id-1") == before
