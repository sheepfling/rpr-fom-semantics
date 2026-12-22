"""Small RPR FOM 3.0 semantic values and standalone fixed-record codecs."""

from __future__ import annotations

from collections.abc import Buffer as _Buffer
from collections.abc import Callable as _Callable
from dataclasses import dataclass as _dataclass
from operator import index as _index
from struct import Struct as _Struct
from typing import ClassVar as _ClassVar
from typing import Final as _Final
from typing import Self as _Self

from ._enum_values import enum_or_int as _enum_or_int
from .enums import CountryEnum16 as _CountryEnum16

__all__: _Final = [
    "DecodeError",
    "EntityIdentifier",
    "EntityType",
    "FederateIdentifier",
    "Location",
    "Orientation",
]


class DecodeError(ValueError):
    """The input did not represent a supported semantic value."""

    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


def _uint(value: int, size: int, field: str) -> None:
    if type(value) is not int or not 0 <= value < 2**size:
        raise ValueError(f"{field} must be an unsigned {size}-bit integer")


def _wire_view(data: _Buffer) -> memoryview:
    """Normalize a contiguous buffer to a one-dimensional byte view without copying."""
    view = data if isinstance(data, memoryview) else memoryview(data)
    if not view.c_contiguous:
        raise DecodeError("non_contiguous_buffer")
    if view.ndim == 1 and view.format == "B":
        return view
    return view.cast("B")


def _write_into(
    buffer: _Buffer,
    offset: int,
    size: int,
    pack: _Callable[[memoryview, int], None],
) -> int:
    """Validate the target and release only views created by this call."""
    if type(offset) is not int:
        offset = _index(offset)
    # A caller-owned byte view needs neither a cast nor export cleanup.
    if (
        isinstance(buffer, memoryview)
        and buffer.ndim == 1
        and buffer.format == "B"
        and buffer.c_contiguous
        and not buffer.readonly
    ):
        if offset < 0 or offset > len(buffer) - size:
            raise ValueError("encode_into record region is outside the buffer")
        pack(buffer, offset)
        return size

    original = buffer if isinstance(buffer, memoryview) else memoryview(buffer)
    view = original
    try:
        if view.readonly:
            raise TypeError("encode_into requires a writable buffer")
        if not view.c_contiguous:
            raise ValueError("encode_into requires a C-contiguous buffer")
        if view.ndim != 1 or view.format != "B":
            view = original.cast("B")
        if offset < 0 or offset > len(view) - size:
            raise ValueError("encode_into record region is outside the buffer")
        pack(view, offset)
        return size
    finally:
        if view is not original:
            view.release()
        if original is not buffer:
            original.release()


def _require_size(value: _Buffer, record: _Struct) -> memoryview:
    view = _wire_view(value)
    if len(view) != record.size:
        raise DecodeError("wrong_size")
    return view


_FEDERATE_ID: _Final = _Struct(">HH")
_ID: _Final = _Struct(">HHH")
_TYPE: _Final = _Struct(">BBHBBBB")
_LOCATION: _Final = _Struct(">ddd")


@_dataclass(frozen=True, slots=True)
class FederateIdentifier:
    wire_size: _ClassVar[int] = _FEDERATE_ID.size

    site_id: int
    application_id: int

    def __post_init__(self) -> None:
        _uint(self.site_id, 16, "site_id")
        _uint(self.application_id, 16, "application_id")


@_dataclass(frozen=True, slots=True)
class EntityIdentifier:
    wire_size: _ClassVar[int] = _ID.size

    federate: FederateIdentifier
    entity_number: int

    def __post_init__(self) -> None:
        _uint(self.entity_number, 16, "entity_number")

    def encode(self) -> bytes:
        return _ID.pack(
            self.federate.site_id, self.federate.application_id, self.entity_number
        )

    def encode_into(self, buffer: _Buffer, offset: int = 0) -> int:
        """Write into a reusable buffer and return the number of bytes written."""
        return _write_into(buffer, offset, _ID.size, self._pack_into)

    def _pack_into(self, wire: memoryview, offset: int) -> None:
        _ID.pack_into(wire, offset, self.federate.site_id, self.federate.application_id, self.entity_number)

    @classmethod
    def decode(cls, data: _Buffer) -> _Self:
        wire = _require_size(data, _ID)
        site, app, number = _ID.unpack(wire)
        return cls(FederateIdentifier(site, app), number)


@_dataclass(frozen=True, slots=True)
class EntityType:
    wire_size: _ClassVar[int] = _TYPE.size

    kind: int
    domain: int
    country_code: _CountryEnum16 | int
    category: int
    subcategory: int
    specific: int
    extra: int

    def __post_init__(self) -> None:
        for field in ("kind", "domain", "category", "subcategory", "specific", "extra"):
            _uint(getattr(self, field), 8, field)
        country = self.country_code
        raw_country = int(country) if isinstance(country, _CountryEnum16) else country
        _uint(raw_country, 16, "country_code")
        object.__setattr__(self, "country_code", _enum_or_int(_CountryEnum16, raw_country))

    def encode(self) -> bytes:
        return _TYPE.pack(
            self.kind,
            self.domain,
            self.country_code,
            self.category,
            self.subcategory,
            self.specific,
            self.extra,
        )

    def encode_into(self, buffer: _Buffer, offset: int = 0) -> int:
        """Write into a reusable buffer and return the number of bytes written."""
        return _write_into(buffer, offset, _TYPE.size, self._pack_into)

    def _pack_into(self, wire: memoryview, offset: int) -> None:
        _TYPE.pack_into(
            wire, offset, self.kind, self.domain, self.country_code, self.category,
            self.subcategory, self.specific, self.extra,
        )

    @classmethod
    def decode(cls, data: _Buffer) -> _Self:
        wire = _require_size(data, _TYPE)
        return cls(*_TYPE.unpack(wire))


@_dataclass(frozen=True, slots=True)
class Location:
    """Cartesian meters; the enclosing attribute/use declares the reference system."""

    wire_size: _ClassVar[int] = _LOCATION.size

    x_m: float
    y_m: float
    z_m: float

    def encode(self) -> bytes:
        return _LOCATION.pack(self.x_m, self.y_m, self.z_m)

    def encode_into(self, buffer: _Buffer, offset: int = 0) -> int:
        """Write into a reusable buffer and return the number of bytes written."""
        return _write_into(buffer, offset, _LOCATION.size, self._pack_into)

    def _pack_into(self, wire: memoryview, offset: int) -> None:
        _LOCATION.pack_into(wire, offset, self.x_m, self.y_m, self.z_m)

    @classmethod
    def decode(cls, data: _Buffer) -> _Self:
        wire = _require_size(data, _LOCATION)
        return cls(*_LOCATION.unpack(wire))


_BINARY32: _Final = _Struct(">f")
_ORIENTATION: _Final = _Struct(">fff")


def _as_binary32(value: float) -> float:
    """Use the same narrowing as the pure-Python wire codec."""
    return _BINARY32.unpack(_BINARY32.pack(value))[0]


@_dataclass(frozen=True, slots=True)
class Orientation:
    """RPR Z/Y/X Euler angles in radians; rounds once to the binary32 field type."""

    wire_size: _ClassVar[int] = _ORIENTATION.size

    psi_rad: float
    theta_rad: float
    phi_rad: float

    def __post_init__(self) -> None:
        for name in ("psi_rad", "theta_rad", "phi_rad"):
            value = getattr(self, name)
            object.__setattr__(self, name, _as_binary32(value))

    def encode(self) -> bytes:
        return _ORIENTATION.pack(self.psi_rad, self.theta_rad, self.phi_rad)

    def encode_into(self, buffer: _Buffer, offset: int = 0) -> int:
        """Write into a reusable buffer and return the number of bytes written."""
        return _write_into(buffer, offset, _ORIENTATION.size, self._pack_into)

    def _pack_into(self, wire: memoryview, offset: int) -> None:
        _ORIENTATION.pack_into(wire, offset, self.psi_rad, self.theta_rad, self.phi_rad)

    @classmethod
    def decode(cls, data: _Buffer) -> _Self:
        wire = _require_size(data, _ORIENTATION)
        return cls(*_ORIENTATION.unpack(wire))
