"""Count-prefixed arrays of constant-width record values."""

from collections.abc import Buffer as _Buffer
from collections.abc import Mapping as _Mapping
from collections.abc import Sequence as _Sequence
from dataclasses import dataclass as _dataclass
from typing import ClassVar as _ClassVar
from typing import Protocol as _Protocol
from typing import Self as _Self

from . import DecodeError as _DecodeError
from . import _wire_view

__all__ = [
    "Record",
    "RecordArray",
    "codecs",
]


class Record(_Protocol):
    wire_size: _ClassVar[int]

    def encode(self) -> bytes: ...

    @classmethod
    def decode(cls, data: _Buffer) -> _Self: ...


@_dataclass(frozen=True, slots=True)
class RecordArray:
    element: type[Record]
    alignment: int
    minimum_count: int
    maximum_count: int

    @property
    def wire_alignment(self) -> int:
        return max(4, self.alignment)

    @property
    def element_stride(self) -> int:
        return self.element.wire_size + (-self.element.wire_size % self.alignment)

    def encoded_size(self, count: int) -> int:
        if not self.minimum_count <= count <= self.maximum_count:
            raise ValueError("count_out_of_range")
        if not count:
            return 4
        return (
            self.wire_alignment
            + (count - 1) * self.element_stride
            + self.element.wire_size
        )

    def encode(self, values: _Sequence[Record]) -> bytes:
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

    def decode(self, data: _Buffer) -> tuple[Record, ...]:
        wire = _wire_view(data)
        if len(wire) < 4:
            raise _DecodeError("wrong_size")
        count = int.from_bytes(wire[:4], "big")
        if not self.minimum_count <= count <= self.maximum_count:
            raise _DecodeError("count_out_of_range")
        expected = self.encoded_size(count)
        if len(wire) != expected:
            raise _DecodeError("wrong_size")
        size = self.element.wire_size
        return tuple(
            self.element.decode(wire[offset : offset + size])
            for offset in range(self.wire_alignment, expected, self.element_stride)
        )


def codecs() -> _Mapping[str, RecordArray]:
    # Delayed import avoids a cycle with the generated definitions.
    from ._static_record_arrays import CODECS

    return CODECS
