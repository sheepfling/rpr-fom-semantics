"""Small RPR FOM 3.0 semantic values and standalone fixed-record codecs."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Buffer
from dataclasses import dataclass
from operator import index
from struct import Struct
from types import TracebackType
from typing import ClassVar, Final, Self

from ._enum_values import enum_or_int
from .enums import CountryEnum16

__all__: Final = [
    "DecodeError",
    "EncodeBuffer",
    "EntityIdentifier",
    "EntityType",
    "FederateIdentifier",
    "FixedRecord",
    "Location",
    "Orientation",
]


class DecodeError(ValueError):
    """The input did not represent a supported semantic value."""

    code: Final[str]

    def __init__(self, code: str) -> None:
        """Store the machine-readable failure code in code and as the exception message."""
        self.code = code
        super().__init__(code)


def _uint(value: int, size: int, field: str) -> None:
    if type(value) is not int or not 0 <= value < 2**size:
        raise ValueError(f"{field} must be an unsigned {size}-bit integer")


def _view(data: Buffer) -> memoryview:
    return data if type(data) is memoryview else memoryview(data)


def _wire_view(data: Buffer) -> memoryview:
    """Normalize a contiguous buffer to a one-dimensional byte view without copying."""
    view = _view(data)
    if not view.c_contiguous:
        raise DecodeError("non_contiguous_buffer")
    if view.ndim == 1 and view.format == "B":
        return view
    return view.cast("B")


def _writable_view(view: memoryview) -> memoryview:
    if view.readonly:
        raise TypeError("encode_into requires a writable buffer")
    if not view.c_contiguous:
        raise ValueError("encode_into requires a C-contiguous buffer")
    if view.ndim == 1 and view.format == "B":
        return view
    return view.cast("B")


class EncodeBuffer:
    """Reuse one writable byte view for a batch of fixed-width records.

    Use a context manager or call close() to release the view. The exporter
    may disallow resizing until then. A caller's own view remains independent.
    """

    __slots__ = ("_wire",)

    def __init__(self, buffer: Buffer) -> None:
        """Acquire a writable C-contiguous buffer without copying its contents."""
        original = memoryview(buffer)
        try:
            self._wire = _writable_view(original)
        except BaseException:
            original.release()
            raise
        if self._wire is not original:
            original.release()

    def __enter__(self) -> Self:
        """Return this writer for the duration of a batch."""
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Release the view even when a write fails."""
        self.close()

    def close(self) -> None:
        """Release this writer's view. Repeated calls are safe."""
        self._wire.release()

    def write(self, record: FixedRecord, offset: int = 0) -> int:
        """Write at a byte offset and return the number of bytes written.

        The offset defaults to zero on every call. A closed writer or an
        out-of-bounds region raises ValueError. A field error can leave the
        requested region partially written.
        """
        if type(offset) is not int:
            offset = index(offset)
        return record._write(self._wire, offset)


class FixedRecord(ABC):
    """Base of the fixed-width RPR records accepted by EncodeBuffer.

    Construct a concrete record such as Location. The writer uses its
    declared layout even when a subclass overrides the public wire_size.
    """

    __slots__ = ()
    wire_size: ClassVar[int]
    _wire_size: ClassVar[int]

    @abstractmethod
    def _pack_into(self, wire: memoryview, offset: int, /) -> None:
        """Pack fields into a previously checked region."""

    def _write(self, wire: memoryview, offset: int) -> int:
        size = self._wire_size
        if offset < 0 or offset > len(wire) - size:
            raise ValueError("encode_into record region is outside the buffer")
        self._pack_into(wire, offset)
        return size

    def encode_into(self, buffer: Buffer, offset: int = 0) -> int:
        """Write into a writable C-contiguous buffer and return the byte count."""
        if type(offset) is not int:
            offset = index(offset)
        original = _view(buffer)
        view = original
        try:
            view = _writable_view(original)
            return self._write(view, offset)
        finally:
            if view is not original:
                view.release()
            if original is not buffer:
                original.release()


def _require_size(value: Buffer, record: Struct) -> memoryview:
    view = _wire_view(value)
    if len(view) != record.size:
        raise DecodeError("wrong_size")
    return view


_FEDERATE_ID: Final = Struct(">HH")
_ID: Final = Struct(">HHH")
_TYPE: Final = Struct(">BBHBBBB")
_LOCATION: Final = Struct(">ddd")


@dataclass(frozen=True, slots=True)
class FederateIdentifier:
    """Site and application identifiers, each an unsigned 16-bit value."""

    wire_size: ClassVar[int] = _FEDERATE_ID.size

    site_id: int
    application_id: int

    def __post_init__(self) -> None:
        """Check both identifier components against their wire widths."""
        _uint(self.site_id, 16, "site_id")
        _uint(self.application_id, 16, "application_id")


@dataclass(frozen=True, slots=True)
class EntityIdentifier(FixedRecord):
    """An unsigned 16-bit entity number scoped to its originating federate."""

    wire_size: ClassVar[int] = _ID.size
    _wire_size = wire_size

    federate: FederateIdentifier
    entity_number: int

    def __post_init__(self) -> None:
        """Reject entity numbers outside the unsigned 16-bit range."""
        _uint(self.entity_number, 16, "entity_number")

    def encode(self) -> bytes:
        """Pack the record in big-endian wire order."""
        return _ID.pack(
            self.federate.site_id, self.federate.application_id, self.entity_number
        )

    def _pack_into(self, wire: memoryview, offset: int) -> None:
        _ID.pack_into(
            wire,
            offset,
            self.federate.site_id,
            self.federate.application_id,
            self.entity_number,
        )

    @classmethod
    def decode(cls, data: Buffer) -> Self:
        """Read one complete record, raising DecodeError on a size mismatch."""
        wire = _require_size(data, _ID)
        site, app, number = _ID.unpack(wire)
        return cls(FederateIdentifier(site, app), number)


@dataclass(frozen=True, slots=True)
class EntityType(FixedRecord):
    """RPR classification retaining unknown country codes for lossless forwarding."""

    wire_size: ClassVar[int] = _TYPE.size
    _wire_size = wire_size

    kind: int
    domain: int
    country_code: CountryEnum16 | int
    category: int
    subcategory: int
    specific: int
    extra: int

    def __post_init__(self) -> None:
        """Check field widths and resolve recognized country codes to enum members."""
        _uint(self.kind, 8, "kind")
        _uint(self.domain, 8, "domain")
        _uint(self.category, 8, "category")
        _uint(self.subcategory, 8, "subcategory")
        _uint(self.specific, 8, "specific")
        _uint(self.extra, 8, "extra")
        country = self.country_code
        raw_country = int(country) if isinstance(country, CountryEnum16) else country
        _uint(raw_country, 16, "country_code")
        object.__setattr__(
            self, "country_code", enum_or_int(CountryEnum16, raw_country)
        )

    def encode(self) -> bytes:
        """Pack the record in big-endian wire order."""
        return _TYPE.pack(
            self.kind,
            self.domain,
            self.country_code,
            self.category,
            self.subcategory,
            self.specific,
            self.extra,
        )

    def _pack_into(self, wire: memoryview, offset: int) -> None:
        _TYPE.pack_into(
            wire,
            offset,
            self.kind,
            self.domain,
            self.country_code,
            self.category,
            self.subcategory,
            self.specific,
            self.extra,
        )

    @classmethod
    def decode(cls, data: Buffer) -> Self:
        """Read one complete record, raising DecodeError on a size mismatch."""
        wire = _require_size(data, _TYPE)
        return cls(*_TYPE.unpack(wire))


@dataclass(frozen=True, slots=True)
class Location(FixedRecord):
    """Cartesian meters; the enclosing attribute/use declares the reference system."""

    wire_size: ClassVar[int] = _LOCATION.size
    _wire_size = wire_size

    x_m: float
    y_m: float
    z_m: float

    def encode(self) -> bytes:
        """Pack the record in big-endian wire order."""
        return _LOCATION.pack(self.x_m, self.y_m, self.z_m)

    def _pack_into(self, wire: memoryview, offset: int) -> None:
        _LOCATION.pack_into(wire, offset, self.x_m, self.y_m, self.z_m)

    @classmethod
    def decode(cls, data: Buffer) -> Self:
        """Read one complete record, raising DecodeError on a size mismatch."""
        wire = _require_size(data, _LOCATION)
        return cls(*_LOCATION.unpack(wire))


_BINARY32: Final = Struct(">f")
_ORIENTATION: Final = Struct(">fff")


def _as_binary32(value: float) -> float:
    """Use the same narrowing as the pure-Python wire codec."""
    return _BINARY32.unpack(_BINARY32.pack(value))[0]


@dataclass(frozen=True, slots=True)
class Orientation(FixedRecord):
    """RPR Z/Y/X Euler angles in radians; rounds once to the binary32 field type."""

    wire_size: ClassVar[int] = _ORIENTATION.size
    _wire_size = wire_size

    psi_rad: float
    theta_rad: float
    phi_rad: float

    def __post_init__(self) -> None:
        """Round each angle to its binary32 wire precision."""
        object.__setattr__(self, "psi_rad", _as_binary32(self.psi_rad))
        object.__setattr__(self, "theta_rad", _as_binary32(self.theta_rad))
        object.__setattr__(self, "phi_rad", _as_binary32(self.phi_rad))

    def encode(self) -> bytes:
        """Pack the record in big-endian wire order."""
        return _ORIENTATION.pack(self.psi_rad, self.theta_rad, self.phi_rad)

    def _pack_into(self, wire: memoryview, offset: int) -> None:
        _ORIENTATION.pack_into(wire, offset, self.psi_rad, self.theta_rad, self.phi_rad)

    @classmethod
    def decode(cls, data: Buffer) -> Self:
        """Read one complete record, raising DecodeError on a size mismatch."""
        wire = _require_size(data, _ORIENTATION)
        return cls(*_ORIENTATION.unpack(wire))
