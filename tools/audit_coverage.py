"""Produce a deterministic, non-operational Annex A declaration coverage matrix."""

from __future__ import annotations

import csv
import io
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
from typing import Final, NamedTuple
from xml.etree import ElementTree as ET

from src.rpr_fom.rpr3._profiles import fixed_records

from .annex_source import Annex, load_locked
from .generate_catalog import KINDS, NEUTRAL_RECORDS, datatype_kinds, xml_codec_status

_RECORD_KINDS: Final = frozenset({"fixed_record", "variant_record"})


class DatatypeRow(NamedTuple):
    module: str
    kind: str
    symbol: str
    record_member_count: int
    disposition: str


def cell(element: ET.Element, key: str) -> str:
    value = element.findtext(f"{{*}}{key}")
    if not value:
        raise ValueError(f"missing {key}")
    return value.strip()


def audit(source: Annex) -> dict[str, str]:
    zf = source
    types = datatype_kinds(zf)
    static = fixed_records(ET.fromstring(zf.read(name)) for name in zf.namelist())
    modules: dict[str, Counter[str]] = {}
    datatype_rows: list[DatatypeRow] = []
    for path in sorted(zf.namelist()):
        stem = Path(path).stem
        module = ET.fromstring(zf.read(path))
        counts: Counter[str] = Counter()
        for entry in module.findall("./{*}dataTypes/*/*"):
            kind = KINDS[entry.tag.split("}")[-1]]
            name = cell(entry, "name")
            counts[kind] += 1
            member_count = len(entry.findall("{*}field")) + len(
                entry.findall("{*}alternative")
            )
            counts["record_members"] += member_count
            codec = xml_codec_status(kind, name, entry, types, static)
            if codec == "scalar":
                disposition = "cpp_python_scalar"
            elif codec == "scalar_array":
                disposition = "cpp_python_scalar_array"
            elif codec == "static_record_array":
                disposition = "cpp_python_static_record_array"
            elif codec == "static_record":
                disposition = "cpp_python_static_record"
            elif codec == "standalone":
                disposition = "cpp_python_cabi"
            elif kind in _RECORD_KINDS and name in NEUTRAL_RECORDS:
                disposition = "member_names"
            else:
                disposition = "declaration_only"
            datatype_rows.append(DatatypeRow(stem, kind, name, member_count, disposition))
        for key, query in {
            "object_paths": "./{*}objects//{*}objectClass",
            "attribute_declarations": "./{*}objects//{*}attribute",
            "interaction_paths": "./{*}interactions//{*}interactionClass",
            "parameter_declarations": "./{*}interactions//{*}parameter",
            "enum_members": "./{*}dataTypes/{*}enumeratedDataTypes/{*}enumeratedData/{*}enumerator",
        }.items():
            counts[key] = len(module.findall(query))
        modules[stem] = counts

    csv_out = io.StringIO(newline="")
    writer = csv.writer(csv_out, lineterminator="\n")
    writer.writerow(DatatypeRow._fields)
    writer.writerows(sorted(datatype_rows))

    totals: Counter[str] = Counter()
    headings = {
        "Datatypes": tuple(KINDS.values()),
        "Fixed": ("fixed_record",),
        "Variant": ("variant_record",),
        "Record members": ("record_members",),
        "Enum members": ("enum_members",),
        "Object paths": ("object_paths",),
        "Attributes": ("attribute_declarations",),
        "Interaction paths": ("interaction_paths",),
        "Parameters": ("parameter_declarations",),
    }

    def table_row(name: str, counts: Counter[str]) -> str:
        return (
            "| "
            + " | ".join(
                [name, *(str(sum(counts[k] for k in keys)) for keys in headings.values())]
            )
            + " |"
        )

    out = [
        "# RPR FOM 3.0 Annex A coverage audit",
        "",
        "Generated from the pinned SISO-STD-001.1-2025 Annex A archive.",
        f"XML module SHA-256: {zf.manifest()['modules_sha256']}. Reprinted with permission from SISO Inc.",
        "",
        "This is a declaration inventory, not proof of behavioral conformance.",
        "The CSV has one row per datatype definition. Counts for paths below",
        "are per-module occurrences (including repeated ancestor declarations),",
        "not unique federation-wide paths or inherited members.",
        "",
        "| Module | " + " | ".join(headings) + " |",
        "| " + " | ".join("---" for _ in range(1 + len(headings))) + " |",
    ]
    for name, counts in modules.items():
        totals.update(counts)
        out.append(table_row(name, counts))
    out.extend((table_row("**Total**", totals), "", "## Datatype dispositions", ""))
    for disposition, frequency in sorted(
        Counter(row.disposition for row in datatype_rows).items()
    ):
        out.append(f"- `{disposition}`: {frequency}")
    out.extend(
        (
            "",
            "Member counts are arity only for fixed and variant records. They",
            "are not wire offsets or a decoding specification. Detailed lookup",
            "remains explicitly scoped. No runtime, behavior, or endpoint",
            "is generated by this audit.",
            "",
        )
    )
    return {"coverage.md": "\n".join(out), "datatypes.csv": csv_out.getvalue()}


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--checkout", type=Path, default=Path("."))
    args = parser.parse_args()
    for filename, body in audit(load_locked(args.archive, args.checkout)).items():
        target = args.checkout.resolve() / "docs" / filename
        raw = body.encode("utf-8")
        if args.check:
            if target.read_bytes() != raw:
                raise ValueError(f"stale artifact: {target}")
        else:
            target.write_bytes(raw)
    print("Annex A audit matched" if args.check else "Annex A audit generated")


if __name__ == "__main__":
    main()
