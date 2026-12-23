"""Select XML-defined arrays of Annex A scalar elements with known layout."""

from __future__ import annotations

import re
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final

SCALAR_KINDS: Final = frozenset({"basic", "simple", "enum"})
MAX_COUNT: Final = 0x7FFFFFFF

# IEEE 1516.2-2010 Table 28: character/code-unit and byte representations.
# These are decoded as numbers, not as locale text or normalized Unicode.
HLA_ARRAY_SCALARS: Final = MappingProxyType({"HLAASCIIchar": "B", "HLAbyte": "B", "HLAunicodeChar": "H"})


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
