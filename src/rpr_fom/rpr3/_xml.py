"""Read the pinned XML modules only when structural data is requested."""

from collections.abc import Mapping
from dataclasses import dataclass
from functools import cache
from importlib.resources import files
from lzma import decompress
from types import MappingProxyType
from typing import Final
from xml.etree import ElementTree as ET

KINDS: Final = MappingProxyType(
    {
        "basicData": "basic",
        "simpleData": "simple",
        "enumeratedData": "enum",
        "arrayData": "array",
        "fixedRecordData": "fixed_record",
        "variantRecordData": "variant_record",
    }
)


@cache
def roots() -> Mapping[str, ET.Element]:
    """Share the pinned, read-only tree across indexes for the process lifetime."""
    source = files("rpr_fom.rpr3").joinpath("_data/annex.xml.xz")
    bundle = ET.fromstring(decompress(source.read_bytes()))
    return MappingProxyType({module.attrib["name"]: module[0] for module in bundle})


def local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def cell(entry: ET.Element, field: str) -> str:
    namespace, separator, _ = entry.tag.rpartition("}")
    return entry.findtext(namespace + separator + field, "").strip()


def declaration_key(element: ET.Element, parent_key: str) -> str:
    tag = local(element.tag)
    if not len(element) and tag != "discriminant":
        return ""
    name = cell(element, "name")
    owner = parent_key.partition(":")[2]
    if tag in KINDS:
        return f"{KINDS[tag]}:{name}"
    if tag in {"objectClass", "interactionClass"}:
        kind = "object_class" if tag == "objectClass" else "interaction_class"
        return (
            f"{kind}:{owner}.{name}"
            if parent_key.startswith(kind + ":")
            else f"{kind}:{name}"
        )
    if tag in {"field", "attribute", "parameter", "alternative"} or (
        tag == "enumerator" and name
    ):
        kind = "variant_arm" if tag == "alternative" else tag
        return f"{kind}:{owner}.{name}"
    if tag == "discriminant":
        return f"discriminant:{owner}.{(element.text or '').strip()}"
    return ""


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
