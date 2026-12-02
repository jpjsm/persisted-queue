import json
from dataclasses import asdict


def to_payload(obj) -> bytes:
    data = asdict(obj)

    for key, value in data.items():
        if isinstance(value, bytes):
            data[key] = value.hex()

    return json.dumps(data).encode("utf-8")


def from_payload(payload: bytes, cls):
    data = json.loads(payload.decode("utf-8"))

    annotations = getattr(cls, "__annotations__", {})

    for key, value_type in annotations.items():
        if value_type is bytes and isinstance(data.get(key), str):
            data[key] = bytes.fromhex(data[key])

    return cls(**data)
