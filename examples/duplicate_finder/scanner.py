from pathlib import Path
from collections.abc import Iterable, Iterator

from duplicate_finder.contracts import ScanResult


def discover_files(
    roots: Iterable[str | Path],
) -> Iterator[Path]:
    """
    Recursively discover all files beneath the provided roots.
    """

    for root in roots:
        root = Path(root)

        if not root.exists():
            continue

        for path in root.rglob("*"):
            if path.is_file():
                yield path


def scan_files(
    roots: Iterable[str | Path],
) -> Iterator[ScanResult]:
    """
    Generate ScanResult objects for discovered files.
    """

    for path in discover_files(roots):
        yield ScanResult(
            path=str(path),
        )
