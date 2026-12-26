"""Find the closed subset of HLA fixed records with constant wire sizes."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class Scalar:
    code: str
    native: str
    bits: str
    ctypes: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Field:
    name: str
    offset: int
    scalar: Scalar


@dataclass(frozen=True, slots=True, kw_only=True)
class Record:
    name: str
    fields: tuple[Field, ...]
    fmt: str
    alignment: int
    width: int
