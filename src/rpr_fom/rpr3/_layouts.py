"""Resolve HLA and RPR wire layouts from the pinned declarations."""

from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from functools import cache
from struct import Struct
from types import MappingProxyType
from typing import Final, Literal
from xml.etree import ElementTree as ET

from ._declarations import Entry, entries
from ._framing import EXTENDED_LAYOUTS, RECORD_ALIGNMENTS
from ._profiles import HLA_ARRAY_SCALARS, MAX_COUNT, SCALAR_KINDS, bounds
from ._xml import cell, roots

_BASIC: Final = MappingProxyType(
    {
        8: "B",
        16: "H",
        32: "I",
        64: "Q",
    }
)
_EXTERNAL: Final = MappingProxyType(
    {
        "HLAfloat32BE": "f",
        "HLAfloat64BE": "d",
        "HLAinteger16BE": "h",
        "HLAinteger32BE": "i",
        "HLAoctet": "B",
    }
)


def scalar_formats(
    modules: Mapping[str, ET.Element], registry: Sequence[Entry]
) -> dict[str, str]:
    formats = {f"external_type:{name}": code for name, code in _EXTERNAL.items()}
    for path, root in modules.items():
        for basic in root.findall("./{*}dataTypes/*/{*}basicData"):
            name = cell(basic, "name")
            size = int(cell(basic, "size"))
            if (
                cell(basic, "endian") != "Big"
                or cell(basic, "encoding") != f"{size}-bit unsigned integer."
                or size not in _BASIC
            ):
                raise ValueError(f"unknown basic scalar encoding: {path}:{name}")
            formats[f"basic:{name}"] = _BASIC[size]

    for entry in registry:
        if entry.kind not in SCALAR_KINDS:
            continue
        code = formats.get(entry.key if entry.kind == "basic" else entry.datatype)
        if code is None:
            raise ValueError(
                f"{entry.key}: unsupported scalar encoding {entry.datatype}"
            )
        formats[entry.key] = code
    return {
        entry.key: formats[entry.key]
        for entry in registry
        if entry.kind in SCALAR_KINDS
    }


@dataclass(frozen=True, slots=True, kw_only=True)
class Edge:
    datatype: str
    selector: int = 0


@dataclass(frozen=True, slots=True, kw_only=True)
class _IntegerBounds:
    minimum: int
    maximum: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Layout:
    kind: Literal["scalar", "record", "fixed", "counted", "variant", "extended"]
    align: int
    scalar: Struct | None = None
    low: int = 0
    high: int = 0
    edges: tuple[Edge, ...] = ()
    requires_rpr: bool = False

    @property
    def integer_bounds(self) -> _IntegerBounds | None:
        if self.scalar is None or self.scalar.format[-1] in "fd":
            return None
        width = 8 * self.scalar.size
        if self.scalar.format[-1].isupper():
            return _IntegerBounds(minimum=0, maximum=(1 << width) - 1)
        limit = 1 << (width - 1)
        return _IntegerBounds(minimum=-limit, maximum=limit - 1)

    @property
    def code(self) -> str:
        return self.scalar.format[-1] if self.scalar else ""


def build(
    entries: Sequence[Entry], scalar_table: Mapping[str, str]
) -> dict[str, Layout]:
    index = {entry.key: entry for entry in entries}
    children: dict[str, list[Entry]] = defaultdict(list)
    for item in entries:
        children[item.owner].append(item)
    formats = dict(scalar_table)
    formats.update(
        {f"external_type:{name}": code for name, code in HLA_ARRAY_SCALARS.items()}
    )
    # GRIM §6.8 names the signed 64-bit logical-time type; OMT Table 28
    # specifies the underlying HLAinteger64BE representation.
    formats["external_type:HLAinteger64Time"] = "q"
    shapes: dict[str, Layout] = {}
    for key, code in formats.items():
        wire = Struct(">" + code)
        shapes[key] = Layout(kind="scalar", align=wire.size, scalar=wire)
    # IEEE 1516.2-2010 Table 35: an HLAvariableArray of HLAunicodeChar.
    shapes["external_type:HLAunicodeString"] = Layout(
        kind="counted",
        align=4,
        low=0,
        high=MAX_COUNT,
        edges=(Edge(datatype="external_type:HLAunicodeChar"),),
    )
    declared = {e.name for e in entries if e.encoding == "RPRextendedVariantRecord"}
    if drift := declared ^ EXTENDED_LAYOUTS.keys():
        raise ValueError(f"Annex B extended framing table drift: {sorted(drift)}")
    pending = {
        item.key: item
        for item in entries
        if item.encoding
        in {
            "HLAfixedRecord",
            "HLAfixedArray",
            "HLAvariableArray",
            "HLAvariantRecord",
            "RPRextendedVariantRecord",
        }
        and item.key.partition(":")[0] in {"array", "fixed_record", "variant_record"}
    }
    while pending:
        prior = len(pending)
        for key, item in tuple(pending.items()):
            if item.encoding == "HLAfixedRecord":
                members = sorted(children[key], key=lambda x: x.ordinal)
                if not members or any(m.datatype not in shapes for m in members):
                    continue
                shape = Layout(
                    kind="record",
                    align=max(
                        RECORD_ALIGNMENTS.get(item.name, 1),
                        *(shapes[m.datatype].align for m in members),
                    ),
                    edges=tuple(Edge(datatype=m.datatype) for m in members),
                )
            elif item.encoding in {"HLAvariantRecord", "RPRextendedVariantRecord"}:
                arms = [x for x in children[key] if x.key.startswith("variant_arm:")]
                if item.datatype not in shapes or any(
                    x.datatype not in shapes for x in arms
                ):
                    continue
                disc = shapes[item.datatype]
                if disc.kind != "scalar" or disc.code in {"f", "d"}:
                    raise ValueError(f"{key}: invalid variant discriminant")
                selectors: dict[int, str] = {}
                for arm in arms:
                    for selector in arm.selectors:
                        value = int(index[selector].literal, 10)
                        previous = selectors.setdefault(value, arm.datatype)
                        if previous != arm.datatype:
                            raise ValueError(f"{key}: conflicting selector {value}")
                align = max((shapes[arm.datatype].align for arm in arms), default=1)
                extended = item.encoding == "RPRextendedVariantRecord"
                framing = EXTENDED_LAYOUTS[item.name] if extended else None
                if extended and (disc.align > 4 or align > 8):
                    raise ValueError(f"{key}: unsupported RPR 3.0 discriminator or arm")
                shape = Layout(
                    kind="extended" if extended else "variant",
                    align=framing.alignment if framing else max(disc.align, align),
                    low=framing.padding if framing else align,
                    edges=(
                        Edge(datatype=item.datatype),
                        *(
                            Edge(datatype=ty, selector=tag)
                            for tag, ty in sorted(selectors.items())
                        ),
                    ),
                )
            else:
                if item.datatype not in shapes:
                    continue
                cardinality = bounds("simple", item.encoding, item.cardinality)
                if cardinality is None:
                    raise ValueError(f"{key}: unsupported array cardinality")
                align = shapes[item.datatype].align
                shape = Layout(
                    kind="counted" if cardinality.counted else "fixed",
                    align=max(align, 4) if cardinality.counted else align,
                    low=cardinality.minimum,
                    high=cardinality.maximum,
                    edges=(Edge(datatype=item.datatype),),
                )
            del pending[key]
            requires_rpr = shape.kind == "extended" or any(
                shapes[edge.datatype].requires_rpr for edge in shape.edges
            )
            shapes[key] = replace(shape, requires_rpr=True) if requires_rpr else shape
        if prior == len(pending):
            break
    return shapes


@cache
def wire_layouts() -> Mapping[str, Layout]:
    shapes = build(entries(), scalar_formats(roots(), entries()))
    return MappingProxyType(dict(sorted(shapes.items())))
