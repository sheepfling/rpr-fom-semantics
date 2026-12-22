"""Standalone scalar wire encodings, indexed by exact Annex A registry key."""

from collections.abc import Buffer as _Buffer
from collections.abc import Mapping as _Mapping
from dataclasses import dataclass as _dataclass
from functools import cache as _cache
from importlib.resources import files as _files
from struct import Struct as _Struct
from types import MappingProxyType as _MappingProxyType

from . import DecodeError as _DecodeError
from . import _wire_view

__all__ = [
    "Scalar",
    "codecs",
]


@_dataclass(frozen=True, slots=True)
class Scalar:
    _wire: _Struct

    @property
    def wire_size(self) -> int:
        return self._wire.size

    @property
    def wire_alignment(self) -> int:
        return self.wire_size

    def encode(self, value: int | float) -> bytes:  # noqa: PYI041
        return self._wire.pack(value)

    def decode(self, wire: _Buffer) -> int | float:
        wire = _wire_view(wire)
        if len(wire) != self.wire_size:
            raise _DecodeError("wrong_size")
        (value,) = self._wire.unpack(wire)
        return value


@_cache
def codecs() -> _Mapping[str, Scalar]:
    """All Annex A scalar codecs. Composite types are not included."""
    values = _files("rpr3").joinpath("_data").joinpath("scalars.tsv").read_text(encoding="utf-8")
    return _MappingProxyType(
        {
            key: Scalar(_Struct(">" + code))
            for key, code in (line.split("\t") for line in values.splitlines())
        }
    )
