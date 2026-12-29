"""Immutable exact-name lookup for the pinned RPR FOM declarations."""

from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from functools import cache
from types import MappingProxyType
from typing import Final

from ._declarations import Entry, entries
from ._selection import NEUTRAL_RECORDS
from ._xml import KINDS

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


_NEUTRAL_ENUMS: Final = frozenset({"CountryEnum16", "DeadReckoningAlgorithmEnum8"})

_NEUTRAL_ATTRIBUTES: Final = frozenset({"EntityType", "EntityIdentifier", "Spatial"})


def catalog_symbols(
    declarations: Iterable[Entry], neutral: frozenset[str]
) -> Iterator[Symbol]:
    """Select the catalog subset of the resolved Annex A declarations."""
    for entry in declarations:
        detail = None
        if (
            entry.kind == "enumerator"
            and entry.owner.partition(":")[2] in _NEUTRAL_ENUMS
        ):
            detail = entry.literal
        elif (entry.kind == "field" and entry.owner.partition(":")[2] in neutral) or (
            entry.owner == "object_class:HLAobjectRoot.BaseEntity"
            and entry.kind == "attribute"
            and entry.name in _NEUTRAL_ATTRIBUTES
        ):
            detail = entry.datatype.partition(":")[2]
        elif (
            entry.kind not in {"module", "object_class", "interaction_class"}
            and entry.kind not in KINDS.values()
        ):
            continue
        yield Symbol(
            key=entry.key,
            modules=entry.modules,
            detail=detail,
            codec=entry.codec or None,
        )


@cache
def _index() -> Mapping[str, Symbol]:
    return MappingProxyType(
        {s.key: s for s in catalog_symbols(entries(), NEUTRAL_RECORDS)}
    )


@cache
def symbols() -> tuple[Symbol, ...]:
    """Return the catalog in stable lexicographic key order."""
    return tuple(_index().values())


def lookup(key: str) -> Symbol | None:
    """Exact match only: no case-folding, fuzzy search, or aliases."""
    return _index().get(key)
