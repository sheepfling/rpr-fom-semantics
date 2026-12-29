"""Annex A declarations shared by registry queries, schemas and wire codecs."""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from functools import cache
from types import MappingProxyType
from typing import Final
from xml.etree import ElementTree as ET

from . import keys
from ._profiles import codec_status, fixed_records
from ._selection import STANDALONE
from ._xml import CLASS_FAMILIES, KINDS, cell, roots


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


# References seen in the pinned Annex A, whose declarations belong to HLA.
_EXTERNAL: Final = frozenset(
    {
        "HLAASCIIchar",
        "HLAbyte",
        "HLAfloat32BE",
        "HLAfloat64BE",
        "HLAinteger16BE",
        "HLAinteger32BE",
        "HLAinteger64Time",
        "HLAoctet",
        "HLAunicodeChar",
        "HLAunicodeString",
    }
)


def required(entry: ET.Element, field: str) -> str:
    if not (value := cell(entry, field)):
        raise ValueError(f"missing {field} in {entry.tag}")
    return value


def parse(roots: Mapping[str, ET.Element], standalone: frozenset[str]) -> list[Entry]:
    static = fixed_records(roots.values())
    types: dict[str, str] = {name: f"external_type:{name}" for name in _EXTERNAL}
    for root in roots.values():
        for entry in root.findall("./{*}dataTypes/*/*"):
            name = required(entry, "name")
            if name in types:
                raise ValueError(f"duplicate datatype {name}")
            kind = KINDS[entry.tag.rsplit("}", 1)[-1]]
            types[name] = f"{kind}:{name}"

    out: dict[str, Entry] = {}

    def as_type(name: str) -> str:
        if not name:
            return ""
        if name not in types:
            raise ValueError(f"unresolved datatype: {name}")
        return types[name]

    def add(
        key: str,
        name: str,
        module: str,
        *,
        owner: str = "",
        datatype: str = "",
        selectors: tuple[str, ...] = (),
        literal: str = "",
        encoding: str = "",
        cardinality: str = "",
        codec: str = "",
        ordinal: int = 0,
        shared_class: bool = False,
    ) -> None:
        entry = Entry(
            key=key,
            name=name,
            modules=(module,) if module else (),
            owner=owner,
            datatype=datatype,
            selectors=selectors,
            literal=literal,
            encoding=encoding,
            cardinality=cardinality,
            codec=codec,
            ordinal=ordinal,
        )
        if previous := out.get(entry.key):
            if not shared_class or replace(previous, modules=entry.modules) != entry:
                raise ValueError(f"duplicate/conflicting declaration: {entry.key}")
            entry = replace(
                entry,
                modules=tuple(sorted(set(previous.modules) | {module})),
            )
        out[entry.key] = entry

    def add_class(
        node: ET.Element,
        module: str,
        tag: str,
        kind: str,
        member_tag: str,
        parent: str = "",
    ) -> None:
        name = required(node, "name")
        path = f"{parent.split(':', 1)[1]}.{name}" if parent else name
        key = f"{kind}:{path}"
        add(key, name, module, owner=parent, shared_class=True)
        for ordinal, member in enumerate(node.findall(f"{{*}}{member_tag}"), 1):
            local = required(member, "name")
            add(
                f"{member_tag}:{path}.{local}",
                local,
                module,
                owner=key,
                datatype=as_type(required(member, "dataType")),
                ordinal=ordinal,
            )
        for child in node.findall(f"{{*}}{tag}"):
            add_class(child, module, tag, kind, member_tag, key)

    for name in sorted(_EXTERNAL):
        add(types[name], name, "")
    for module, root in roots.items():
        add(f"module:{module}", module, module)
        for entry in root.findall("./{*}dataTypes/*/*"):
            name = required(entry, "name")
            key = types[name]
            reference = cell(entry, "representation") or cell(entry, "dataType")
            add(
                key,
                name,
                module,
                datatype=as_type(reference),
                encoding=cell(entry, "encoding"),
                cardinality=cell(entry, "cardinality"),
                codec=codec_status(
                    key.partition(":")[0],
                    name,
                    element_kind=as_type(reference).partition(":")[0],
                    element_name=reference,
                    encoding=cell(entry, "encoding"),
                    cardinality=cell(entry, "cardinality"),
                    standalone=standalone,
                    static_records=static,
                ),
            )
            if key.startswith("variant_record:"):
                discriminant = required(entry, "discriminant")
                add(
                    f"discriminant:{name}.{discriminant}",
                    discriminant,
                    module,
                    owner=key,
                    datatype=as_type(reference),
                )
            for tag, kind in {
                "field": "field",
                "alternative": "variant_arm",
                "enumerator": "enumerator",
            }.items():
                for ordinal, node in enumerate(entry.findall(f"{{*}}{tag}"), 1):
                    local = required(node, "name")
                    selectors: tuple[str, ...] = ()
                    if tag == "alternative":
                        tokens = [
                            item.strip()
                            for item in required(node, "enumerator").split(",")
                        ]
                        if any(not token for token in tokens):
                            raise ValueError(f"empty variant selector: {name}.{local}")
                        selectors = tuple(
                            f"enumerator:{reference}.{token}" for token in tokens
                        )
                    add(
                        f"{kind}:{name}.{local}",
                        local,
                        module,
                        owner=key,
                        datatype=as_type(cell(node, "dataType")),
                        selectors=selectors,
                        literal=cell(node, "value"),
                        ordinal=ordinal,
                    )
        for family in CLASS_FAMILIES:
            for node in root.findall(f"./{{*}}{family.container}/{{*}}{family.tag}"):
                add_class(node, module, family.tag, family.kind, family.member)

    for entry in out.values():
        for reference in (entry.owner, entry.datatype, *entry.selectors):
            if reference and reference not in out:
                raise ValueError(f"{entry.key}: unresolved reference {reference}")
    return sorted(out.values(), key=lambda entry: entry.key)


@cache
def _index() -> Mapping[str, Entry]:
    return MappingProxyType({entry.key: entry for entry in parse(roots(), STANDALONE)})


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
