"""Exact Annex A declaration and reference lookup. No RTI behavior."""

from __future__ import annotations

from collections.abc import Buffer
from dataclasses import dataclass
from functools import cache

from . import dynamic, scalar_arrays, scalars, static_record_arrays
from ._resources import open_table

__all__ = [
    "Datatype",
    "Entry",
    "children",
    "datatype",
    "effective_members",
    "entries",
    "find_class_member",
    "lookup",
    "search",
]


@dataclass(frozen=True, slots=True)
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


@cache
def _index() -> dict[str, Entry]:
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


@cache
def _children() -> dict[str, tuple[Entry, ...]]:
    grouped: dict[str, list[Entry]] = {}
    for entry in _index().values():
        if entry.owner:
            grouped.setdefault(entry.owner, []).append(entry)
    return {
        owner: tuple(sorted(items, key=lambda item: (item.ordinal, item.key)))
        for owner, items in grouped.items()
    }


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


@cache
def _datatypes() -> dict[str, Entry]:
    kinds = {"basic", "simple", "enum", "array", "fixed_record", "variant_record"}
    return {entry.key: entry for entry in entries() if entry.kind in kinds}


def search(query: str, *, kind: str | None = None) -> tuple[Entry, ...]:
    """Find Annex A datatypes by case-insensitive name or key substring.

    An empty query lists all declarations of the requested datatype kind.
    Results retain the registry's stable key order.
    """
    text = query.strip().casefold()
    return tuple(
        entry
        for entry in _datatypes().values()
        if (kind is None or entry.kind == kind) and text in entry.key.casefold()
    )


def datatype(name: str) -> Datatype:
    """Resolve an exact Annex A datatype name or key. Never guess a partial match."""
    types = _datatypes()
    if name in types:
        return Datatype(types[name])
    matches = [entry for entry in types.values() if entry.name == name]
    if len(matches) == 1:
        return Datatype(matches[0])
    if matches:
        keys = ", ".join(entry.key for entry in matches)
        raise ValueError(f"Ambiguous datatype {name!r}. Use one of {keys}")
    raise KeyError(f"Unknown Annex A datatype {name!r}. Try registry.search({name!r})")


def _standalone_type(name: str) -> type:
    import rpr3

    from . import array_records, composite_records, records

    # The typed APIs omit the XML Struct suffix, including before Array.
    class_name = name.removesuffix("Struct").replace("StructArray", "Array")
    for module in (rpr3, records, composite_records, array_records):
        if class_name in module.__all__:
            return getattr(module, class_name)
    raise LookupError(f"No public standalone codec for {name}")


@dataclass(frozen=True, slots=True)
class Datatype:
    """One Annex A declaration with its dynamic and optional named codec."""

    entry: Entry

    @property
    def key(self) -> str:
        return self.entry.key

    @property
    def fields(self) -> tuple[Entry, ...]:
        """Fixed-record fields in wire order. Other kinds have no fixed fields."""
        return children(self.key) if self.entry.kind == "fixed_record" else ()

    @property
    def wire_size(self) -> int | None:
        """Constant encoded size in bytes, or None for a variable layout."""
        return dynamic._fixed_size(self.key)

    @property
    def named_codec(
        self,
    ) -> (
        type
        | scalars.Scalar
        | scalar_arrays.Array
        | static_record_arrays.RecordArray
        | None
    ):
        """Dedicated record class or codec object, if one exists."""
        match self.entry.codec:
            case "standalone":
                return _standalone_type(self.entry.name)
            case "static_record":
                from .static_records import CODECS

                return CODECS[self.key]
            case "scalar":
                return scalars.codecs()[self.key]
            case "scalar_array":
                return scalar_arrays.codecs()[self.key]
            case "static_record_array":
                return static_record_arrays.codecs()[self.key]
            case _:
                return None

    @property
    def python_type(self) -> type | None:
        """Named record, array wrapper or enum class, when available."""
        if self.entry.kind == "enum":
            from . import enums

            return getattr(enums, self.entry.name)
        codec = self.named_codec
        return codec if isinstance(codec, type) else None

    def encode(
        self,
        value: dynamic.Value,
        *,
        node_limit: int = 1_000_000,
        profile: dynamic.Profile = dynamic.Profile.RPR_3_0,
    ) -> bytes:
        """Encode a dynamic value, using ordered tuples for records and arrays."""
        return dynamic.encode(self.key, value, node_limit=node_limit, profile=profile)

    def decode(
        self,
        data: Buffer,
        *,
        node_limit: int = 1_000_000,
        profile: dynamic.Profile = dynamic.Profile.RPR_3_0,
    ) -> dynamic.Value:
        """Decode to the same representation as dynamic.decode."""
        return dynamic.decode(self.key, data, node_limit=node_limit, profile=profile)
