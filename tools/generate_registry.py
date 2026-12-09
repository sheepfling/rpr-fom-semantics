"""Generate exact Annex A declaration metadata, not codecs or RTI behavior."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from dataclasses import dataclass, replace
from pathlib import Path
from xml.etree import ElementTree as ET

from .annex_source import Annex, load_locked
from .fixed_record_profile import fixed_records
from .generate_catalog import KINDS, codec_status

# References seen in the pinned Annex A, whose declarations belong to HLA.
EXTERNAL = frozenset(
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


def cell(entry: ET.Element, field: str) -> str:
    return entry.findtext(f"{{*}}{field}", "").strip()


def required(entry: ET.Element, field: str) -> str:
    if not (value := cell(entry, field)):
        raise ValueError(f"missing {field} in {entry.tag}")
    return value


@dataclass(frozen=True)
class Entry:
    key: str
    name: str
    modules: str
    owner: str = ""
    datatype: str = ""
    selectors: str = ""
    literal: str = ""
    encoding: str = ""
    cardinality: str = ""
    codec: str = ""
    ordinal: int = 0  # one-based declaration order, zero for standalone entries

    def columns(self) -> tuple[str, ...]:
        return (
            self.key,
            self.name,
            self.modules,
            self.owner,
            self.datatype,
            self.selectors,
            self.literal,
            self.encoding,
            self.cardinality,
            self.codec,
            str(self.ordinal),
        )


def load(annex: Annex) -> list[Entry]:
    source = annex
    roots = {
        Path(filename).stem: ET.fromstring(source.read(filename))
        for filename in source.namelist()
    }
    static = fixed_records(roots.values())
    types: dict[str, str] = {name: f"external_type:{name}" for name in EXTERNAL}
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

    def add(entry: Entry, *, shared_class: bool = False) -> None:
        if previous := out.get(entry.key):
            if not shared_class or replace(previous, modules=entry.modules) != entry:
                raise ValueError(f"duplicate/conflicting declaration: {entry.key}")
            entry = replace(
                entry,
                modules=",".join(
                    sorted(set(previous.modules.split(",")) | {entry.modules})
                ),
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
        add(Entry(key, name, module, owner=parent), shared_class=True)
        for ordinal, member in enumerate(node.findall(f"{{*}}{member_tag}"), 1):
            local = required(member, "name")
            add(
                Entry(
                    f"{member_tag}:{path}.{local}",
                    local,
                    module,
                    owner=key,
                    datatype=as_type(required(member, "dataType")),
                    ordinal=ordinal,
                )
            )
        for child in node.findall(f"{{*}}{tag}"):
            add_class(child, module, tag, kind, member_tag, key)

    for name in sorted(EXTERNAL):
        add(Entry(types[name], name, ""))
    for module, root in roots.items():
        add(Entry(f"module:{module}", module, module))
        for entry in root.findall("./{*}dataTypes/*/*"):
            name = required(entry, "name")
            key = types[name]
            reference = cell(entry, "representation") or cell(entry, "dataType")
            add(
                Entry(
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
                        static_records=static,
                    ),
                )
            )
            if key.startswith("variant_record:"):
                discriminant = required(entry, "discriminant")
                add(
                    Entry(
                        f"discriminant:{name}.{discriminant}",
                        discriminant,
                        module,
                        owner=key,
                        datatype=as_type(reference),
                    )
                )
            for tag, kind in (
                ("field", "field"),
                ("alternative", "variant_arm"),
                ("enumerator", "enumerator"),
            ):
                for ordinal, node in enumerate(entry.findall(f"{{*}}{tag}"), 1):
                    local = required(node, "name")
                    selectors = ""
                    if tag == "alternative":
                        tokens = [
                            item.strip()
                            for item in required(node, "enumerator").split(",")
                        ]
                        if any(not token for token in tokens):
                            raise ValueError(f"empty variant selector: {name}.{local}")
                        selectors = ",".join(
                            f"enumerator:{reference}.{token}" for token in tokens
                        )
                    add(
                        Entry(
                            f"{kind}:{name}.{local}",
                            local,
                            module,
                            owner=key,
                            datatype=as_type(cell(node, "dataType")),
                            selectors=selectors,
                            literal=cell(node, "value"),
                            ordinal=ordinal,
                        )
                    )
        for path, tag, kind, member_tag in (
            ("./{*}objects/{*}objectClass", "objectClass", "object_class", "attribute"),
            (
                "./{*}interactions/{*}interactionClass",
                "interactionClass",
                "interaction_class",
                "parameter",
            ),
        ):
            for node in root.findall(path):
                add_class(node, module, tag, kind, member_tag)

    for entry in out.values():
        for reference in (entry.owner, entry.datatype, *entry.selectors.split(",")):
            if reference and reference not in out:
                raise ValueError(f"{entry.key}: unresolved reference {reference}")
        if any(ch in value for value in entry.columns() for ch in "\t\r\n\x00"):
            raise ValueError(f"unsafe registry column: {entry.key}")
    return sorted(out.values(), key=lambda entry: entry.key)


def artifacts(entries: list[Entry]) -> dict[str, str]:
    counts = Counter(entry.key.split(":", 1)[0] for entry in entries)
    return {
        "src/rpr3/_data/registry.tsv": "".join(
            "\t".join(entry.columns()) + "\n" for entry in entries
        ),
        "include/rpr3/registry_data.inc": "".join(
            "    {"
            + ", ".join(
                json.dumps(c, ensure_ascii=False) + "sv" for c in entry.columns()[:-1]
            )
            + f", {entry.ordinal}"
            + "},\n"
            for entry in entries
        ),
        "include/rpr3/registry_children.inc": "".join(
            f"    {index},\n"
            for index in sorted(
                (i for i, entry in enumerate(entries) if entry.owner),
                key=lambda i: (entries[i].owner, entries[i].ordinal, entries[i].key),
            )
        ),
        "docs/registry-counts.csv": "kind,entries\n"
        + "".join(f"{kind},{count}\n" for kind, count in sorted(counts.items())),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--checkout", type=Path, default=Path("."))
    args = parser.parse_args()
    root = args.checkout.resolve()
    entries = load(load_locked(args.archive, args.checkout))
    for name, content in artifacts(entries).items():
        path = root / name
        data = content.encode("utf-8")
        if args.check:
            if path.read_bytes() != data:
                raise ValueError(f"generated registry differs: {name}")
        else:
            path.write_bytes(data)
    print(f"{len(entries)} registry entries; all symbolic references resolved")


if __name__ == "__main__":
    main()
