"""Command-line interface for the PersistedQueue duplicate_finder example.

The demo assumes files remain immutable. Run stages in finite batches:
scan, fingerprint, then full hash. Queue storage belongs to MessageBus;
init resets the *entire dedicated demo state directory* while stopped.
"""

import argparse
from pathlib import Path
import shutil
from collections.abc import Sequence

from .bootstrap import bootstrap
from .fingerprint import fingerprint_queue
from .hash import hash_queue_items
from .knowledge import Knowledge
from .scanner import scan_folders
from .stats import get_duplicate_groups, get_stats


DEFAULT_STATE_DIR = Path(".duplicate_finder")


def initialize(state_dir: Path) -> None:
    """Reset this example's dedicated state directory and initialize it."""
    if state_dir.is_symlink():
        raise ValueError("Refusing to reset a symlink")
    state_dir = state_dir.resolve()
    if state_dir == Path(state_dir.anchor):
        raise ValueError("Refusing to reset a filesystem root or symlink")
    if state_dir.exists():
        shutil.rmtree(state_dir)
    state_dir.mkdir(parents=True)

    knowledge = Knowledge(state_dir / "knowledge.db")
    knowledge.initialize()
    bus, _, _ = bootstrap(state_dir / "queues.db")
    bus.close()


def run(state_dir: Path, folders: Sequence[str | Path]) -> tuple[int, int, int]:
    """Run one complete batch; preserve knowledge and queued work."""
    if not folders:
        raise ValueError("At least one folder is required")
    knowledge = Knowledge(state_dir / "knowledge.db")
    knowledge.initialize()
    bus, scan_queue, hash_queue = bootstrap(state_dir / "queues.db")
    try:
        scanned = sum(scan_folders(scan_queue, list(folders)))
        fingerprinted = sum(fingerprint_queue(scan_queue, hash_queue, knowledge))
        hashed = sum(hash_queue_items(hash_queue, knowledge))
        return scanned, fingerprinted, hashed
    finally:
        bus.close()


def report(state_dir: Path) -> str:
    """Format a read-only summary and confirmed duplicate groups."""
    knowledge = Knowledge(state_dir / "knowledge.db")
    if not knowledge.database_path.is_file():
        raise FileNotFoundError("Knowledge database not initialized; run init first")
    stats = get_stats(knowledge)
    groups = get_duplicate_groups(knowledge)
    lines = [
        f"Unique files: {stats.unique_files}",
        f"Duplicate groups: {stats.duplicate_groups}",
        f"Files in duplicate groups: {stats.duplicate_files}",
    ]
    for number, paths in enumerate(groups.values(), start=1):
        lines.append(f"Duplicate group {number}:")
        lines.extend(f"  {path}" for path in paths)
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="PersistedQueue duplicate finder demo")
    parser.add_argument(
        "--state-dir", type=Path, default=DEFAULT_STATE_DIR,
        help="Dedicated demo state directory (default: .duplicate_finder)",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init", help="Delete demo state and initialize again")
    scan_parser = commands.add_parser("run", help="Scan folders and process queued work")
    scan_parser.add_argument("folders", nargs="+", type=Path)
    commands.add_parser("stats", help="Show knowledge summary and duplicate groups")
    args = parser.parse_args(argv)

    try:
        if args.command == "init":
            initialize(args.state_dir)
            print(f"Initialized demo state: {args.state_dir}")
        elif args.command == "run":
            scanned, fingerprinted, hashed = run(args.state_dir, args.folders)
            print(f"Scanned: {scanned}; fingerprinted: {fingerprinted}; hash messages: {hashed}")
        else:
            print(report(args.state_dir))
    except (OSError, ValueError, RuntimeError) as exc:
        parser.exit(1, f"Error: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
