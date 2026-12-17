"""End-to-end CLI tests with real queues, databases, and files."""

import pytest

from duplicate_finder.cli import initialize, main, report, run
from duplicate_finder.stats import KnowledgeStats, get_stats
from duplicate_finder.knowledge import Knowledge
from duplicate_finder.utilities import FULL_HASH_THRESHOLD


@pytest.fixture
def state(tmp_path):
    return tmp_path / "demo-state"


def test_init_creates_both_databases(state):
    initialize(state)
    assert (state / "knowledge.db").is_file()
    assert (state / "queues.db").is_file()
    assert get_stats(Knowledge(state / "knowledge.db")) == KnowledgeStats(0, 0, 0)


def test_init_resets_knowledge_and_queues(state, tmp_path):
    initialize(state)
    root = tmp_path / "files"
    root.mkdir()
    (root / "a.txt").write_bytes(b"content")
    assert run(state, [root])[0] == 1
    assert get_stats(Knowledge(state / "knowledge.db")).unique_files == 1

    initialize(state)
    assert get_stats(Knowledge(state / "knowledge.db")) == KnowledgeStats(0, 0, 0)


def test_run_is_repeatable_without_duplicate_knowledge(state, tmp_path):
    initialize(state)
    root = tmp_path / "files"
    root.mkdir()
    (root / "a.txt").write_bytes(b"unique")
    assert run(state, [root]) == (1, 1, 0)
    assert run(state, [root]) == (1, 1, 0)
    assert get_stats(Knowledge(state / "knowledge.db")) == KnowledgeStats(1, 0, 0)


def test_cli_small_duplicate_report(state, tmp_path, capsys):
    root = tmp_path / "files"
    root.mkdir()
    (root / "a.txt").write_bytes(b"identical")
    (root / "b.txt").write_bytes(b"identical")

    assert main(["--state-dir", str(state), "init"]) == 0
    assert main(["--state-dir", str(state), "run", str(root)]) == 0
    assert main(["--state-dir", str(state), "stats"]) == 0
    output = capsys.readouterr().out
    assert "Unique files: 2" in output
    assert "Duplicate groups: 1" in output
    assert "Files in duplicate groups: 2" in output
    assert str(root / "a.txt") in output
    assert str(root / "b.txt") in output


def test_cli_large_duplicate_end_to_end(state, tmp_path):
    initialize(state)
    roots = [tmp_path / "first", tmp_path / "second"]
    for root in roots:
        root.mkdir()
        (root / "same.bin").write_bytes(b"z" * (FULL_HASH_THRESHOLD + 1))

    scanned, fingerprinted, hashed = run(state, roots)
    assert scanned == fingerprinted == 2
    assert hashed >= 2  # Redundant requests are intentionally permitted.
    summary = get_stats(Knowledge(state / "knowledge.db"))
    assert summary == KnowledgeStats(2, 1, 2)


def test_stats_before_init_fails(state):
    with pytest.raises(FileNotFoundError, match="run init first"):
        report(state)


def test_run_requires_folders(state):
    with pytest.raises(ValueError, match="At least one folder"):
        run(state, [])


def test_init_does_not_touch_neighboring_directories(state, tmp_path):
    neighbor = tmp_path / "other-project"
    neighbor.mkdir()
    marker = neighbor / "important.txt"
    marker.write_text("preserve")
    initialize(state)
    initialize(state)
    assert marker.read_text() == "preserve"


def test_cli_rejects_invalid_root(state):
    initialize(state)
    with pytest.raises(SystemExit) as exc:
        main(["--state-dir", str(state), "run", str(state / "missing")])
    assert exc.value.code == 1
