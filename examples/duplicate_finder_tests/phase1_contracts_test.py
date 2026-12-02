from duplicate_finder.contracts import ScanResult
from duplicate_finder.serialization import (
    to_payload,
    from_payload,
)


def test_contracts_round_trip():
    original = ScanResult(path="/data/movie.mkv")

    payload = to_payload(original)

    restored = from_payload(
        payload,
        ScanResult,
    )

    assert restored == original
