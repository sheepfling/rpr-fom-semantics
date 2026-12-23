"""Exact Annex A declaration and reference lookup. No RTI behavior."""

from __future__ import annotations

from collections.abc import Buffer, Iterable, Mapping
from dataclasses import dataclass, replace
from difflib import get_close_matches
from enum import IntEnum
from functools import cache
from typing import ClassVar, Final, Literal, NamedTuple, Protocol, Self, TypeGuard

from . import dynamic, keys, scalar_arrays, scalars, static_record_arrays
from ._enum_values import enum_or_int
from ._resources import open_table

__all__ = [
    "CountBounds",
    "Datatype",
    "Entry",
    "InteractionClass",
    "NamedValue",
    "ObjectClass",
    "TypedValue",
    "ValidationError",
    "ValidationIssue",
    "WireRecord",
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


def _scopes(owner: str) -> tuple[Entry, ...]:
    return tuple(
        e
        for e in _catalog()
        if e.kind in ("object_class", "interaction_class")
        and owner.casefold()
        in (e.name.casefold(), e.key.casefold(), e.key.partition(":")[2].casefold())
    )


def _hint(name: str, candidates: Iterable[str], prefix: str = "") -> str:
    choices = {item.casefold(): item for item in candidates}
    matches = get_close_matches(name.casefold(), choices, n=3, cutoff=0.65)
    if not matches:
        return ""
    return " Did you mean " + ", ".join(prefix + choices[m] for m in matches) + "?"


def search_catalog(query: str, *, kind: str | None = None) -> tuple[Entry, ...]:
    """Search types, classes and members, including inherited Class.Member paths."""
    text = query.strip().casefold()
    matches = {e for e in _catalog() if text in e.key.casefold()}
    owner, dot, member = text.rpartition(".")
    if dot:
        for scope in _scopes(owner):
            matches.update(
                e for e in effective_members(scope.key) if member in e.name.casefold()
            )
    if kind is not None:
        matches = {e for e in matches if e.kind == kind}
    return tuple(
        sorted(matches, key=lambda e: (e.name.casefold() not in (text, member), e.key))
    )


def resolve(name: str) -> Entry:
    """Resolve an exact local name, qualified path or key across the catalog."""
    matches = [
        e for e in _catalog() if name in (e.name, e.key, e.key.partition(":")[2])
    ]
    if not matches and "." in name:
        owner, _, member = name.rpartition(".")
        scopes = [
            scope
            for scope in _scopes(owner)
            if owner in (scope.name, scope.key, scope.key.partition(":")[2])
        ]
        candidates = [
            entry for scope in scopes for entry in effective_members(scope.key)
        ]
        matches = [entry for entry in candidates if entry.name == member]
        if scopes and not matches:
            hint = _hint(member, [e.name for e in candidates], owner + ".")
            raise KeyError(f"Unknown member {member!r} on {owner!r}.{hint}")
    if not matches:
        hint = _hint(name, [e.name for e in _catalog()])
        raise KeyError(f"Unknown declaration {name!r}.{hint}")
    if len(matches) > 1:
        choices = ", ".join(e.key for e in matches)
        raise ValueError(f"Ambiguous name {name!r}. Use a full key from {choices}")
    return matches[0]


@cache
def _datatype(entry: Entry) -> Datatype:
    return Datatype(entry)


def datatype(name: str) -> Datatype:
    """Resolve an exact Annex A datatype name or key. Never guess a partial match."""
    types = _datatypes()
    if name in types:
        return _datatype(types[name])
    matches = [entry for entry in types.values() if entry.name == name]
    if len(matches) == 1:
        return _datatype(matches[0])
    if matches:
        keys = ", ".join(entry.key for entry in matches)
        raise ValueError(f"Ambiguous datatype {name!r}. Use one of {keys}")
    hint = _hint(name, [e.name for e in types.values()])
    raise KeyError(
        f"Unknown Annex A datatype {name!r}.{hint} Try registry.search({name!r})"
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class ValidationIssue:
    """One diagnostic with a datatype path and optional enclosing member.

    The path starts at the registry key and uses XML field names and array
    indices. It is empty for failures outside a datatype. The message matches
    the corresponding entry in ValidationError.errors.
    """

    code: Literal[
        "missing_field",
        "unexpected_field",
        "count_out_of_range",
        "invalid_type",
        "invalid_value",
        "unknown_member",
        "limit",
        "unsupported",
    ]
    message: str
    path: str = ""
    member: str | None = None


class ValidationError(ValueError):
    """Independent problems found while validating a named value or member set."""

    errors: Final[tuple[str, ...]]
    issues: Final[tuple[ValidationIssue, ...]]

    def __init__(self, errors: Iterable[str | ValidationIssue]) -> None:
        """Keep ordered issues and their text in errors, including plain strings."""
        self.issues = tuple(
            item
            if isinstance(item, ValidationIssue)
            else ValidationIssue(code="invalid_value", message=item)
            for item in errors
        )
        self.errors = tuple(issue.message for issue in self.issues)
        noun = "error" if len(self.errors) == 1 else "errors"
        super().__init__(
            f"{len(self.errors)} validation {noun}\n" + "\n".join(self.errors)
        )


class _NodeLimit(ValueError):
    pass


class _UnsupportedProfile(ValueError):
    pass


class WireRecord(Protocol):
    """A standalone value with a matching wire encoder and decoder."""

    def encode(self) -> bytes:
        """Pack the complete record, including any array count."""
        ...

    @classmethod
    def decode(cls, data: Buffer) -> Self:
        """Construct a record from its complete wire representation."""
        ...


type TypedValue = dynamic.Value | WireRecord | tuple[static_record_arrays.Record, ...]


def _dynamic_value(value: TypedValue) -> TypeGuard[dynamic.Value]:
    # A nonempty record array is distinguished by its first element. The
    # selected encoder validates every element against the actual layout.
    if isinstance(value, tuple):
        return not value or isinstance(value[0], (int, float, bytes, tuple))
    return isinstance(value, (int, float, bytes))


def _record_array(
    value: TypedValue, element: type[static_record_arrays.Record]
) -> TypeGuard[tuple[static_record_arrays.Record, ...]]:
    return isinstance(value, tuple) and bool(value) and isinstance(value[0], element)


type NamedValue = (
    int
    | float
    | bytes
    | str
    | tuple[NamedValue, ...]
    | list[NamedValue]
    | dict[str, NamedValue]
)


def _standalone_type(name: str) -> type[WireRecord]:
    import rpr3

    from . import array_records, composite_records, records

    # The typed APIs omit the XML Struct suffix, including before Array.
    class_name = name.removesuffix("Struct").replace("StructArray", "Array")
    for module in (rpr3, records, composite_records, array_records):
        if class_name in module.__all__:
            return getattr(module, class_name)
    raise LookupError(f"No public standalone codec for {name}")


class CountBounds(NamedTuple):
    """Inclusive array limits, unpackable as (minimum, maximum)."""

    minimum: int
    maximum: int


@dataclass(frozen=True, slots=True)
class Datatype:
    """One Annex A declaration with its dynamic and optional named codec."""

    entry: Entry

    def __post_init__(self) -> None:
        """Accept FOM datatypes and referenced external HLA primitives."""
        if (
            self.entry.key not in dynamic._layouts()
            or lookup(self.entry.key) != self.entry
        ):
            raise ValueError(f"Expected a known datatype, received {self.entry.key}")

    @property
    def key(self) -> str:
        """Return the exact registry key accepted by the dynamic codecs."""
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
        """Indicate whether this layout requires the RPR profile."""
        return dynamic._layouts()[self.key].requires_rpr

    @property
    def element(self) -> Entry | None:
        """Array element declaration, including external HLA primitives."""
        layout = dynamic._layouts()[self.key]
        return (
            lookup(layout.edges[0].datatype)
            if layout.kind in ("fixed", "counted")
            else None
        )

    @property
    def count_bounds(self) -> CountBounds | None:
        """Return inclusive element counts, or None for a non-array."""
        layout = dynamic._layouts()[self.key]
        if layout.kind not in ("fixed", "counted"):
            return None
        return CountBounds(layout.low, layout.high)

    @property
    def enum_values(self) -> dict[str, int]:
        """Original Annex A labels and their numeric values."""
        if self.entry.kind != "enum":
            return {}
        return {item.name: int(item.literal) for item in children(self.key)}

    @property
    def discriminant(self) -> Entry | None:
        """Return the variant selector declaration, or None for other layouts."""
        return children(self.key)[0] if self.entry.kind == "variant_record" else None

    @property
    def alternatives(self) -> dict[int, Entry]:
        """Return a fresh selector map sharing immutable arm declarations."""
        if self.entry.kind != "variant_record":
            return {}
        return dict(_arms(self.key))

    @property
    def named_codec(
        self,
    ) -> (
        type[WireRecord]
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
    def python_type(self) -> type[IntEnum | WireRecord] | None:
        """Named record, array wrapper or enum class, when available."""
        if self.entry.kind == "enum":
            from . import enums

            return getattr(enums, self.entry.name)
        codec = self.named_codec
        return codec if isinstance(codec, type) else None

    def encode(
        self,
        value: TypedValue,
        *,
        node_limit: int = 1_000_000,
        profile: dynamic.Profile = dynamic.Profile.RPR_3_0,
    ) -> bytes:
        """Encode a dynamic value or the corresponding named Python record."""
        if _dynamic_value(value):
            return dynamic.encode(
                self.key, value, node_limit=node_limit, profile=profile
            )
        if self.entry.codec == "static_record_array":
            array = static_record_arrays.codecs()[self.key]
            if _record_array(value, array.element):
                if len(value) >= node_limit:
                    raise ValueError("limit")
                wire = array.encode(value)
                self.decode(wire, node_limit=node_limit, profile=profile)
                return wire
        codec = self.named_codec
        if not isinstance(codec, type) or not isinstance(value, codec):
            raise TypeError(
                f"Expected a dynamic value or matching typed record for {self.key}"
            )
        wire = value.encode()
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
    ) -> TypedValue:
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

    def explain(
        self,
        data: Buffer,
        *,
        node_limit: int = 1_000_000,
        profile: dynamic.Profile = dynamic.Profile.RPR_3_0,
    ) -> tuple[dynamic.WireSpan, ...]:
        """Return contiguous wire spans with offsets and field names."""
        return dynamic.explain(self.key, data, node_limit=node_limit, profile=profile)

    def json_schema(self) -> dict[str, object]:
        """JSON Schema for named inputs, including numeric and labelled enums."""
        from ._schema import schema

        return schema(self.key)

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
        hint = _hint(name, [e.name for e in _catalog() if e.kind == kind])
        raise KeyError(f"Unknown {kind} {name!r}.{hint}")
    if len(matches) > 1:
        raise ValueError(f"Ambiguous {kind} {name!r}. Use a fully qualified name")
    return matches[0]


def _member(scope: Entry, name: str) -> Datatype:
    entry = find_class_member(scope.key, name)
    if entry is None:
        hint = _hint(name, [e.name for e in effective_members(scope.key)])
        raise KeyError(f"{scope.key} has no member {name!r}.{hint}")
    return _datatype(_index()[entry.datatype])


@dataclass(frozen=True, slots=True)
class _Class:
    entry: Entry
    _kind: ClassVar[str]

    def __post_init__(self) -> None:
        if self.entry.kind != self._kind or lookup(self.entry.key) != self.entry:
            raise ValueError(
                f"Expected a known {self._kind}, received {self.entry.key}"
            )

    def json_schema(self) -> dict[str, object]:
        """Schema for a partial set of effective members."""
        from ._schema import schema

        return schema(self.entry.key)

    def _new(self, names: Iterable[str] | None) -> dict[str, NamedValue]:
        if names is None:
            return {
                entry.name: _datatype(_index()[entry.datatype]).new()
                for entry in effective_members(self.entry.key)
            }
        # Check duplicates before resolving any member, even for one-shot inputs.
        selected = list(names)
        if isinstance(names, str) or len(set(selected)) != len(selected):
            raise ValueError("Supply a sequence of distinct member names")
        return {name: _member(self.entry, name).new() for name in selected}

    def validate(
        self,
        values: Mapping[str, NamedValue],
        *,
        node_limit: int = 1_000_000,
        profile: dynamic.Profile = dynamic.Profile.RPR_3_0,
    ) -> None:
        """Check supplied members independently. The node limit applies per value."""
        dynamic._allows_rpr(profile)
        match values:
            case Mapping():
                items = values.items()
            case _:
                raise TypeError("Expected an object mapping member names to values")
        errors: list[ValidationIssue] = []
        for name, value in items:
            try:
                _member(self.entry, name).validate(
                    value, node_limit=node_limit, profile=profile
                )
            except ValidationError as exc:
                errors.extend(
                    replace(issue, member=name, message=f"{name}: {issue.message}")
                    for issue in exc.issues
                )
            except (TypeError, ValueError, KeyError) as exc:
                match exc:
                    case KeyError():
                        code = "unknown_member"
                    case _NodeLimit():
                        code = "limit"
                    case _UnsupportedProfile():
                        code = "unsupported"
                    case TypeError():
                        code = "invalid_type"
                    case _:
                        code = "invalid_value"
                message = str(exc.args[0]) if isinstance(exc, KeyError) else str(exc)
                detail = " ".join([message, *getattr(exc, "__notes__", ())])
                errors.append(
                    ValidationIssue(member=name, code=code, message=f"{name}: {detail}")
                )
        if errors:
            raise ValidationError(errors)

    def _encode(
        self,
        values: Mapping[str, NamedValue],
        node_limit: int,
        profile: dynamic.Profile,
    ) -> dict[str, bytes]:
        self.validate(values, node_limit=node_limit, profile=profile)
        return {
            name: _member(self.entry, name).encode_named(
                value, node_limit=node_limit, profile=profile
            )
            for name, value in values.items()
        }


@dataclass(frozen=True, slots=True)
class ObjectClass(_Class):
    """Object class with its effective Annex A attributes."""

    _kind = "object_class"

    def new(self, attributes: Iterable[str] | None = None) -> dict[str, NamedValue]:
        """Create editable templates for selected attributes or all effective ones."""
        return self._new(attributes)

    def encode_attributes(
        self,
        values: Mapping[str, NamedValue],
        *,
        node_limit: int = 1_000_000,
        profile: dynamic.Profile = dynamic.Profile.RPR_3_0,
    ) -> dict[str, bytes]:
        """Encode each supplied attribute as an independent wire value."""
        return self._encode(values, node_limit, profile)

    @property
    def attributes(self) -> tuple[Entry, ...]:
        """Return all effective attributes, including inherited declarations."""
        return effective_members(self.entry.key)

    @property
    def inherited_attributes(self) -> tuple[Entry, ...]:
        """Return only attributes declared by ancestor classes."""
        return tuple(a for a in self.attributes if a.owner != self.entry.key)

    def attribute(self, name: str) -> Datatype:
        """Resolve an effective attribute name to its datatype."""
        return _member(self.entry, name)


@dataclass(frozen=True, slots=True)
class InteractionClass(_Class):
    """Interaction class with its effective Annex A parameters."""

    _kind = "interaction_class"

    def new(self, parameters: Iterable[str] | None = None) -> dict[str, NamedValue]:
        """Create editable templates for selected parameters or all effective ones."""
        return self._new(parameters)

    def encode_parameters(
        self,
        values: Mapping[str, NamedValue],
        *,
        node_limit: int = 1_000_000,
        profile: dynamic.Profile = dynamic.Profile.RPR_3_0,
    ) -> dict[str, bytes]:
        """Encode each supplied parameter as an independent wire value."""
        return self._encode(values, node_limit, profile)

    @property
    def parameters(self) -> tuple[Entry, ...]:
        """Return all effective parameters, including inherited declarations."""
        return effective_members(self.entry.key)

    @property
    def inherited_parameters(self) -> tuple[Entry, ...]:
        """Return only parameters declared by ancestor classes."""
        return tuple(p for p in self.parameters if p.owner != self.entry.key)

    def parameter(self, name: str) -> Datatype:
        """Resolve an effective parameter name to its datatype."""
        return _member(self.entry, name)


def object_class(name: str) -> ObjectClass:
    """Resolve a short name, qualified name, generated key or registry key."""
    return ObjectClass(_class(name, ObjectClass._kind))


def interaction_class(name: str) -> InteractionClass:
    """Resolve a short name, qualified name, generated key or registry key."""
    return InteractionClass(_class(name, InteractionClass._kind))
