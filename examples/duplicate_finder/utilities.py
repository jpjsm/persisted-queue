# utilities.py
from pathlib import Path
from blake3 import blake3
from hashlib import blake2b

SAMPLE_SIZE = 128 * 1024
FULL_HASH_THRESHOLD = 3 * SAMPLE_SIZE
FILE_HASH_CHUNK_SIZE = 1024 * 1024


ALPHABET = "".join(chr(i) for i in range(33, 127))  # 94 printable ASCII chars
BASE = len(ALPHABET)
CHAR_TO_VAL = {c: i for i, c in enumerate(ALPHABET)}


def encode_base94(data: bytes) -> str:
    """Fully reversible Base94 encoding using big-integer conversion."""
    # Convert bytes → big integer
    num = int.from_bytes(data, "big")

    # Special case: empty or zero
    if num == 0:
        return ALPHABET[0]

    # Convert big integer → Base94 digits
    out = []
    while num > 0:
        num, rem = divmod(num, BASE)
        out.append(ALPHABET[rem])

    return "".join(reversed(out))


def decode_base94(s: str) -> bytes:
    """Decode Base94 string back into bytes."""
    num = 0
    for c in s:
        num = num * BASE + CHAR_TO_VAL[c]

    # Convert big integer → bytes
    # We need to compute the minimum number of bytes required
    byte_len = (num.bit_length() + 7) // 8
    return num.to_bytes(byte_len, "big")


def int_to_bytes(n: int) -> bytes:
    int_len = max((n.bit_length() + 7) // 8, 1)
    return n.to_bytes(int_len, byteorder="big")


def file_fingerprint(path: str | Path) -> str:

    with open(path, "rb") as f:
        size = f.seek(0, 2)
        h = blake3()
        h.update(int_to_bytes(size))

        if size <= FULL_HASH_THRESHOLD:
            f.seek(0)
            buffer = bytearray(size)
            f.readinto(buffer)
            h.update(buffer)
        else:
            middle_offset = (size - SAMPLE_SIZE) // 2
            last_offset = size - SAMPLE_SIZE

            for offset in (0, middle_offset, last_offset):
                f.seek(offset)
                h.update(f.read(SAMPLE_SIZE))

        return encode_base94(h.digest())


def full_file_hash(path: str | Path) -> str:
    with open(path, "rb") as f:
        h = blake3()

        f.seek(0)
        while chunk := f.read(FILE_HASH_CHUNK_SIZE):
            h.update(chunk)

        return encode_base94(h.digest())


def get_file_id(path: str) -> str:
    """
    Generate a stable identifier for a path.

    The Duplicate Finder example assumes a path uniquely
    identifies a file for the lifetime of the example.
    """
    return encode_base94(
        blake2b(
            path.encode("utf-8"),
            digest_size=16,
        ).digest()
    )
