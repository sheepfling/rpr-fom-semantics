"""Standalone scalar wire encodings, indexed by exact Annex A registry key."""

from collections.abc import Buffer, Mapping
from dataclasses import dataclass
from functools import cache
from importlib.resources import files
from struct import Struct
from types import MappingProxyType

from . import DecodeError, _wire_view

__all__ = [
    "Scalar",
    "codecs",
]


@dataclass(frozen=True, slots=True)
class Scalar:
    _wire: Struct

    @property
    def wire_size(self) -> int:
        return self._wire.size

    @property
    def wire_alignment(self) -> int:
        return self.wire_size

    def encode(self, value: int | float) -> bytes:  # noqa: PYI041
        return self._wire.pack(value)

    def decode(self, wire: Buffer) -> int | float:
        wire = _wire_view(wire)
        if len(wire) != self.wire_size:
            raise DecodeError("wrong_size")
        (value,) = self._wire.unpack(wire)
        return value


@cache
def codecs() -> Mapping[str, Scalar]:
    """All Annex A scalar codecs. Composite types are not included."""
    values = files("rpr3").joinpath("_data").joinpath("scalars.tsv").read_text(encoding="utf-8")
    return MappingProxyType(
        {
            key: Scalar(Struct(">" + code))
            for key, code in (line.split("\t") for line in values.splitlines())
        }
    )
