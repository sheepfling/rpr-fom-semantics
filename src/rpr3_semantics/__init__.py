"""Small RPR FOM 3.0 semantic values and standalone fixed-record codecs."""

from dataclasses import dataclass
from math import isfinite
from struct import Struct
from typing import ClassVar

__all__ = [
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


def _require_size(value: bytes, record: Struct) -> None:
    if len(value) != record.size:
        raise DecodeError("wrong_size")


_FEDERATE_ID = Struct(">HH")
_ID = Struct(">HHH")
_TYPE = Struct(">BBHBBBB")
_LOCATION = Struct(">ddd")


@dataclass(frozen=True, slots=True)
class FederateIdentifier:
    wire_size: ClassVar[int] = _FEDERATE_ID.size

    site_id: int
    application_id: int

    def __post_init__(self) -> None:
        _uint(self.site_id, 16, "site_id")
        _uint(self.application_id, 16, "application_id")


@dataclass(frozen=True, slots=True)
class EntityIdentifier:
    wire_size: ClassVar[int] = _ID.size

    federate: FederateIdentifier
    entity_number: int

    def __post_init__(self) -> None:
        _uint(self.entity_number, 16, "entity_number")

    def encode(self) -> bytes:
        return _ID.pack(
            self.federate.site_id, self.federate.application_id, self.entity_number
        )

    @classmethod
    def decode(cls, data: bytes) -> "EntityIdentifier":
        _require_size(data, _ID)
        site, app, number = _ID.unpack(data)
        return cls(FederateIdentifier(site, app), number)


@dataclass(frozen=True, slots=True)
class EntityType:
    wire_size: ClassVar[int] = _TYPE.size

    kind: int
    domain: int
    country_code: int
    category: int
    subcategory: int
    specific: int
    extra: int

    def __post_init__(self) -> None:
        for field in ("kind", "domain", "category", "subcategory", "specific", "extra"):
            _uint(getattr(self, field), 8, field)
        _uint(self.country_code, 16, "country_code")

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

    @classmethod
    def decode(cls, data: bytes) -> "EntityType":
        _require_size(data, _TYPE)
        return cls(*_TYPE.unpack(data))


@dataclass(frozen=True, slots=True)
class Location:
    """Cartesian meters; the enclosing attribute/use declares the reference system."""

    wire_size: ClassVar[int] = _LOCATION.size

    x_m: float
    y_m: float
    z_m: float

    def is_finite(self) -> bool:
        """Optional application check, separate from the wire codec."""
        return all(isfinite(value) for value in (self.x_m, self.y_m, self.z_m))

    def encode(self) -> bytes:
        return _LOCATION.pack(self.x_m, self.y_m, self.z_m)

    @classmethod
    def decode(cls, data: bytes) -> "Location":
        _require_size(data, _LOCATION)
        return cls(*_LOCATION.unpack(data))


_ANGLE = Struct(">f")
_ORIENTATION = Struct(">fff")


@dataclass(frozen=True, slots=True)
class Orientation:
    """RPR Z/Y/X Euler angles in radians; rounds once to the binary32 field type."""

    wire_size: ClassVar[int] = _ORIENTATION.size

    psi_rad: float
    theta_rad: float
    phi_rad: float

    def __post_init__(self) -> None:
        for name in ("psi_rad", "theta_rad", "phi_rad"):
            value = getattr(self, name)
            (rounded,) = _ANGLE.unpack(_ANGLE.pack(value))
            object.__setattr__(self, name, rounded)

    def is_finite(self) -> bool:
        """Optional application check, separate from the wire codec."""
        return all(
            isfinite(value) for value in (self.psi_rad, self.theta_rad, self.phi_rad)
        )

    def encode(self) -> bytes:
        return _ORIENTATION.pack(self.psi_rad, self.theta_rad, self.phi_rad)

    @classmethod
    def decode(cls, data: bytes) -> "Orientation":
        _require_size(data, _ORIENTATION)
        return cls(*_ORIENTATION.unpack(data))
