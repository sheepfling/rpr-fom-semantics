"""Scalar arrays indexed by exact Annex A registry key."""

from collections.abc import Buffer as _Buffer
from collections.abc import Mapping as _Mapping
from collections.abc import Sequence as _Sequence
from dataclasses import dataclass as _dataclass
from functools import cache as _cache
from importlib.resources import files as _files
from struct import Struct as _Struct
from types import MappingProxyType as _MappingProxyType

from . import DecodeError as _DecodeError
from . import _wire_view
from . import scalars as _scalars

__all__ = [
    "Array",
    "codecs",
]


@_dataclass(frozen=True, slots=True)
class Array:
    element: _scalars.Scalar
    minimum_count: int
    maximum_count: int
    counted: bool

    @property
    def wire_alignment(self) -> int:
        return 4 if self.counted else self.element.wire_alignment

    def encoded_size(self, count: int) -> int:
        if not self.minimum_count <= count <= self.maximum_count:
            raise ValueError("count_out_of_range")
        return (4 if self.counted else 0) + count * self.element.wire_size

    def encode(self, values: _Sequence[int | float]) -> bytes:
        count = len(values)
        self.encoded_size(count)
        prefix = count.to_bytes(4, "big") if self.counted else b""
        return prefix + b"".join(self.element.encode(value) for value in values)

    def decode(self, wire: _Buffer) -> tuple[int | float, ...]:
        wire = _wire_view(wire)
        prefix = 4 if self.counted else 0
        if len(wire) < prefix:
            raise _DecodeError("wrong_size")
        count = (
            int.from_bytes(wire[:prefix], "big") if self.counted else self.minimum_count
        )
        if not self.minimum_count <= count <= self.maximum_count:
            raise _DecodeError("count_out_of_range")
        if len(wire) != self.encoded_size(count):
            raise _DecodeError("wrong_size")
        width = self.element.wire_size
        return tuple(
            self.element.decode(wire[pos : pos + width])
            for pos in range(prefix, len(wire), width)
        )


@_cache
def codecs() -> _Mapping[str, Array]:
    """Fixed and count-prefixed arrays with Annex A scalar elements."""
    table = (
        _files("rpr3").joinpath("_data")
        .joinpath("scalar_arrays.tsv")
        .read_text(encoding="utf-8")
    )
    elements = _scalars.codecs()
    layouts: dict[str, Array] = {}
    for line in table.splitlines():
        key, element, low, high, counted, code = line.split("\t")
        scalar = (
            elements[element]
            if element in elements
            else _scalars.Scalar(_Struct(">" + code))
        )
        layouts[key] = Array(scalar, int(low), int(high), counted == "1")
    return _MappingProxyType(layouts)
