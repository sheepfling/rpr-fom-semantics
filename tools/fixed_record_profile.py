"""Find the closed subset of HLA fixed records with constant wire sizes."""

from collections.abc import Iterable
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final
from xml.etree import ElementTree as ET

from .scalar_array_profile import bounds


@dataclass(frozen=True, slots=True, kw_only=True)
class Scalar:
    code: str
    native: str
    bits: str
    ctypes: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Field:
    name: str
    offset: int
    scalar: Scalar


@dataclass(frozen=True, slots=True, kw_only=True)
class Record:
    name: str
    fields: tuple[Field, ...]
    fmt: str
    alignment: int
    width: int


_TAGS: Final = MappingProxyType({"basicData": "basic", "simpleData": "simple", "enumeratedData": "enum"})


def _cell(node: ET.Element, tag: str) -> str:
    return node.findtext(f"{{*}}{tag}", "").strip()


def fixed_records(roots: Iterable[ET.Element]) -> frozenset[str]:
    nodes = {
        _cell(entry, "name"): entry
        for root in roots
        for entry in root.findall("./{*}dataTypes/*/*")
    }
    tags = {name: entry.tag.rsplit("}", 1)[-1] for name, entry in nodes.items()}
    static = {name for name, tag in tags.items() if tag in _TAGS}
    for name, node in nodes.items():
        if tags[name] != "arrayData":
            continue
        element = _cell(node, "dataType")
        layout = bounds(
            _TAGS.get(
                tags.get(element, ""), "external_type" if element not in tags else ""
            ),
            _cell(node, "encoding"),
            _cell(node, "cardinality"),
            element_name=element,
        )
        if layout is not None and not layout.counted:
            static.add(name)
    candidates = {
        name: tuple(_cell(field, "dataType") for field in node.findall("{*}field"))
        for name, node in nodes.items()
        if tags[name] == "fixedRecordData"
        and _cell(node, "encoding") == "HLAfixedRecord"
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
