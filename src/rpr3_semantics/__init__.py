"""Small RPR FOM 3.0 semantic values and standalone fixed-record codecs."""

from dataclasses import dataclass
from math import isfinite
from struct import Struct

__all__ = [
    "DecodeError",
    "EntityIdentifier",
    "EntityType",
    "FederateIdentifier",
    "Location",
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


_ID = Struct(">HHH")
_TYPE = Struct(">BBHBBBB")
_LOCATION = Struct(">ddd")


@dataclass(frozen=True, slots=True)
class FederateIdentifier:
    site_id: int
    application_id: int

    def __post_init__(self) -> None:
        _uint(self.site_id, 16, "site_id")
        _uint(self.application_id, 16, "application_id")


@dataclass(frozen=True, slots=True)
class EntityIdentifier:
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

    x_m: float
    y_m: float
    z_m: float

    def __post_init__(self) -> None:
        if not all(isfinite(value) for value in (self.x_m, self.y_m, self.z_m)):
            raise DecodeError("nonfinite_location")

    def encode(self) -> bytes:
        return _LOCATION.pack(self.x_m, self.y_m, self.z_m)

    @classmethod
    def decode(cls, data: bytes) -> "Location":
        _require_size(data, _LOCATION)
        return cls(*_LOCATION.unpack(data))
