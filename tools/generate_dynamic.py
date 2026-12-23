"""Generate recursive HLA wire layouts from the resolved Annex A registry."""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass, replace
from struct import Struct
from typing import NamedTuple

from .generate_registry import Entry
from .rpr_3_0_framing import EXTENDED_LAYOUTS, RECORD_ALIGNMENTS
from .scalar_array_profile import HLA_ARRAY_SCALARS, MAX_COUNT, bounds


class Edge(NamedTuple):
    """Datatype and selector columns in the generated layout table."""

    datatype: str
    selector: int = 0


@dataclass(frozen=True)
class Layout:
    kind: str
    align: int
    code: str = ""
    low: int = 0
    high: int = 0
    edges: tuple[Edge, ...] = ()
    requires_rpr: bool = False


def align_up(pos: int, boundary: int) -> int:
    return pos + (-pos % boundary)


def build(entries: list[Entry], scalar_table: str) -> dict[str, Layout]:
    index = {entry.key: entry for entry in entries}
    children: dict[str, list[Entry]] = defaultdict(list)
    for item in entries:
        children[item.owner].append(item)
    formats = dict(line.split("\t") for line in scalar_table.splitlines())
    formats.update(
        {f"external_type:{name}": code for name, code in HLA_ARRAY_SCALARS.items()}
    )
    # GRIM §6.8 names the signed 64-bit logical-time type; OMT Table 28
    # specifies the underlying HLAinteger64BE representation.
    formats["external_type:HLAinteger64Time"] = "q"
    shapes = {
        key: Layout("scalar", Struct(">" + code).size, code)
        for key, code in formats.items()
    }
    # IEEE 1516.2-2010 Table 35: an HLAvariableArray of HLAunicodeChar.
    shapes["external_type:HLAunicodeString"] = Layout(
        "counted",
        4,
        low=0,
        high=MAX_COUNT,
        edges=(Edge(datatype="external_type:HLAunicodeChar"),),
    )
    declared = {e.name for e in entries if e.encoding == "RPRextendedVariantRecord"}
    if declared != EXTENDED_LAYOUTS.keys():
        raise ValueError(
            f"Annex B extended framing table drift: {sorted(declared ^ EXTENDED_LAYOUTS.keys())}"
        )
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
                    "record",
                    max(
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
                    for selector in arm.selectors.split(","):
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
                    "extended" if extended else "variant",
                    framing.alignment if framing else max(disc.align, align),
                    low=framing.padding if framing else align,
                    edges=(
                        Edge(datatype=item.datatype),
                        *(Edge(datatype=ty, selector=tag) for tag, ty in sorted(selectors.items())),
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
                    "counted" if cardinality.counted else "fixed",
                    max(align, 4) if cardinality.counted else align,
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


def samples(key: str, shapes: dict[str, Layout], turn: int = 0) -> list[bytes]:
    """Small deterministic fixtures, separate from either runtime implementation."""
    layout = shapes[key]
    if layout.kind == "scalar":
        return [Struct(">" + layout.code).pack(1 + turn % 101)]
    if layout.kind == "record":
        data = bytearray()
        for i, edge in enumerate(layout.edges):
            child = edge.datatype
            data.extend(bytes(-len(data) % shapes[child].align))
            data.extend(samples(child, shapes, turn + i)[0])
        return [bytes(data)]
    if layout.kind in {"variant", "extended"}:
        disc = shapes[layout.edges[0].datatype]
        prefix = Struct(">" + disc.code)
        used = {edge.selector for edge in layout.edges[1:]}
        unknown = next(tag for tag in range(128) if tag not in used)
        if layout.kind == "extended":

            def framed(tag: int, payload: bytes) -> bytes:
                discriminator = prefix.pack(tag)
                length = len(payload).to_bytes(4, "big")
                return discriminator + length + bytes(layout.low) + payload

            return [
                *[
                    framed(edge.selector, samples(edge.datatype, shapes, turn)[0])
                    for edge in layout.edges[1:]
                ],
                framed(unknown, b"\x12\x34"),
                framed(unknown, b""),
            ]
        out = [
            prefix.pack(edge.selector).ljust(align_up(prefix.size, layout.low), b"\x00")
            + samples(edge.datatype, shapes, turn)[0]
            for edge in layout.edges[1:]
        ]
        out.append(prefix.pack(unknown))
        return out
    counts = {layout.low, max(layout.low, min(layout.high, 2))}
    child = layout.edges[0].datatype
    out: list[bytes] = []
    for n in sorted(counts):
        if n > 256:
            raise ValueError(f"{key}: fixture exceeds 256 elements")
        data = bytearray(n.to_bytes(4, "big") if layout.kind == "counted" else b"")
        for i in range(n):
            data.extend(bytes(-len(data) % shapes[child].align))
            data.extend(samples(child, shapes, turn + i)[0])
        out.append(bytes(data))
    return out


def artifacts(entries: list[Entry], scalar_table: str) -> dict[str, str]:
    shapes = build(entries, scalar_table)
    indices = {key: i for i, key in enumerate(sorted(shapes))}
    headers = ["// Generated by tools/generate_dynamic.py. Do not edit."]
    rows: list[str] = []
    table: list[str] = []
    edge_rows: list[str] = []
    for key in indices:
        shape = shapes[key]
        escaped = json.dumps(key, ensure_ascii=True)
        code = repr(shape.code) if shape.code else "'\\0'"
        rows.append(
            f"    {{{escaped}, Kind::{shape.kind}, {code}, {shape.align}, "
            f"{shape.low}, {shape.high}, {len(edge_rows)}, {len(shape.edges)}, "
            f"{str(shape.requires_rpr).lower()}}},"
        )
        edge_rows.extend(f"    {{{indices[edge.datatype]}, {edge.selector}}}," for edge in shape.edges)
        table.append(
            json.dumps(
                [
                    key,
                    shape.kind,
                    shape.align,
                    shape.code,
                    shape.low,
                    shape.high,
                    shape.edges,
                    shape.requires_rpr,
                ],
                separators=(",", ":"),
                ensure_ascii=True,
            )
        )
    headers += ["inline constexpr Edge edges[] = {", *edge_rows, "};"]
    headers += ["inline constexpr Layout layouts[] = {", *rows, "};", ""]
    scoped = {
        e.key
        for e in entries
        if e.key.partition(":")[0]
        in {"basic", "simple", "enum", "array", "fixed_record", "variant_record"}
    }
    blockers = sorted(scoped - shapes.keys())
    if blockers:
        raise ValueError(f"missing dynamic layouts: {', '.join(blockers)}")
    fixtures = "".join(
        f"{key}\t{wire.hex() or '-'}\n"
        for key in sorted(scoped)
        if not shapes[key].requires_rpr
        for wire in samples(key, shapes)
    )
    extended = sorted(key for key in scoped if shapes[key].requires_rpr)
    extended_fixtures = "".join(
        f"{key}\t{wire.hex() or '-'}\n"
        for key in extended
        for wire in samples(key, shapes)
    )
    return {
        "include/rpr3/dynamic_data.inc": "\n".join(headers),
        "src/rpr3/_data/dynamic_layouts.jsonl": "\n".join(table) + "\n",
        "tests/dynamic_vectors.tsv": fixtures,
        "tests/rpr_extended_vectors.tsv": extended_fixtures,
        "docs/dynamic-profile-required.csv": "registry_key\n"
        + "".join(f"{key}\n" for key in extended),
    }
