"""Read-only reporting for the duplicate_finder demonstration.

A duplicate group contains at least two files with the same non-NULL
File_ContentHash. Files with NULL content hashes are not confirmed duplicates.
"""

from dataclasses import dataclass

from .knowledge import Knowledge


@dataclass(frozen=True, slots=True)
class KnowledgeStats:
    unique_files: int
    duplicate_groups: int
    duplicate_files: int


def get_duplicate_groups(knowledge: Knowledge) -> dict[str, list[str]]:
    """Return confirmed duplicate groups, keyed by full-content hash."""
    return knowledge.get_duplicates()


def get_stats(knowledge: Knowledge) -> KnowledgeStats:
    """Return counts of known files and confirmed duplicate groups.

    duplicate_files counts all members of confirmed groups, not merely
    the additional copies beyond the first file in each group.
    """

    groups = get_duplicate_groups(knowledge)
    return KnowledgeStats(
        unique_files=knowledge.count_files(),
        duplicate_groups=len(groups),
        duplicate_files=sum(len(paths) for paths in groups.values()),
    )
