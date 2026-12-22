"""Project a decoded integer to a named value only when one exists."""

from enum import IntEnum


def enum_or_int[E: IntEnum](kind: type[E], value: int) -> E | int:
    """Keep unknown values available for lossless forward-compatible decoding."""
    try:
        return kind(value)
    except ValueError:
        return value
