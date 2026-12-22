"""Immutable exact-name lookup for the pinned RPR FOM declarations."""

from dataclasses import dataclass as _dataclass
from functools import cache as _cache
from importlib.resources import files as _files

__all__ = [
    "Symbol",
    "lookup",
    "symbols",
]


@_dataclass(frozen=True, slots=True)
class Symbol:
    key: str
    modules: tuple[str, ...]
    detail: str | None
    codec: str | None


@_cache
def _index() -> dict[str, Symbol]:
    result: dict[str, Symbol] = {}
    for row in (
        _files("rpr3").joinpath("_data")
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
    return result


@_cache
def symbols() -> tuple[Symbol, ...]:
    """Return the catalog in stable lexicographic key order."""
    return tuple(_index().values())


def lookup(key: str) -> Symbol | None:
    """Exact match only: no case-folding, fuzzy search, or aliases."""
    return _index().get(key)
