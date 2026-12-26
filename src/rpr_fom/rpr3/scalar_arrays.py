"""Scalar arrays indexed by exact Annex A registry key."""

from collections.abc import Buffer, Mapping, Sequence
from dataclasses import dataclass
from functools import cache
from types import MappingProxyType

from . import DecodeError, _wire_view, scalars
from ._declarations import entries
from ._layouts import wire_layouts
from .scalars import Scalar

__all__ = [
    "Array",
    "codecs",
]


def _check_counts(low: int, high: int, *, counted: bool) -> None:
    if type(low) is not int or type(high) is not int or not 0 <= low <= high:
        raise ValueError("expected nonnegative, ordered integer count bounds")
    if counted and high > 0xFFFFFFFF:
        raise ValueError("count exceeds the four-byte prefix")
    if not counted and low != high:
        raise ValueError("an array without a count prefix requires a fixed count")


@dataclass(frozen=True, slots=True)
class Array:
    """A scalar element codec with count bounds and an optional count prefix."""

    element: Scalar
    minimum_count: int
    maximum_count: int
    counted: bool

    def __post_init__(self) -> None:
        """Require a fixed size when the wire carries no element count."""
        _check_counts(self.minimum_count, self.maximum_count, counted=self.counted)

    @property
    def wire_alignment(self) -> int:
        """Return the required byte alignment for the array as a whole."""
        return 4 if self.counted else self.element.wire_alignment

    def encoded_size(self, count: int) -> int:
        """Return the wire length in bytes or raise ValueError for an invalid count."""
        if not self.minimum_count <= count <= self.maximum_count:
            raise ValueError("count_out_of_range")
        return (4 if self.counted else 0) + count * self.element.wire_size

    def encode(self, values: Sequence[int | float]) -> bytes:
        """Encode elements in order after checking the declared count bounds."""
        count = len(values)
        self.encoded_size(count)
        prefix = count.to_bytes(4, "big") if self.counted else b""
        return prefix + b"".join(self.element.encode(value) for value in values)

    def decode(self, wire: Buffer) -> tuple[int | float, ...]:
        """Read a complete array, raising DecodeError for an invalid count or size."""
        wire = _wire_view(wire)
        prefix = 4 if self.counted else 0
        if len(wire) < prefix:
            raise DecodeError("wrong_size")
        count = (
            int.from_bytes(wire[:prefix], "big") if self.counted else self.minimum_count
        )
        if not self.minimum_count <= count <= self.maximum_count:
            raise DecodeError("count_out_of_range")
        if len(wire) != self.encoded_size(count):
            raise DecodeError("wrong_size")
        width = self.element.wire_size
        return tuple(
            self.element.decode(wire[pos : pos + width])
            for pos in range(prefix, len(wire), width)
        )


@cache
def codecs() -> Mapping[str, Array]:
    """Fixed and count-prefixed arrays with Annex A scalar elements."""
    elements = scalars.codecs()
    layouts = wire_layouts()
    arrays: dict[str, Array] = {}
    for entry in entries():
        if entry.codec != "scalar_array":
            continue
        shape = layouts[entry.key]
        element = elements.get(entry.datatype)
        if element is None:
            wire = layouts[entry.datatype].scalar
            if wire is None:
                raise ValueError(f"Missing scalar representation for {entry.datatype}")
            element = Scalar(wire)
        arrays[entry.key] = Array(
            element=element,
            minimum_count=shape.low,
            maximum_count=shape.high,
            counted=shape.kind == "counted",
        )
    return MappingProxyType(arrays)
