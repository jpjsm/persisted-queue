from duplicate_finder.contracts import ScanResult
from duplicate_finder.scanner import (
    discover_files,
    scan_files,
)


def test_scanner_discovers_files(tmp_path):
    root = tmp_path / "files"
    root.mkdir()

    file1 = root / "a.txt"
    file2 = root / "b.txt"

    file1.write_text("a")
    file2.write_text("b")

    results = list(discover_files([root]))

    assert len(results) == 2

    paths = {str(path) for path in results}

    assert str(file1) in paths
    assert str(file2) in paths


def test_scanner_discovers_nested_files(tmp_path):
    root = tmp_path / "files"
    nested = root / "nested"

    nested.mkdir(parents=True)

    file1 = nested / "a.txt"
    file1.write_text("hello")

    results = list(discover_files([root]))

    assert len(results) == 1

    paths = {str(path) for path in results}

    assert str(file1) in paths


def test_scanner_discovers_files_across_multiple_roots(tmp_path):
    root1 = tmp_path / "root1"
    root2 = tmp_path / "root2"

    root1.mkdir()
    root2.mkdir()

    file1 = root1 / "a.txt"
    file2 = root2 / "b.txt"

    file1.write_text("a")
    file2.write_text("b")

    results = list(discover_files([root1, root2]))

    assert len(results) == 2

    paths = {str(path) for path in results}

    assert str(file1) in paths
    assert str(file2) in paths


def test_scanner_posts_scan_requests(tmp_path):
    root = tmp_path / "files"
    root.mkdir()

    file1 = root / "a.txt"
    file1.write_text("hello")

    requests = list(scan_files([root]))

    assert requests == [
        ScanResult(
            path=str(file1),
        )
    ]
