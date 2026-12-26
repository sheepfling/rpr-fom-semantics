"""Generate exact, edition-pinned symbol data; never generate codecs from names."""

from __future__ import annotations

import json
import re
from argparse import ArgumentParser
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Final, NamedTuple
from xml.etree import ElementTree as ET

from .annex_source import Annex, load_locked
from .check_annex import RECORDS
from .fixed_record_profile import fixed_records
from .generate_arrays import PROFILE as ARRAY_PROFILE
from .generate_composites import PROFILE as COMPOSITE_PROFILE
from .generate_records import PROFILE
from .scalar_array_profile import SCALAR_KINDS, bounds

KINDS: Final = MappingProxyType({
    "basicData": "basic",
    "simpleData": "simple",
    "enumeratedData": "enum",
    "arrayData": "array",
    "fixedRecordData": "fixed_record",
    "variantRecordData": "variant_record",
})
NEUTRAL_RECORDS: Final = frozenset({
    *RECORDS,
    "OrientationStruct",
    "VelocityVectorStruct",
    "AccelerationVectorStruct",
    "AngularVelocityVectorStruct",
})
_NEUTRAL_ENUMS: Final = frozenset({"CountryEnum16", "DeadReckoningAlgorithmEnum8"})
CODECS: Final = frozenset({
    *PROFILE,
    *COMPOSITE_PROFILE,
    *ARRAY_PROFILE,
    "EntityIdentifierStruct",
    "EntityTypeStruct",
    "LocationStruct",
    "OrientationStruct",
})
_NEUTRAL_ATTRIBUTES: Final = frozenset({"EntityType", "EntityIdentifier", "Spatial"})


@dataclass(frozen=True, slots=True)
class ClassFamily:
    container: str
    tag: str
    kind: str
    member: str


CLASS_FAMILIES: Final = (
    ClassFamily("objects", "objectClass", "object_class", "attribute"),
    ClassFamily("interactions", "interactionClass", "interaction_class", "parameter"),
)


class Row(NamedTuple):
    """Columns shared by the TSV catalog and native initializer."""

    key: str
    modules: str
    detail: str = ""
    codec: str = ""


def codec_status(
    kind: str,
    name: str,
    *,
    element_kind: str = "",
    element_name: str = "",
    encoding: str = "",
    cardinality: str = "",
    static_records: frozenset[str] = frozenset(),
) -> str:
    if kind in SCALAR_KINDS:
        return "scalar"
    if name in CODECS:
        return "standalone"
    if kind == "fixed_record" and name in static_records:
        return "static_record"
    if (
        kind == "array"
        and encoding == "HLAvariableArray"
        and element_name in static_records
    ):
        bounds("simple", encoding, cardinality)  # Validate the declared count range.
        return "static_record_array"
    if (
        kind == "array"
        and bounds(element_kind, encoding, cardinality, element_name=element_name)
        is not None
    ):
        return "scalar_array"
    return ""


def _value(element: ET.Element, name: str) -> str:
    value = element.findtext(f"{{*}}{name}")
    if not value or not value.strip():
        raise ValueError(f"missing {name} in {element.tag}")
    return value.strip()


def _class_rows(
    entry: ET.Element, prefix: str, tag: str, kind: str, module: str
) -> Iterator[Row]:
    local = _value(entry, "name")
    name = f"{prefix}.{local}" if prefix else local
    yield Row(f"{kind}:{name}", module)
    if kind == "object_class" and name == "HLAobjectRoot.BaseEntity":
        for node in entry.findall("{*}attribute"):
            attribute = _value(node, "name")
            if attribute in _NEUTRAL_ATTRIBUTES:
                yield Row(
                    f"attribute:{name}.{attribute}",
                    module,
                    _value(node, "dataType"),
                    "",
                )
    for child in entry.findall(f"{{*}}{tag}"):
        yield from _class_rows(child, name, tag, kind, module)


def datatype_kinds(archive: Annex) -> dict[str, str]:
    return {
        _value(node, "name"): KINDS[node.tag.rsplit("}", 1)[-1]]
        for filename in archive.namelist()
        for node in ET.fromstring(archive.read(filename)).findall("./{*}dataTypes/*/*")
    }


def xml_codec_status(
    kind: str,
    name: str,
    node: ET.Element,
    types: dict[str, str],
    static: frozenset[str],
) -> str:
    return codec_status(
        kind,
        name,
        element_kind=types.get(
            node.findtext("{*}dataType", "").strip(),
            "external_type" if node.findtext("{*}dataType", "").strip() else "",
        ),
        element_name=node.findtext("{*}dataType", "").strip(),
        encoding=node.findtext("{*}encoding", "").strip(),
        cardinality=node.findtext("{*}cardinality", "").strip(),
        static_records=static,
    )


def rows(archive: Annex) -> list[Row]:
    types = datatype_kinds(archive)
    static = fixed_records(
        ET.fromstring(archive.read(name)) for name in archive.namelist()
    )
    by_key: dict[str, Row] = {}

    def add(row: Row) -> None:
        key = row.key
        existing = by_key.get(key)
        if existing is not None:
            if key.split(":", 1)[0] not in ("object_class", "interaction_class"):
                raise ValueError(
                    f"duplicate declaration: {key} in {existing.modules} and {row.modules}"
                )
            modules = ",".join(sorted(set(existing.modules.split(",")) | {row.modules}))
            row = existing._replace(modules=modules)
        by_key[key] = row

    for filename in sorted(archive.namelist()):
        module = Path(filename).stem
        add(Row(f"module:{module}", module))
        root = ET.fromstring(archive.read(filename))
        datatypes = root.find("{*}dataTypes")
        if datatypes is not None:
            for group in datatypes:
                for node in group:
                    kind = KINDS[node.tag.split("}")[-1]]
                    name = _value(node, "name")
                    codec = xml_codec_status(kind, name, node, types, static)
                    add(Row(f"{kind}:{name}", module, codec=codec))
                    if kind == "fixed_record" and name in NEUTRAL_RECORDS:
                        for field in node.findall("{*}field"):
                            member = _value(field, "name")
                            add(
                                Row(
                                    f"field:{name}.{member}",
                                    module,
                                    _value(field, "dataType"),
                                    "",
                                )
                            )
                    if kind == "enum" and name in _NEUTRAL_ENUMS:
                        for entry in node.findall("{*}enumerator"):
                            symbol = _value(entry, "name")
                            add(
                                Row(
                                    f"enumerator:{name}.{symbol}",
                                    module,
                                    _value(entry, "value"),
                                    "",
                                )
                            )
        for family in CLASS_FAMILIES:
            for node in root.findall(f"{{*}}{family.container}/{{*}}{family.tag}"):
                for row in _class_rows(node, "", family.tag, family.kind, module):
                    add(row)
    return sorted(by_key.values(), key=lambda row: row.key)


def key_artifacts(entries: list[Row]) -> dict[str, str]:
    """Make identifier-safe named constants; fail rather than alias a collision."""
    selectors = (
        ("object_class", "ObjectClass"),
        ("interaction_class", "InteractionClass"),
        ("attribute", "Attribute"),
    )
    hpp = [
        "#pragma once",
        "",
        "#include <string_view>",
        "",
        "// Generated from the pinned RPR FOM Annex A. Names only.",
        "namespace rpr3::keys {",
    ]
    py = [
        '"""Generated qualified FOM names for use in code."""',
        "",
        "from enum import StrEnum",
        "",
        "__all__ = [",
        *(f'    "{name}",' for name in sorted(name for _, name in selectors)),
        "]",
        "",
    ]
    for kind, name in selectors:
        prefix = kind + ":"
        names: set[str] = set()
        hpp.extend(("", f"namespace {kind} {{"))
        py.extend(("", f"class {name}(StrEnum):"))
        py.append(f'    """Qualified {kind.replace("_", " ")} names from the pinned FOM."""')
        for entry in entries:
            key = entry.key
            if not key.startswith(prefix):
                continue
            qualified = key.removeprefix(prefix)
            root, _, tail = qualified.partition(".")
            token = re.sub(r"[^A-Za-z0-9]+", "_", tail or root)
            if not token or not token[0].isalpha() or token in names:
                raise ValueError(f"unsafe or colliding generated key: {key}")
            names.add(token)
            literal = json.dumps(qualified)
            hpp.append(f"inline constexpr std::string_view {token} = {literal};")
            py.append(f"    {token} = {literal}")
        hpp.append(f"}} // namespace {kind}")
        py.extend(
            (
                "",
                "    @property",
                "    def registry_key(self) -> str:",
                '        """Return the qualified name with its declaration kind prefix."""',
                f'        return "{prefix}" + self.value',
                "",
            )
        )
    hpp.extend(("", "} // namespace rpr3::keys", ""))
    return {"include/rpr3/keys.hpp": "\n".join(hpp), "src/rpr_fom/rpr3/keys.py": "\n".join(py)}


def artifacts(entries: list[Row]) -> dict[str, str]:
    tsv = "".join("\t".join(col or "-" for col in row) + "\n" for row in entries)
    inc = "".join(
        "    {" + ", ".join(json.dumps(col, ensure_ascii=False) for col in row) + "},\n"
        for row in entries
    )
    return {
        **key_artifacts(entries),
        "include/rpr3/catalog_data.inc": inc,
        "src/rpr_fom/rpr3/_data/catalog.tsv": tsv,
    }


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument(
        "--check", action="store_true", help="verify checked-in catalog matches"
    )
    parser.add_argument("--checkout", type=Path, default=Path("."))
    args = parser.parse_args()
    root = args.checkout.resolve()
    archive = load_locked(args.archive, args.checkout)
    entries = rows(archive)
    n_modules = len(archive.namelist())
    outputs = artifacts(entries)
    for name, body in outputs.items():
        path = root / name
        if args.check:
            if path.read_bytes() != body.encode("utf-8"):
                raise ValueError(f"generated data differs: {path}")
        else:
            path.write_bytes(body.encode("utf-8"))
    types = sum(row.key.split(":", 1)[0] in KINDS.values() for row in entries)
    print(
        f"{n_modules} modules, {types} datatype declarations, {len(entries)} exact keys"
    )


if __name__ == "__main__":
    main()
