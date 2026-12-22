"""Exact Annex A declaration and reference lookup. No RTI behavior."""

from __future__ import annotations

from collections.abc import Buffer, Mapping
from dataclasses import dataclass
from functools import cache
from typing import Protocol, cast

from . import dynamic, keys, scalar_arrays, scalars, static_record_arrays
from ._enum_values import enum_or_int
from ._resources import open_table

__all__ = [
    "Datatype",
    "Entry",
    "InteractionClass",
    "NamedValue",
    "ObjectClass",
    "children",
    "datatype",
    "effective_members",
    "entries",
    "find_class_member",
    "interaction_class",
    "lookup",
    "object_class",
    "resolve",
    "search",
    "search_catalog",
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
    if isinstance(class_key, (keys.ObjectClass, keys.InteractionClass)):
        class_key = class_key.registry_key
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


@cache
def _catalog() -> tuple[Entry, ...]:
    kinds = {"object_class", "interaction_class", "attribute", "parameter"}
    return tuple(e for e in entries() if e.kind in kinds or e.key in _datatypes())


def search_catalog(query: str, *, kind: str | None = None) -> tuple[Entry, ...]:
    """Search types, classes and members. Exact names precede substring matches."""
    text = query.strip().casefold()
    matches = (
        e
        for e in _catalog()
        if (kind is None or e.kind == kind) and text in e.key.casefold()
    )
    return tuple(sorted(matches, key=lambda e: (e.name.casefold() != text, e.key)))


def resolve(name: str) -> Entry:
    """Resolve an exact local name, qualified path or key across the catalog."""
    matches = [
        e for e in _catalog() if name in (e.name, e.key, e.key.partition(":")[2])
    ]
    if not matches and "." in name:
        owner, _, member = name.rpartition(".")
        matches = [
            entry
            for scope in _catalog()
            if scope.kind in ("object_class", "interaction_class")
            and owner in (scope.name, scope.key, scope.key.partition(":")[2])
            if (entry := find_class_member(scope.key, member)) is not None
        ]
    if not matches:
        raise KeyError(
            f"Unknown declaration {name!r}. Try registry.search_catalog({name!r})"
        )
    if len(matches) > 1:
        choices = ", ".join(e.key for e in matches)
        raise ValueError(f"Ambiguous name {name!r}. Use a full key from {choices}")
    return matches[0]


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


class _Encodable(Protocol):
    def encode(self) -> bytes: ...


type NamedValue = (
    int
    | float
    | bytes
    | str
    | tuple[NamedValue, ...]
    | list[NamedValue]
    | dict[str, NamedValue]
)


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
    def wire_alignment(self) -> int:
        """Required alignment in bytes within a containing value."""
        return dynamic._layouts()[self.key].align

    @property
    def requires_rpr(self) -> bool:
        return dynamic._layouts()[self.key].requires_rpr

    @property
    def element(self) -> Entry | None:
        """Array element declaration, including external HLA primitives."""
        layout = dynamic._layouts()[self.key]
        return (
            lookup(layout.edges[0][0]) if layout.kind in ("fixed", "counted") else None
        )

    @property
    def count_bounds(self) -> tuple[int, int] | None:
        """Inclusive element counts for an array."""
        if self.element is None:
            return None
        layout = dynamic._layouts()[self.key]
        return layout.low, layout.high

    @property
    def enum_values(self) -> dict[str, int]:
        """Original Annex A labels and their numeric values."""
        if self.entry.kind != "enum":
            return {}
        return {item.name: int(item.literal) for item in children(self.key)}

    @property
    def discriminant(self) -> Entry | None:
        return children(self.key)[0] if self.entry.kind == "variant_record" else None

    @property
    def alternatives(self) -> dict[int, Entry]:
        """Variant arms by numeric selector, including shared arms."""
        if self.entry.kind != "variant_record":
            return {}
        return dict(_arms(self.key))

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
        value: object,
        *,
        node_limit: int = 1_000_000,
        profile: dynamic.Profile = dynamic.Profile.RPR_3_0,
    ) -> bytes:
        """Encode a dynamic value or the corresponding named Python record."""
        if (
            isinstance(value, tuple)
            and value
            and self.entry.codec == "static_record_array"
        ):
            array = static_record_arrays.codecs()[self.key]
            if isinstance(value[0], array.element):
                if len(value) >= node_limit:
                    raise ValueError("limit")
                wire = array.encode(value)
                self.decode(wire, node_limit=node_limit, profile=profile)
                return wire
        if isinstance(value, (int, float, bytes, tuple)):
            return dynamic.encode(
                self.key, value, node_limit=node_limit, profile=profile
            )
        codec = self.named_codec
        if not isinstance(codec, type) or not isinstance(value, codec):
            raise TypeError(
                f"Expected a dynamic value or matching typed record for {self.key}"
            )
        wire = cast(_Encodable, value).encode()
        # Apply the same profile and node budget as the tuple path.
        self.decode(wire, node_limit=node_limit, profile=profile)
        return wire

    def decode(
        self,
        data: Buffer,
        *,
        node_limit: int = 1_000_000,
        profile: dynamic.Profile = dynamic.Profile.RPR_3_0,
    ) -> dynamic.Value:
        """Decode to the same representation as dynamic.decode."""
        return dynamic.decode(self.key, data, node_limit=node_limit, profile=profile)

    def decode_typed(
        self,
        data: Buffer,
        *,
        node_limit: int = 1_000_000,
        profile: dynamic.Profile = dynamic.Profile.RPR_3_0,
    ) -> object:
        """Return a dedicated Python value. Raise LookupError when unavailable."""
        codec = self.named_codec
        if codec is None:
            raise LookupError(
                f"{self.key} has no dedicated codec. Use decode_named() or decode()"
            )
        value = self.decode(data, node_limit=node_limit, profile=profile)
        if self.entry.kind == "enum" and isinstance(value, int):
            from . import enums

            return enum_or_int(getattr(enums, self.entry.name), value)
        if isinstance(codec, (scalars.Scalar, scalar_arrays.Array)):
            return value
        return codec.decode(data)

    def new(self, *, selector: int | None = None) -> NamedValue:
        """Build an editable structural example. No GRIM member defaults are applied."""
        from ._named import template

        value = template(self.key, selector)
        if selector is not None:
            self.validate(value)
        return value

    def validate(
        self,
        value: NamedValue,
        *,
        node_limit: int = 1_000_000,
        profile: dynamic.Profile = dynamic.Profile.RPR_3_0,
    ) -> None:
        """Check named shape and wire representability without building a message."""
        from ._named import pack

        pack(self.key, value, node_limit, profile, validate=True)

    def decode_named(
        self,
        data: Buffer,
        *,
        labels: bool = False,
        json_safe: bool = False,
        node_limit: int = 1_000_000,
        profile: dynamic.Profile = dynamic.Profile.RPR_3_0,
    ) -> NamedValue:
        """Use XML names for fixed-record fields and selected variant arms."""
        from ._named import unpack

        return unpack(
            self.key,
            self.decode(data, node_limit=node_limit, profile=profile),
            labels=labels,
            json_safe=json_safe,
        )

    def encode_named(
        self,
        value: NamedValue,
        *,
        node_limit: int = 1_000_000,
        profile: dynamic.Profile = dynamic.Profile.RPR_3_0,
    ) -> bytes:
        """Encode a named tree with exactly the declared fields."""
        from ._named import pack

        return dynamic.encode(
            self.key,
            pack(self.key, value, node_limit, profile),
            node_limit=node_limit,
            profile=profile,
        )


@cache
def _arms(key: str) -> Mapping[int, Entry]:
    return {
        int(_index()[selector].literal): arm
        for arm in children(key)
        for selector in arm.selectors
    }


def _class(name: str, kind: str) -> Entry:
    full = name if name.startswith(kind + ":") else f"{kind}:{name}"
    entry = lookup(full)
    if entry is not None:
        return entry
    matches = [e for e in entries() if e.kind == kind and e.name == name]
    if not matches:
        raise KeyError(f"Unknown {kind} {name!r}")
    if len(matches) > 1:
        raise ValueError(f"Ambiguous {kind} {name!r}. Use a fully qualified name")
    return matches[0]


def _member(scope: Entry, name: str) -> Datatype:
    entry = find_class_member(scope.key, name)
    if entry is None:
        raise KeyError(f"{scope.key} has no member {name!r}")
    return Datatype(_index()[entry.datatype])


@dataclass(frozen=True, slots=True)
class ObjectClass:
    """Object class with its effective Annex A attributes."""

    entry: Entry

    @property
    def attributes(self) -> tuple[Entry, ...]:
        return effective_members(self.entry.key)

    @property
    def inherited_attributes(self) -> tuple[Entry, ...]:
        return tuple(a for a in self.attributes if a.owner != self.entry.key)

    def attribute(self, name: str) -> Datatype:
        return _member(self.entry, name)


@dataclass(frozen=True, slots=True)
class InteractionClass:
    """Interaction class with its effective Annex A parameters."""

    entry: Entry

    @property
    def parameters(self) -> tuple[Entry, ...]:
        return effective_members(self.entry.key)

    @property
    def inherited_parameters(self) -> tuple[Entry, ...]:
        return tuple(p for p in self.parameters if p.owner != self.entry.key)

    def parameter(self, name: str) -> Datatype:
        return _member(self.entry, name)


def object_class(name: str) -> ObjectClass:
    """Resolve a short name, qualified name, generated key or registry key."""
    return ObjectClass(_class(name, "object_class"))


def interaction_class(name: str) -> InteractionClass:
    """Resolve a short name, qualified name, generated key or registry key."""
    return InteractionClass(_class(name, "interaction_class"))
