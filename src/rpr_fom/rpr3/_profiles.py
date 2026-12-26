"""Select XML-defined arrays of Annex A scalar elements with known layout."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final
from xml.etree import ElementTree as ET

from ._xml import cell

SCALAR_KINDS: Final = frozenset({"basic", "simple", "enum"})
MAX_COUNT: Final = 0x7FFFFFFF

# IEEE 1516.2-2010 Table 28: character/code-unit and byte representations.
# These are decoded as numbers, not as locale text or normalized Unicode.
HLA_ARRAY_SCALARS: Final = MappingProxyType(
    {"HLAASCIIchar": "B", "HLAbyte": "B", "HLAunicodeChar": "H"}
)


@dataclass(frozen=True, slots=True)
class ArrayBounds:
    minimum: int
    maximum: int
    counted: bool


def bounds(
    element_kind: str, encoding: str, cardinality: str, *, element_name: str = ""
) -> ArrayBounds | None:
    if element_kind not in SCALAR_KINDS and not (
        element_kind == "external_type" and element_name in HLA_ARRAY_SCALARS
    ):
        return None
    if encoding == "HLAfixedArray" and re.fullmatch(r"[0-9]+", cardinality):
        count = int(cardinality)
        if count <= MAX_COUNT:
            return ArrayBounds(count, count, counted=False)
    if encoding == "HLAvariableArray":
        if cardinality == "Dynamic":
            return ArrayBounds(0, MAX_COUNT, counted=True)
        if match := re.fullmatch(r"\[([0-9]+)\.\.([0-9]+)\]", cardinality):
            low, high = map(int, match.groups())
            if low <= high <= MAX_COUNT:
                return ArrayBounds(low, high, counted=True)
    raise ValueError(f"unsupported scalar array {encoding} cardinality {cardinality!r}")


_TAGS: Final = MappingProxyType(
    {"basicData": "basic", "simpleData": "simple", "enumeratedData": "enum"}
)


def fixed_records(roots: Iterable[ET.Element]) -> frozenset[str]:
    nodes = {
        cell(entry, "name"): entry
        for root in roots
        for entry in root.findall("./{*}dataTypes/*/*")
    }
    tags = {name: entry.tag.rsplit("}", 1)[-1] for name, entry in nodes.items()}
    static = {name for name, tag in tags.items() if tag in _TAGS}
    for name, node in nodes.items():
        if tags[name] != "arrayData":
            continue
        element = cell(node, "dataType")
        layout = bounds(
            _TAGS.get(
                tags.get(element, ""), "external_type" if element not in tags else ""
            ),
            cell(node, "encoding"),
            cell(node, "cardinality"),
            element_name=element,
        )
        if layout is not None and not layout.counted:
            static.add(name)
    candidates = {
        name: tuple(cell(field, "dataType") for field in node.findall("{*}field"))
        for name, node in nodes.items()
        if tags[name] == "fixedRecordData"
        and cell(node, "encoding") == "HLAfixedRecord"
    }
    selected: set[str] = set()
    while ready := {
        name
        for name, fields in candidates.items()
        if name not in static and fields and all(field in static for field in fields)
    }:
        selected.update(ready)
        static.update(ready)
    return frozenset(selected)


def codec_status(
    kind: str,
    name: str,
    *,
    standalone: frozenset[str],
    element_kind: str = "",
    element_name: str = "",
    encoding: str = "",
    cardinality: str = "",
    static_records: frozenset[str] = frozenset(),
) -> str:
    if kind in SCALAR_KINDS:
        return "scalar"
    if name in standalone:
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
