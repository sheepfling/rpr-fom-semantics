"""Generate exact, edition-pinned symbol data; never generate codecs from names."""

from __future__ import annotations

import json
import re
from argparse import ArgumentParser
from pathlib import Path
from typing import Final, NamedTuple
from xml.etree import ElementTree as ET

from src.rpr_fom.rpr3._declarations import Entry, parse
from src.rpr_fom.rpr3._profiles import codec_status
from src.rpr_fom.rpr3._xml import KINDS
from src.rpr_fom.rpr3.catalog import catalog_symbols

from .annex_source import Annex, load_locked, module_roots
from .check_annex import RECORDS
from .generate_arrays import PROFILE as ARRAY_PROFILE
from .generate_composites import PROFILE as COMPOSITE_PROFILE
from .generate_records import PROFILE

NEUTRAL_RECORDS: Final = frozenset(
    {
        *RECORDS,
        "OrientationStruct",
        "VelocityVectorStruct",
        "AccelerationVectorStruct",
        "AngularVelocityVectorStruct",
    }
)
CODECS: Final = frozenset(
    {
        *PROFILE,
        *COMPOSITE_PROFILE,
        *ARRAY_PROFILE,
        "EntityIdentifierStruct",
        "EntityTypeStruct",
        "LocationStruct",
        "OrientationStruct",
    }
)


class Row(NamedTuple):
    """Columns of a native catalog initializer."""

    key: str
    modules: str
    detail: str = ""
    codec: str = ""


def _value(element: ET.Element, name: str) -> str:
    value = element.findtext(f"{{*}}{name}")
    if not value or not value.strip():
        raise ValueError(f"missing {name} in {element.tag}")
    return value.strip()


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
        standalone=CODECS,
        element_kind=types.get(
            node.findtext("{*}dataType", "").strip(),
            "external_type" if node.findtext("{*}dataType", "").strip() else "",
        ),
        element_name=node.findtext("{*}dataType", "").strip(),
        encoding=node.findtext("{*}encoding", "").strip(),
        cardinality=node.findtext("{*}cardinality", "").strip(),
        static_records=static,
    )


def rows(registry: list[Entry]) -> list[Row]:
    return [
        Row(
            symbol.key,
            ",".join(symbol.modules),
            symbol.detail or "",
            symbol.codec or "",
        )
        for symbol in catalog_symbols(registry, NEUTRAL_RECORDS)
    ]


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
        py.append(
            f'    """Qualified {kind.replace("_", " ")} names from the pinned FOM."""'
        )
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
    return {
        "include/rpr3/keys.hpp": "\n".join(hpp),
        "src/rpr_fom/rpr3/keys.py": "\n".join(py),
    }


def artifacts(entries: list[Row]) -> dict[str, str]:
    selection = (
        '"""Generated standalone wire and catalog selections for RPR 3.0."""\n\nfrom typing import Final\n\n'
        + "".join(
            f"{label}: Final = frozenset({{\n"
            + "".join(f'    "{name}",\n' for name in sorted(names))
            + "})\n"
            for label, names in (
                ("STANDALONE", CODECS),
                ("NEUTRAL_RECORDS", NEUTRAL_RECORDS),
            )
        )
    )
    inc = "".join(
        "    {" + ", ".join(json.dumps(col, ensure_ascii=False) for col in row) + "},\n"
        for row in entries
    )
    return {
        **key_artifacts(entries),
        "include/rpr3/catalog_data.inc": inc,
        "src/rpr_fom/rpr3/_selection.py": selection,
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
    entries = rows(parse(module_roots(archive), CODECS))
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
