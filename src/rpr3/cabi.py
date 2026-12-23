"""Explicit-path ctypes adapter for the RPR semantic C ABI."""

from __future__ import annotations

from collections.abc import Buffer, Callable
from ctypes import (
    CDLL,
    POINTER,
    Structure,
    byref,
    c_double,
    c_float,
    c_int32,
    c_size_t,
    c_uint8,
    c_uint16,
    sizeof,
)
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Final

from . import (
    DecodeError,
    EntityIdentifier,
    EntityType,
    FederateIdentifier,
    Location,
    Orientation,
    _wire_view,
)

__all__ = [
    "CAbi",
    "CEntityIdentifier",
    "CEntityType",
    "CFederateIdentifier",
    "CLocation",
    "COrientation",
]


class CFederateIdentifier(Structure):
    """Native FederateIdentifier layout for the RPR C ABI."""

    site_id: int
    application_id: int
    _fields_ = [("site_id", c_uint16), ("application_id", c_uint16)]


class CEntityIdentifier(Structure):
    """Native EntityIdentifier layout for the RPR C ABI."""

    federate: CFederateIdentifier
    entity_number: int
    _fields_ = [("federate", CFederateIdentifier), ("entity_number", c_uint16)]


class CEntityType(Structure):
    """Native EntityType layout for the RPR C ABI."""

    kind: int
    domain: int
    country_code: int
    category: int
    subcategory: int
    specific: int
    extra: int
    _fields_ = [
        ("kind", c_uint8),
        ("domain", c_uint8),
        ("country_code", c_uint16),
        ("category", c_uint8),
        ("subcategory", c_uint8),
        ("specific", c_uint8),
        ("extra", c_uint8),
    ]


class CLocation(Structure):
    """Native Location layout for the RPR C ABI."""

    x_m: float
    y_m: float
    z_m: float
    _fields_ = [("x_m", c_double), ("y_m", c_double), ("z_m", c_double)]


class COrientation(Structure):
    """Native Orientation layout for the RPR C ABI."""

    psi_rad: float
    theta_rad: float
    phi_rad: float
    _fields_ = [("psi_rad", c_float), ("theta_rad", c_float), ("phi_rad", c_float)]


@dataclass(frozen=True, slots=True, kw_only=True)
class _NativeLayout:
    name: str
    record: type[Structure]
    size: int


_NATIVE_LAYOUTS: Final = (
    _NativeLayout(name="entity_identifier", record=CEntityIdentifier, size=6),
    _NativeLayout(name="entity_type", record=CEntityType, size=8),
    _NativeLayout(name="location", record=CLocation, size=24),
    _NativeLayout(name="orientation", record=COrientation, size=12),
)
_STATUS: Final = MappingProxyType(
    {
        1: "null_argument",
        2: "wrong_size",
    }
)


class CAbi:
    """Call the native codecs without exposing C++ or retaining pointers."""

    def __init__(self, library: Path) -> None:
        """Load the library at the given path and check native record sizes."""
        self._encoders: dict[str, Callable[..., int]] = {}
        self._decoders: dict[str, Callable[..., int]] = {}
        self._dll = CDLL(str(library.resolve(strict=True)))
        for layout in _NATIVE_LAYOUTS:
            name = layout.name
            if sizeof(layout.record) != layout.size:
                raise RuntimeError(f"unsupported native layout for {name}")
            self._bind(
                name, layout.record, f"rpr3_encode_{name}", f"rpr3_decode_{name}"
            )

    def _bind(
        self, name: str, record: type[Structure], encode_symbol: str, decode_symbol: str
    ) -> None:
        encode = getattr(self._dll, encode_symbol)
        encode.argtypes = [POINTER(record), POINTER(c_uint8), c_size_t]
        encode.restype = c_int32
        decode = getattr(self._dll, decode_symbol)
        decode.argtypes = [POINTER(c_uint8), c_size_t, POINTER(record)]
        decode.restype = c_int32
        self._encoders[name] = encode
        self._decoders[name] = decode

    @staticmethod
    def _check(status: int) -> None:
        if status != 0:
            raise DecodeError(_STATUS.get(status, f"native_status_{status}"))

    def _encode(self, name: str, value: Structure, size: int) -> bytes:
        out = (c_uint8 * size)()
        function = self._encoders[name]
        self._check(function(byref(value), out, size))
        return bytes(out)

    def _decode[Record: Structure](
        self, name: str, data: Buffer, record: type[Record], size: int
    ) -> Record:
        wire = _wire_view(data)
        if len(wire) != size:
            raise DecodeError("wrong_size")
        raw = (c_uint8 * size).from_buffer_copy(wire)
        out = record()
        function = self._decoders[name]
        self._check(function(raw, size, byref(out)))
        return out

    def encode(
        self, value: EntityIdentifier | EntityType | Location | Orientation
    ) -> bytes:
        """Encode a supported semantic record using the native library."""
        match value:
            case EntityIdentifier():
                nested = CFederateIdentifier(
                    value.federate.site_id, value.federate.application_id
                )
                return self._encode(
                    "entity_identifier",
                    CEntityIdentifier(nested, value.entity_number),
                    EntityIdentifier.wire_size,
                )
            case EntityType():
                raw = CEntityType(
                    value.kind,
                    value.domain,
                    value.country_code,
                    value.category,
                    value.subcategory,
                    value.specific,
                    value.extra,
                )
                return self._encode("entity_type", raw, EntityType.wire_size)
            case Location():
                return self._encode(
                    "location",
                    CLocation(value.x_m, value.y_m, value.z_m),
                    Location.wire_size,
                )
            case Orientation():
                return self._encode(
                    "orientation",
                    COrientation(value.psi_rad, value.theta_rad, value.phi_rad),
                    Orientation.wire_size,
                )
        raise TypeError(f"unsupported record: {type(value).__name__}")

    def decode_entity_identifier(self, data: Buffer) -> EntityIdentifier:
        """Decode the federate and entity number from one native codec input."""
        raw = self._decode(
            "entity_identifier", data, CEntityIdentifier, EntityIdentifier.wire_size
        )
        return EntityIdentifier(
            FederateIdentifier(raw.federate.site_id, raw.federate.application_id),
            raw.entity_number,
        )

    def decode_entity_type(self, data: Buffer) -> EntityType:
        """Decode a classification while retaining unknown country codes."""
        raw = self._decode("entity_type", data, CEntityType, EntityType.wire_size)
        return EntityType(
            raw.kind,
            raw.domain,
            raw.country_code,
            raw.category,
            raw.subcategory,
            raw.specific,
            raw.extra,
        )

    def decode_location(self, data: Buffer) -> Location:
        """Decode three binary64 coordinates in meters."""
        raw = self._decode("location", data, CLocation, Location.wire_size)
        return Location(raw.x_m, raw.y_m, raw.z_m)

    def decode_orientation(self, data: Buffer) -> Orientation:
        """Decode three binary32 angles in radians."""
        raw = self._decode("orientation", data, COrientation, Orientation.wire_size)
        return Orientation(raw.psi_rad, raw.theta_rad, raw.phi_rad)
