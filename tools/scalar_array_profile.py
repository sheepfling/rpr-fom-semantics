"""Select XML-defined arrays of Annex A scalar elements with known layout."""

from __future__ import annotations

import re

SCALAR_KINDS = frozenset({"basic", "simple", "enum"})
MAX_COUNT = 0x7FFFFFFF

# IEEE 1516.2-2010 Table 28: character/code-unit and byte representations.
# These are decoded as numbers, not as locale text or normalized Unicode.
HLA_ARRAY_SCALARS = {"HLAASCIIchar": "B", "HLAbyte": "B", "HLAunicodeChar": "H"}


def bounds(
    element_kind: str, encoding: str, cardinality: str, *, element_name: str = ""
) -> tuple[int, int, bool] | None:
    if element_kind not in SCALAR_KINDS and not (
        element_kind == "external_type" and element_name in HLA_ARRAY_SCALARS
    ):
        return None
    if encoding == "HLAfixedArray" and re.fullmatch(r"[0-9]+", cardinality):
        count = int(cardinality)
        if count <= MAX_COUNT:
            return count, count, False
    if encoding == "HLAvariableArray":
        if cardinality == "Dynamic":
            return 0, MAX_COUNT, True
        if match := re.fullmatch(r"\[([0-9]+)\.\.([0-9]+)\]", cardinality):
            low, high = map(int, match.groups())
            if low <= high <= MAX_COUNT:
                return low, high, True
    raise ValueError(f"unsupported scalar array {encoding} cardinality {cardinality!r}")
