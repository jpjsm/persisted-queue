from dataclasses import dataclass


@dataclass(slots=True, frozen=True)
class ScanResult:
    path: str


@dataclass(slots=True, frozen=True)
class FingerprintResult:
    file_id: str
    path: str
    fingerprint: bytes


@dataclass(slots=True, frozen=True)
class HashRequest:
    file_id: str
