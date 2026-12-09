"""Generate exact, edition-pinned symbol data; never generate codecs from names."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections.abc import Iterator
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from check_annex import RECORDS, SHA256
from generate_arrays import PROFILE as ARRAY_PROFILE
from generate_composites import PROFILE as COMPOSITE_PROFILE
from generate_records import PROFILE

KINDS = {
    "basicData": "basic",
    "simpleData": "simple",
    "enumeratedData": "enum",
    "arrayData": "array",
    "fixedRecordData": "fixed_record",
    "variantRecordData": "variant_record",
}
NEUTRAL_RECORDS = {
    *RECORDS,
    "OrientationStruct",
    "VelocityVectorStruct",
    "AccelerationVectorStruct",
    "AngularVelocityVectorStruct",
}
NEUTRAL_ENUMS = {"CountryEnum16", "DeadReckoningAlgorithmEnum8"}
CODECS = {
    *PROFILE,
    *COMPOSITE_PROFILE,
    *ARRAY_PROFILE,
    "EntityIdentifierStruct",
    "EntityTypeStruct",
    "LocationStruct",
    "OrientationStruct",
}
NEUTRAL_ATTRIBUTES = {"EntityType", "EntityIdentifier", "Spatial"}
Row = tuple[str, str, str, str]  # key, defining module, data type or literal, codec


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
    yield f"{kind}:{name}", module, "", ""
    if kind == "object_class" and name == "HLAobjectRoot.BaseEntity":
        for node in entry.findall("{*}attribute"):
            attribute = _value(node, "name")
            if attribute in NEUTRAL_ATTRIBUTES:
                yield (
                    f"attribute:{name}.{attribute}",
                    module,
                    _value(node, "dataType"),
                    "",
                )
    for child in entry.findall(f"{{*}}{tag}"):
        yield from _class_rows(child, name, tag, kind, module)


def rows(annex: Path) -> tuple[list[Row], int]:
    if hashlib.sha256(annex.read_bytes()).hexdigest() != SHA256:
        raise ValueError(
            "input is not the pinned Annex A archive; qualify a new edition first"
        )
    by_key: dict[str, Row] = {}

    def add(row: Row) -> None:
        key, module, datatype, codec = row
        existing = by_key.get(key)
        if existing is not None:
            if key.split(":", 1)[0] not in ("object_class", "interaction_class"):
                raise ValueError(
                    f"duplicate declaration: {key} in {existing[1]} and {module}"
                )
            module = ",".join(sorted(set(existing[1].split(",")) | {module}))
        by_key[key] = key, module, datatype, codec

    with ZipFile(annex) as archive:
        for filename in sorted(archive.namelist()):
            module = Path(filename).stem
            add((f"module:{module}", module, "", ""))
            root = ET.fromstring(archive.read(filename))
            datatypes = root.find("{*}dataTypes")
            if datatypes is not None:
                for group in datatypes:
                    for node in group:
                        kind = KINDS[node.tag.split("}")[-1]]
                        name = _value(node, "name")
                        codec = "standalone" if name in CODECS else ""
                        add((f"{kind}:{name}", module, "", codec))
                        if kind == "fixed_record" and name in NEUTRAL_RECORDS:
                            for field in node.findall("{*}field"):
                                member = _value(field, "name")
                                add(
                                    (
                                        f"field:{name}.{member}",
                                        module,
                                        _value(field, "dataType"),
                                        "",
                                    )
                                )
                        if kind == "enum" and name in NEUTRAL_ENUMS:
                            for entry in node.findall("{*}enumerator"):
                                symbol = _value(entry, "name")
                                add(
                                    (
                                        f"enumerator:{name}.{symbol}",
                                        module,
                                        _value(entry, "value"),
                                        "",
                                    )
                                )
            for container, tag, kind in (
                ("objects", "objectClass", "object_class"),
                ("interactions", "interactionClass", "interaction_class"),
            ):
                for node in root.findall(f"{{*}}{container}/{{*}}{tag}"):
                    for row in _class_rows(node, "", tag, kind, module):
                        add(row)
        count = len(archive.namelist())
    return sorted(by_key.values(), key=lambda row: row[0]), count


def key_artifacts(entries: list[Row]) -> tuple[str, str]:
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
    ]
    for kind, name in selectors:
        prefix = kind + ":"
        names: set[str] = set()
        hpp.extend(("", f"namespace {kind} {{"))
        py.extend(("", f"class {name}(StrEnum):"))
        for key, *_ in entries:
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
                f'        return "{prefix}" + self.value',
                "",
            )
        )
    hpp.extend(("", "} // namespace rpr3::keys", ""))
    return "\n".join(hpp), "\n".join(py)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument(
        "--check", action="store_true", help="verify checked-in catalog matches"
    )
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    entries, n_modules = rows(args.archive)
    tsv = "".join("\t".join(col or "-" for col in row) + "\n" for row in entries)
    inc = "".join(
        "    {" + ", ".join(json.dumps(col, ensure_ascii=False) for col in row) + "},\n"
        for row in entries
    )
    keys_hpp, keys_py = key_artifacts(entries)
    artifacts = {
        root / "include/rpr3/keys.hpp": keys_hpp,
        root / "src/rpr3_semantics/keys.py": keys_py,
        root / "include/rpr3/catalog_data.inc": inc,
        root / "src/rpr3_semantics/catalog.tsv": tsv,
    }
    for path, body in artifacts.items():
        if args.check:
            if path.read_bytes() != body.encode("utf-8"):
                raise ValueError(f"generated data differs: {path}")
        else:
            path.write_bytes(body.encode("utf-8"))
    types = sum(row[0].split(":", 1)[0] in KINDS.values() for row in entries)
    print(
        f"{n_modules} modules, {types} datatype declarations, {len(entries)} exact keys"
    )


if __name__ == "__main__":
    main()
