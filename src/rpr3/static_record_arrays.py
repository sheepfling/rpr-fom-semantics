"""Count-prefixed arrays of constant-width record values."""

from collections.abc import Buffer, Mapping, Sequence
from dataclasses import dataclass
from typing import ClassVar, Protocol, Self

from . import DecodeError, _wire_view
from .scalar_arrays import _check_counts

__all__ = [
    "Record",
    "RecordArray",
    "codecs",
]


class Record(Protocol):
    """Contract for fixed-width elements in count-prefixed record arrays."""

    wire_size: ClassVar[int]

    def encode(self) -> bytes:
        """Pack exactly wire_size bytes for this element."""
        ...

    @classmethod
    def decode(cls, data: Buffer) -> Self:
        """Construct an element from its complete wire representation."""
        ...


@dataclass(frozen=True, slots=True)
class RecordArray:
    """A count-prefixed array codec with aligned fixed-width elements."""

    element: type[Record]
    alignment: int
    minimum_count: int
    maximum_count: int

    def __post_init__(self) -> None:
        """Check count bounds and the power-of-two HLA element alignment."""
        _check_counts(self.minimum_count, self.maximum_count, counted=True)
        if (
            type(self.alignment) is not int
            or self.alignment <= 0
            or self.alignment & (self.alignment - 1)
        ):
            raise ValueError("alignment must be a positive power of two")

    @property
    def wire_alignment(self) -> int:
        """Return the required byte alignment for the array as a whole."""
        return max(4, self.alignment)

    @property
    def element_stride(self) -> int:
        """Return the byte distance between consecutive element starts."""
        return self.element.wire_size + (-self.element.wire_size % self.alignment)

    def encoded_size(self, count: int) -> int:
        """Return the wire length in bytes or raise ValueError for an invalid count."""
        if not self.minimum_count <= count <= self.maximum_count:
            raise ValueError("count_out_of_range")
        if not count:
            return 4
        return (
            self.wire_alignment
            + (count - 1) * self.element_stride
            + self.element.wire_size
        )

    def encode(self, values: Sequence[Record]) -> bytes:
        """Encode elements in order after checking the declared count bounds."""
        count = len(values)
        wire = bytearray(self.encoded_size(count))
        wire[:4] = count.to_bytes(4, "big")
        target = memoryview(wire)
        stride = self.element_stride
        for i in range(count):
            value = values[i]
            if not isinstance(value, self.element):
                raise TypeError(f"expected {self.element.__name__}")
            offset = self.wire_alignment + stride * i
            target[offset : offset + self.element.wire_size] = value.encode()
        return bytes(wire)

    def decode(self, data: Buffer) -> tuple[Record, ...]:
        """Read a complete array, raising DecodeError for an invalid count or size."""
        wire = _wire_view(data)
        if len(wire) < 4:
            raise DecodeError("wrong_size")
        count = int.from_bytes(wire[:4], "big")
        if not self.minimum_count <= count <= self.maximum_count:
            raise DecodeError("count_out_of_range")
        expected = self.encoded_size(count)
        if len(wire) != expected:
            raise DecodeError("wrong_size")
        size = self.element.wire_size
        return tuple(
            self.element.decode(wire[offset : offset + size])
            for offset in range(self.wire_alignment, expected, self.element_stride)
        )


def codecs() -> Mapping[str, RecordArray]:
    # Delayed import avoids a cycle with the generated definitions.
    """Look up record array codecs by exact Annex A registry key."""
    from ._static_record_arrays import CODECS

    return CODECS
