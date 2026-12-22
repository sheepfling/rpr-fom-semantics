"""Exact Annex A declaration and reference lookup. No RTI behavior."""

from dataclasses import dataclass as _dataclass
from functools import cache as _cache

from ._resources import open_table as _open_table

__all__ = [
    "Entry",
    "children",
    "effective_members",
    "entries",
    "find_class_member",
    "lookup",
]


@_dataclass(frozen=True, slots=True)
class Entry:
    key: str
    name: str
    modules: tuple[str, ...]
    owner: str
    datatype: str
    selectors: tuple[str, ...]
    literal: str
    encoding: str
    cardinality: str
    codec: str
    ordinal: int

    @property
    def kind(self) -> str:
        return self.key.partition(":")[0]


@_cache
def _index() -> dict[str, Entry]:
    out: dict[str, Entry] = {}
    with _open_table("registry.tsv") as stream:
        for line in stream:
            (
                key,
                name,
                mods,
                owner,
                datatype,
                selectors,
                literal,
                encoding,
                cardinality,
                codec,
                ordinal,
            ) = line.rstrip("\n").split("\t")
            out[key] = Entry(
                key,
                name,
                tuple(mods.split(",")) if mods else (),
                owner,
                datatype,
                tuple(selectors.split(",")) if selectors else (),
                literal,
                encoding,
                cardinality,
                codec,
                int(ordinal),
            )
    return out


@_cache
def _children() -> dict[str, tuple[Entry, ...]]:
    grouped: dict[str, list[Entry]] = {}
    for entry in _index().values():
        if entry.owner:
            grouped.setdefault(entry.owner, []).append(entry)
    return {
        owner: tuple(sorted(items, key=lambda item: (item.ordinal, item.key)))
        for owner, items in grouped.items()
    }


@_cache
def entries() -> tuple[Entry, ...]:
    """All declaration keys, in stable key order."""
    return tuple(_index().values())


def lookup(key: str) -> Entry | None:
    """An exact declaration key, such as fixed_record:LocationStruct."""
    return _index().get(key)


def children(owner: str) -> tuple[Entry, ...]:
    """Direct children in declaration order, with classes first by key."""
    return _children().get(owner, ())


def effective_members(class_key: str) -> tuple[Entry, ...]:
    """Declared then inherited members; nearest class wins on duplicate names."""
    scope = lookup(class_key)
    if scope is None or scope.kind not in {"object_class", "interaction_class"}:
        return ()
    kind = "attribute" if scope.kind == "object_class" else "parameter"
    members: dict[str, Entry] = {}
    while scope is not None:
        for entry in children(scope.key):
            if entry.kind == kind:
                members.setdefault(entry.name, entry)
        scope = lookup(scope.owner) if scope.owner else None
    return tuple(members.values())


def find_class_member(class_key: str, local_name: str) -> Entry | None:
    """Look up an effective attribute or parameter without copying its declaration."""
    return next(
        (item for item in effective_members(class_key) if item.name == local_name), None
    )
