from dataclasses import dataclass


@dataclass(frozen=True)
class ScanRequest:
    path: str


@dataclass(frozen=True)
class FingerprintResult:
    path_id: str
    path: str
    fingerprint: bytes


@dataclass(frozen=True)
class HashRequest:
    path_id: str
    path: str
