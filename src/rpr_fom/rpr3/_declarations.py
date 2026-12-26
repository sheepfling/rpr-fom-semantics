"""Annex A declarations shared by registry queries, schemas and wire codecs."""

from collections.abc import Mapping
from dataclasses import dataclass
from functools import cache
from types import MappingProxyType

from . import keys
from ._resources import open_table


@dataclass(frozen=True, slots=True)
class Entry:
    """One Annex A declaration with its source modules and wire metadata."""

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
        """Return the declaration category preceding the registry key separator."""
        return self.key.partition(":")[0]


@cache
def _index() -> Mapping[str, Entry]:
    out: dict[str, Entry] = {}
    with open_table("registry.tsv") as stream:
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
                key=key,
                name=name,
                modules=tuple(mods.split(",")) if mods else (),
                owner=owner,
                datatype=datatype,
                selectors=tuple(selectors.split(",")) if selectors else (),
                literal=literal,
                encoding=encoding,
                cardinality=cardinality,
                codec=codec,
                ordinal=int(ordinal),
            )
    return MappingProxyType(out)


@cache
def _children() -> Mapping[str, tuple[Entry, ...]]:
    grouped: dict[str, list[Entry]] = {}
    for entry in _index().values():
        if entry.owner:
            grouped.setdefault(entry.owner, []).append(entry)
    return MappingProxyType(
        {
            owner: tuple(sorted(items, key=lambda item: (item.ordinal, item.key)))
            for owner, items in grouped.items()
        }
    )


@cache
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
    if isinstance(class_key, (keys.ObjectClass, keys.InteractionClass)):
        class_key = class_key.registry_key
    scope = lookup(class_key)
    if scope is None or scope.kind not in {"object_class", "interaction_class"}:
        return ()
    return _effective_members(scope)


@cache
def _effective_members(scope: Entry) -> tuple[Entry, ...]:
    kind = "attribute" if scope.kind == "object_class" else "parameter"
    members: dict[str, Entry] = {}
    while True:
        for entry in children(scope.key):
            if entry.kind == kind:
                members.setdefault(entry.name, entry)
        if not scope.owner:
            break
        scope = _index()[scope.owner]
    return tuple(members.values())


def find_class_member(class_key: str, local_name: str) -> Entry | None:
    """Look up an effective attribute or parameter without copying its declaration."""
    return next(
        (item for item in effective_members(class_key) if item.name == local_name), None
    )


@cache
def variant_arms(key: str) -> Mapping[int, Entry]:
    return MappingProxyType(
        {
            int(_index()[selector].literal): arm
            for arm in children(key)
            for selector in arm.selectors
        }
    )
