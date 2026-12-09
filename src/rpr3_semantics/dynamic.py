"""Registry-keyed, recursive HLA wire codecs for heterogeneous values."""

import json
from collections.abc import Buffer
from dataclasses import dataclass
from enum import Enum
from functools import cache
from importlib.resources import files
from struct import Struct
from struct import error as StructError

from . import DecodeError, _wire_view

type Value = int | float | bytes | tuple[Value, ...]


class Profile(Enum):
    STRICT_HLA = "strict-hla"
    RPR_ALIGNED_U32 = "rpr-aligned-u32"


@dataclass(frozen=True, slots=True)
class _Layout:
    kind: str
    align: int
    scalar: Struct | None
    low: int
    high: int
    edges: tuple[tuple[str, int], ...]
    requires_rpr: bool


@cache
def _layouts() -> dict[str, _Layout]:
    layouts = {}
    source = files("rpr3_semantics").joinpath("dynamic_layouts.jsonl")
    for line in source.read_text(encoding="utf-8").splitlines():
        key, kind, align, code, low, high, edges, requires_rpr = json.loads(line)
        layouts[key] = _Layout(
            kind,
            align,
            Struct(">" + code) if code else None,
            low,
            high,
            tuple((name, tag) for name, tag in edges),
            requires_rpr,
        )
    return layouts


def supported_keys(profile: Profile = Profile.STRICT_HLA) -> tuple[str, ...]:
    """Exact registry keys available under the selected wire profile."""
    return tuple(
        key
        for key, shape in _layouts().items()
        if not shape.requires_rpr or profile is Profile.RPR_ALIGNED_U32
    )


def _supported(key: str, profile: Profile) -> bool:
    shape = _layouts().get(key)
    return shape is not None and (
        not shape.requires_rpr or profile is Profile.RPR_ALIGNED_U32
    )


def _alt(shape: _Layout, discriminant: Value) -> str | None:
    return next((child for child, tag in shape.edges[1:] if tag == discriminant), None)


class _Reader:
    def __init__(self, wire: memoryview, budget: int) -> None:
        self.wire = wire
        self.budget = budget
        self.pos = 0

    def take(self, n: int) -> memoryview:
        end = self.pos + n
        if end > len(self.wire):
            raise DecodeError("wrong_size")
        out = self.wire[self.pos : end]
        self.pos = end
        return out

    def next(self, key: str) -> Value:
        if self.budget <= 0:
            raise DecodeError("limit")
        self.budget -= 1
        shape = _layouts()[key]
        start = self.pos
        if shape.scalar:
            return shape.scalar.unpack(self.take(shape.scalar.size))[0]
        if shape.kind == "extended":
            tag = self.next(shape.edges[0][0])
            self.take((start - self.pos) % 4)
            size = int.from_bytes(self.take(4), "big")
            self.take((start - self.pos) % shape.low)
            payload = self.take(size)
            selected = _alt(shape, tag)
            if not selected:
                if self.budget <= 0:
                    raise DecodeError("limit")
                self.budget -= 1
                return tag, bytes(payload)
            bounded = _Reader(payload, self.budget)
            value = bounded.next(selected)
            if bounded.pos != size:
                raise DecodeError("wrong_size")
            self.budget = bounded.budget
            return tag, value
        if shape.kind == "variant":
            tag = self.next(shape.edges[0][0])
            selected = _alt(shape, tag)
            if not selected:
                return (tag,)
            self.take((start - self.pos) % shape.low)
            return tag, self.next(selected)
        count = len(shape.edges) if shape.kind == "record" else shape.low
        if shape.kind == "counted":
            count = int.from_bytes(self.take(4), "big")
            if not shape.low <= count <= shape.high:
                raise DecodeError("count_out_of_range")
        if count > self.budget:
            raise DecodeError("limit")
        values = []
        for i in range(count):
            child = shape.edges[i if shape.kind == "record" else 0][0]
            self.take((start - self.pos) % _layouts()[child].align)
            values.append(self.next(child))
        return tuple(values)


class _Writer:
    def __init__(self, budget: int) -> None:
        self.budget = budget
        self.out = bytearray()

    def next(self, key: str, value: Value) -> None:
        if self.budget <= 0:
            raise ValueError("limit")
        self.budget -= 1
        shape = _layouts()[key]
        start = len(self.out)
        if shape.scalar:
            try:
                self.out.extend(shape.scalar.pack(value))
            except (StructError, OverflowError) as exc:
                raise ValueError("invalid_value") from exc
            return
        if not isinstance(value, tuple):
            raise TypeError("invalid_value")
        if shape.kind == "extended":
            if len(value) != 2:
                raise ValueError("invalid_value")
            tag, body = value
            self.next(shape.edges[0][0], tag)
            self.out.extend(bytes((start - len(self.out)) % 4))
            length_at = len(self.out)
            self.out.extend(bytes(4))
            self.out.extend(bytes((start - len(self.out)) % shape.low))
            begin = len(self.out)
            selected = _alt(shape, tag)
            if selected:
                self.next(selected, body)
            else:
                if not isinstance(body, bytes):
                    raise TypeError("invalid_value")
                if self.budget <= 0:
                    raise ValueError("limit")
                if len(body) > 0xFFFFFFFF:
                    raise ValueError("count_out_of_range")
                self.budget -= 1
                self.out.extend(body)
            size = len(self.out) - begin
            if size > 0xFFFFFFFF:
                raise ValueError("count_out_of_range")
            self.out[length_at : length_at + 4] = size.to_bytes(4, "big")
            return
        if shape.kind == "variant":
            if not value:
                raise ValueError("invalid_value")
            self.next(shape.edges[0][0], value[0])
            selected = _alt(shape, value[0])
            if len(value) != (2 if selected else 1):
                raise ValueError("invalid_value")
            if selected:
                self.out.extend(bytes((start - len(self.out)) % shape.low))
                self.next(selected, value[1])
            return
        if shape.kind == "record":
            if len(value) != len(shape.edges):
                raise ValueError("invalid_value")
        else:
            if not shape.low <= len(value) <= shape.high:
                raise ValueError("count_out_of_range")
            if shape.kind == "counted":
                self.out.extend(len(value).to_bytes(4, "big"))
        if len(value) > self.budget:
            raise ValueError("limit")
        for i, item in enumerate(value):
            child = shape.edges[i if shape.kind == "record" else 0][0]
            self.out.extend(bytes((start - len(self.out)) % _layouts()[child].align))
            self.next(child, item)


def decode(
    key: str,
    data: Buffer,
    *,
    node_limit: int = 1_000_000,
    profile: Profile = Profile.STRICT_HLA,
) -> Value:
    """Decode one full value with no trailing bytes."""
    if not _supported(key, profile):
        raise DecodeError("unsupported")
    reader = _Reader(_wire_view(data), node_limit)
    value = reader.next(key)
    if reader.pos != len(reader.wire):
        raise DecodeError("wrong_size")
    return value


def encode(
    key: str,
    value: Value,
    *,
    node_limit: int = 1_000_000,
    profile: Profile = Profile.STRICT_HLA,
) -> bytes:
    """Encode a value; records and arrays are ordered tuples."""
    if not _supported(key, profile):
        raise ValueError("unsupported")
    writer = _Writer(node_limit)
    writer.next(key, value)
    return bytes(writer.out)
