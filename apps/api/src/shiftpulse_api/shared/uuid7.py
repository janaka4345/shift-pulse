"""RFC 9562 monotonic UUIDv7 generation."""

from __future__ import annotations

import secrets
import threading
import time
import uuid

_lock = threading.Lock()
_last_ms = -1
_last_seq = 0


def generate_uuid7() -> uuid.UUID:
    """Generate a time-ordered, monotonically increasing RFC 9562 UUIDv7."""
    global _last_ms, _last_seq

    with _lock:
        now_ms = time.time_ns() // 1_000_000
        if now_ms > _last_ms:
            _last_ms = now_ms
            # Random 12-bit sub-millisecond seed leaving headroom for monotonic increments
            _last_seq = secrets.randbits(10)
        else:
            _last_seq += 1
            if _last_seq > 0xFFF:
                _last_ms += 1
                _last_seq = 0
            now_ms = _last_ms

        rand_a = _last_seq & 0xFFF
        rand_b = secrets.randbits(62)

    # Assemble 128-bit integer:
    # 48b unix_ts_ms | 4b version (0x7) | 12b rand_a | 2b variant (0b10) | 62b rand_b
    value = (now_ms & 0xFFFFFFFFFFFF) << 80
    value |= 0x7 << 76
    value |= rand_a << 64
    value |= 0b10 << 62
    value |= rand_b
    return uuid.UUID(int=value)
