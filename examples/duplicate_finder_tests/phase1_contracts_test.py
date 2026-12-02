from duplicate_finder.contracts import ScanRequest
from duplicate_finder.serialization import (
    to_payload,
    from_payload,
)


def test_contracts_round_trip():
    original = ScanRequest(path="/data/movie.mkv")

    payload = to_payload(original)

    restored = from_payload(
        payload,
        ScanRequest,
    )

    assert restored == original
