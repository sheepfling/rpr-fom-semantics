"""Explicit-path ctypes adapter for the RPR semantic C ABI."""

from __future__ import annotations

from collections.abc import Buffer as _Buffer
from ctypes import CDLL as _CDLL
from ctypes import POINTER as _POINTER
from ctypes import Structure as _Structure
from ctypes import byref as _byref
from ctypes import c_double as _c_double
from ctypes import c_float as _c_float
from ctypes import c_int32 as _c_int32
from ctypes import c_size_t as _c_size_t
from ctypes import c_uint8 as _c_uint8
from ctypes import c_uint16 as _c_uint16
from ctypes import sizeof as _sizeof
from pathlib import Path as _Path
from typing import Final as _Final
from typing import TypeVar as _TypeVar

from . import DecodeError as _DecodeError
from . import EntityIdentifier as _EntityIdentifier
from . import EntityType as _EntityType
from . import FederateIdentifier as _FederateIdentifier
from . import Location as _Location
from . import Orientation as _Orientation
from . import _wire_view

__all__ = [
    "CAbi",
    "CEntityIdentifier",
    "CEntityType",
    "CFederateIdentifier",
    "CLocation",
    "COrientation",
]


class CFederateIdentifier(_Structure):
    site_id: int
    application_id: int
    _fields_ = [("site_id", _c_uint16), ("application_id", _c_uint16)]


class CEntityIdentifier(_Structure):
    federate: CFederateIdentifier
    entity_number: int
    _fields_ = [("federate", CFederateIdentifier), ("entity_number", _c_uint16)]


class CEntityType(_Structure):
    kind: int
    domain: int
    country_code: int
    category: int
    subcategory: int
    specific: int
    extra: int
    _fields_ = [
        ("kind", _c_uint8),
        ("domain", _c_uint8),
        ("country_code", _c_uint16),
        ("category", _c_uint8),
        ("subcategory", _c_uint8),
        ("specific", _c_uint8),
        ("extra", _c_uint8),
    ]


class CLocation(_Structure):
    x_m: float
    y_m: float
    z_m: float
    _fields_ = [("x_m", _c_double), ("y_m", _c_double), ("z_m", _c_double)]


class COrientation(_Structure):
    psi_rad: float
    theta_rad: float
    phi_rad: float
    _fields_ = [("psi_rad", _c_float), ("theta_rad", _c_float), ("phi_rad", _c_float)]


_Record = _TypeVar("_Record", bound=_Structure)
_NATIVE_LAYOUTS: _Final[tuple[tuple[str, type[_Structure], int], ...]] = (
    ("entity_identifier", CEntityIdentifier, 6),
    ("entity_type", CEntityType, 8),
    ("location", CLocation, 24),
    ("orientation", COrientation, 12),
)
_STATUS: _Final = {
    1: "null_argument",
    2: "wrong_size",
}


class CAbi:
    """Call the native codecs without exposing C++ or retaining pointers."""

    def __init__(self, library: _Path) -> None:
        self._encoders = {}
        self._decoders = {}
        self._dll = _CDLL(str(library.resolve(strict=True)))
        for name, record, size in _NATIVE_LAYOUTS:
            if _sizeof(record) != size:
                raise RuntimeError(f"unsupported native layout for {name}")
            self._bind(name, record, f"rpr3_encode_{name}", f"rpr3_decode_{name}")

    def _bind(
        self, name: str, record: type[_Structure], encode_symbol: str, decode_symbol: str
    ) -> None:
        encode = getattr(self._dll, encode_symbol)
        encode.argtypes = [_POINTER(record), _POINTER(_c_uint8), _c_size_t]
        encode.restype = _c_int32
        decode = getattr(self._dll, decode_symbol)
        decode.argtypes = [_POINTER(_c_uint8), _c_size_t, _POINTER(record)]
        decode.restype = _c_int32
        self._encoders[name] = encode
        self._decoders[name] = decode

    @staticmethod
    def _check(status: int) -> None:
        if status != 0:
            raise _DecodeError(_STATUS.get(status, f"native_status_{status}"))

    def _encode(self, name: str, value: _Structure, size: int) -> bytes:
        out = (_c_uint8 * size)()
        function = self._encoders[name]
        self._check(function(_byref(value), out, size))
        return bytes(out)

    def _decode(
        self, name: str, data: _Buffer, record: type[_Record], size: int
    ) -> _Record:
        wire = _wire_view(data)
        if len(wire) != size:
            raise _DecodeError("wrong_size")
        raw = (_c_uint8 * size).from_buffer_copy(wire)
        out = record()
        function = self._decoders[name]
        self._check(function(raw, size, _byref(out)))
        return out

    def encode(
        self, value: _EntityIdentifier | _EntityType | _Location | _Orientation
    ) -> bytes:
        if isinstance(value, _EntityIdentifier):
            nested = CFederateIdentifier(
                value.federate.site_id, value.federate.application_id
            )
            return self._encode(
                "entity_identifier",
                CEntityIdentifier(nested, value.entity_number),
                _EntityIdentifier.wire_size,
            )
        if isinstance(value, _EntityType):
            raw = CEntityType(
                value.kind,
                value.domain,
                value.country_code,
                value.category,
                value.subcategory,
                value.specific,
                value.extra,
            )
            return self._encode("entity_type", raw, _EntityType.wire_size)
        if isinstance(value, _Location):
            return self._encode(
                "location",
                CLocation(value.x_m, value.y_m, value.z_m),
                _Location.wire_size,
            )
        if isinstance(value, _Orientation):
            return self._encode(
                "orientation",
                COrientation(value.psi_rad, value.theta_rad, value.phi_rad),
                _Orientation.wire_size,
            )
        raise TypeError(f"unsupported record: {type(value).__name__}")

    def decode_entity_identifier(self, data: _Buffer) -> _EntityIdentifier:
        raw = self._decode(
            "entity_identifier", data, CEntityIdentifier, _EntityIdentifier.wire_size
        )
        return _EntityIdentifier(
            _FederateIdentifier(raw.federate.site_id, raw.federate.application_id),
            raw.entity_number,
        )

    def decode_entity_type(self, data: _Buffer) -> _EntityType:
        raw = self._decode("entity_type", data, CEntityType, _EntityType.wire_size)
        return _EntityType(
            raw.kind,
            raw.domain,
            raw.country_code,
            raw.category,
            raw.subcategory,
            raw.specific,
            raw.extra,
        )

    def decode_location(self, data: _Buffer) -> _Location:
        raw = self._decode("location", data, CLocation, _Location.wire_size)
        return _Location(raw.x_m, raw.y_m, raw.z_m)

    def decode_orientation(self, data: _Buffer) -> _Orientation:
        raw = self._decode("orientation", data, COrientation, _Orientation.wire_size)
        return _Orientation(raw.psi_rad, raw.theta_rad, raw.phi_rad)
