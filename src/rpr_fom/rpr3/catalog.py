"""Immutable exact-name lookup for the pinned RPR FOM declarations."""

from collections.abc import Mapping
from dataclasses import dataclass
from functools import cache
from importlib.resources import files
from types import MappingProxyType

__all__ = [
    "Symbol",
    "lookup",
    "symbols",
]


@dataclass(frozen=True, slots=True)
class Symbol:
    """A qualified declaration with its source modules and available codec."""
    key: str
    modules: tuple[str, ...]
    detail: str | None
    codec: str | None


@cache
def _index() -> Mapping[str, Symbol]:
    result: dict[str, Symbol] = {}
    for row in (
        files("rpr_fom.rpr3").joinpath("_data")
        .joinpath("catalog.tsv")
        .read_text(encoding="utf-8")
        .splitlines()
    ):
        key, modules, detail, codec = row.split("\t")
        result[key] = Symbol(
            key,
            tuple(modules.split(",")),
            None if detail == "-" else detail,
            None if codec == "-" else codec,
        )
    return MappingProxyType(result)


@cache
def symbols() -> tuple[Symbol, ...]:
    """Return the catalog in stable lexicographic key order."""
    return tuple(_index().values())


def lookup(key: str) -> Symbol | None:
    """Exact match only: no case-folding, fuzzy search, or aliases."""
    return _index().get(key)
