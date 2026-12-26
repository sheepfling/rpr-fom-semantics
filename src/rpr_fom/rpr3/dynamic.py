"""Registry-keyed, recursive HLA wire codecs for heterogeneous values."""

import json
from collections.abc import Buffer, Mapping
from dataclasses import dataclass
from enum import Enum
from functools import cache
from importlib.resources import files
from itertools import islice
from struct import Struct
from struct import error as StructError
from types import MappingProxyType
from typing import Literal

from . import DecodeError, _wire_view
from ._declarations import children, variant_arms

__all__ = [
    "Profile",
    "Value",
    "WireSpan",
    "decode",
    "encode",
    "explain",
    "supported_keys",
]

type Value = int | float | bytes | tuple[Value, ...]


class Profile(Enum):
    """Select strict HLA encodings or the additional RPR 3.0 layouts."""

    STRICT_HLA = "strict-hla"
    RPR_3_0 = "rpr-3.0"


@dataclass(frozen=True, slots=True, kw_only=True)
class _Edge:
    datatype: str
    selector: int


@dataclass(frozen=True, slots=True, kw_only=True)
class _IntegerBounds:
    minimum: int
    maximum: int


@dataclass(frozen=True, slots=True, kw_only=True)
class _Layout:
    kind: Literal["scalar", "record", "fixed", "counted", "variant", "extended"]
    align: int
    scalar: Struct | None
    low: int
    high: int
    edges: tuple[_Edge, ...]
    requires_rpr: bool

    @property
    def integer_bounds(self) -> _IntegerBounds | None:
        if self.scalar is None or self.scalar.format[-1] in "fd":
            return None
        width = 8 * self.scalar.size
        if self.scalar.format[-1].isupper():
            return _IntegerBounds(minimum=0, maximum=(1 << width) - 1)
        limit = 1 << (width - 1)
        return _IntegerBounds(minimum=-limit, maximum=limit - 1)


@cache
def _layouts() -> Mapping[str, _Layout]:
    layouts: dict[str, _Layout] = {}
    source = files("rpr_fom.rpr3").joinpath("_data").joinpath("dynamic_layouts.jsonl")
    for line in source.read_text(encoding="utf-8").splitlines():
        key, kind, align, code, low, high, edges, requires_rpr = json.loads(line)
        layouts[key] = _Layout(
            kind=kind,
            align=align,
            scalar=Struct(">" + code) if code else None,
            low=low,
            high=high,
            edges=tuple(_Edge(datatype=name, selector=tag) for name, tag in edges),
            requires_rpr=requires_rpr,
        )
    return MappingProxyType(layouts)


@cache
def _fixed_size(key: str) -> int | None:
    shape = _layouts()[key]
    if shape.scalar:
        return shape.scalar.size
    if shape.kind == "fixed":
        child = shape.edges[0].datatype
        size = _fixed_size(child)
        if size is None:
            return None
        stride = size + (-size % _layouts()[child].align)
        return (shape.low - 1) * stride + size if shape.low else 0
    if shape.kind == "record":
        total = 0
        for edge in shape.edges:
            child = edge.datatype
            size = _fixed_size(child)
            if size is None:
                return None
            total += (-total % _layouts()[child].align) + size
        return total
    return None


def _allows_rpr(profile: Profile) -> bool:
    if profile is Profile.STRICT_HLA:
        return False
    if profile is Profile.RPR_3_0:
        return True
    raise TypeError("expected dynamic.Profile")


def supported_keys(profile: Profile = Profile.RPR_3_0) -> tuple[str, ...]:
    """Exact registry keys available under the selected wire profile."""
    allow_rpr = _allows_rpr(profile)
    return tuple(
        key for key, shape in _layouts().items() if not shape.requires_rpr or allow_rpr
    )


def _supported(key: str, profile: Profile) -> bool:
    allow_rpr = _allows_rpr(profile)
    shape = _layouts().get(key)
    return shape is not None and (not shape.requires_rpr or allow_rpr)


def _alt(shape: _Layout, discriminant: Value) -> str | None:
    return next(
        (
            edge.datatype
            for edge in islice(shape.edges, 1, None)
            if edge.selector == discriminant
        ),
        None,
    )


def _segment(key: str, index: int) -> str:
    # Only traces and failures need the registry field names.
    if _layouts()[key].kind == "record":
        return "." + children(key)[index].name
    return f"[{index}]"


def _unsupported(key: str) -> str:
    if key in _layouts():
        return f"{key} requires Profile.RPR_3_0"
    return f"Unknown codec key {key!r}. Use registry.search() to find an exact key."


@dataclass(frozen=True, slots=True)
class WireSpan:
    """One contiguous part of the original wire, including nonzero padding."""

    offset: int
    path: str
    data: bytes
    value: int | float | None


class _Reader:
    def __init__(
        self,
        wire: memoryview,
        budget: int,
        base: int = 0,
        trace: list[WireSpan] | None = None,
    ) -> None:
        self.wire = wire
        self.budget = budget
        self.pos = 0
        self.base = base
        self.trace = trace
        self.path = ""

    def take(self, n: int) -> memoryview:
        end = self.pos + n
        if end > len(self.wire):
            error = DecodeError("wrong_size")
            error.add_note(
                f"Need {n} bytes at offset {self.base + self.pos}, have {len(self.wire) - self.pos}"
            )
            raise error
        out = self.wire[self.pos : end]
        self.pos = end
        return out

    def _span(self, start: int, path: str, value: float | None = None) -> None:
        if self.trace is not None and self.pos > start:
            self.trace.append(
                WireSpan(
                    offset=self.base + start,
                    path=path.lstrip("."),
                    data=bytes(self.wire[start : self.pos]),
                    value=value,
                )
            )

    def _pad(self, size: int, path: str) -> None:
        if size:
            start = self.pos
            self.take(size)
            if self.trace is not None:
                self._span(start, path + ".<padding>")

    def next(self, key: str, path: str = "") -> Value:
        if self.budget <= 0:
            raise DecodeError("limit")
        self.budget -= 1
        shape = _layouts()[key]
        start = self.pos
        if shape.scalar:
            scalar = shape.scalar.unpack(self.take(shape.scalar.size))[0]
            if self.trace is not None:
                self._span(start, path or key, scalar)
            return scalar
        if shape.kind in ("extended", "variant"):
            tag_path = ""
            if self.trace is not None:
                tag_path = path + "." + children(key)[0].name
            tag = self.next(shape.edges[0].datatype, tag_path)
            selected = _alt(shape, tag)
            payload_path = ""
            if self.trace is not None:
                assert isinstance(tag, int)
                arm = variant_arms(key).get(tag)
                payload_path = path + "." + (arm.name if arm else "_payload")
            if shape.kind == "variant":
                if not selected:
                    return (tag,)
                self._pad((start - self.pos) % shape.low, path)
                try:
                    return tag, self.next(selected, payload_path)
                except DecodeError:
                    self.path = ".payload" + self.path
                    raise
            size = int.from_bytes(self.take(4), "big")
            if self.trace is not None:
                self._span(self.pos - 4, path + ".<length>", size)
            self._pad(shape.low, path)
            payload = self.take(size)
            if not selected:
                if self.budget <= 0:
                    raise DecodeError("limit")
                self.budget -= 1
                self._span(self.pos - size, payload_path)
                return tag, bytes(payload)
            bounded = _Reader(
                payload, self.budget, self.base + self.pos - size, self.trace
            )
            try:
                value = bounded.next(selected, payload_path)
            except DecodeError:
                self.path = ".payload" + bounded.path
                raise
            if bounded.pos != size:
                error = DecodeError("wrong_size")
                error.add_note(
                    f"{selected} consumed {bounded.pos} of {size} payload bytes"
                )
                raise error
            self.budget = bounded.budget
            return tag, value
        count = len(shape.edges) if shape.kind == "record" else shape.low
        if shape.kind == "counted":
            count = int.from_bytes(self.take(4), "big")
            if self.trace is not None:
                self._span(start, path + ".<count>", count)
            if not shape.low <= count <= shape.high:
                error = DecodeError("count_out_of_range")
                error.add_note(
                    f"Expected {shape.low} to {shape.high} elements, received {count}"
                )
                raise error
        if count > self.budget:
            raise DecodeError("limit")
        values: list[Value] = []
        for i in range(count):
            child = shape.edges[i if shape.kind == "record" else 0].datatype
            try:
                self._pad((start - self.pos) % _layouts()[child].align, path)
                child_path = path + _segment(key, i) if self.trace is not None else ""
                values.append(self.next(child, child_path))
            except DecodeError:
                self.path = _segment(key, i) + self.path
                raise
        return tuple(values)


class _Writer:
    def __init__(self, budget: int) -> None:
        self.budget = budget
        self.out = bytearray()
        self.path = ""

    def _payload(self, key: str, value: Value) -> None:
        try:
            self.next(key, value)
        except (TypeError, ValueError):
            self.path = ".payload" + self.path
            raise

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
                error = ValueError("invalid_value")
                error.add_note(
                    f"Expected {key.split(':')[-1]}, received {type(value).__name__} ({exc})"
                )
                raise error from exc
            return
        if not isinstance(value, tuple):
            error = TypeError("invalid_value")
            error.add_note(
                f"Expected a tuple for {key}, received {type(value).__name__}"
            )
            raise error
        if shape.kind == "extended":
            if len(value) != 2:
                error = ValueError("invalid_value")
                error.add_note(
                    f"Expected (discriminant, payload), received {len(value)} items"
                )
                raise error
            tag, body = value
            self.next(shape.edges[0].datatype, tag)
            length_at = len(self.out)
            self.out.extend(bytes(4 + shape.low))
            begin = len(self.out)
            selected = _alt(shape, tag)
            if selected:
                self._payload(selected, body)
            else:
                if not isinstance(body, bytes):
                    error = TypeError("invalid_value")
                    error.add_note(
                        f"Unknown selector {tag} requires bytes, received {type(body).__name__}"
                    )
                    raise error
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
                error = ValueError("invalid_value")
                error.add_note(
                    "Expected a variant discriminant, received an empty tuple"
                )
                raise error
            self.next(shape.edges[0].datatype, value[0])
            selected = _alt(shape, value[0])
            if len(value) != (2 if selected else 1):
                error = ValueError("invalid_value")
                expected = f"a {selected} payload" if selected else "no payload"
                error.add_note(
                    f"Selector {value[0]} expects {expected}, received {len(value) - 1} payload items"
                )
                raise error
            if selected:
                self.out.extend(bytes((start - len(self.out)) % shape.low))
                self._payload(selected, value[1])
            return
        if shape.kind == "record":
            if len(value) != len(shape.edges):
                fields = ", ".join(field.name for field in children(key))
                error = ValueError("invalid_value")
                error.add_note(
                    f"Expected {len(shape.edges)} fields ({fields}), received {len(value)}"
                )
                raise error
        else:
            if not shape.low <= len(value) <= shape.high:
                error = ValueError("count_out_of_range")
                error.add_note(
                    f"Expected {shape.low} to {shape.high} elements, received {len(value)}"
                )
                raise error
            if shape.kind == "counted":
                self.out.extend(len(value).to_bytes(4, "big"))
        if len(value) > self.budget:
            raise ValueError("limit")
        for i, item in enumerate(value):
            child = shape.edges[i if shape.kind == "record" else 0].datatype
            self.out.extend(bytes((start - len(self.out)) % _layouts()[child].align))
            try:
                self.next(child, item)
            except (TypeError, ValueError):
                self.path = _segment(key, i) + self.path
                raise


def decode(
    key: str,
    data: Buffer,
    *,
    node_limit: int = 1_000_000,
    profile: Profile = Profile.RPR_3_0,
) -> Value:
    """Decode one full value with no trailing bytes."""
    return _decode(key, data, node_limit, profile, None)


def explain(
    key: str,
    data: Buffer,
    *,
    node_limit: int = 1_000_000,
    profile: Profile = Profile.RPR_3_0,
) -> tuple[WireSpan, ...]:
    """Trace the actual decoder reads for one complete value."""
    spans: list[WireSpan] = []
    _decode(key, data, node_limit, profile, spans)
    return tuple(spans)


def _decode(
    key: str,
    data: Buffer,
    node_limit: int,
    profile: Profile,
    trace: list[WireSpan] | None,
) -> Value:
    if not _supported(key, profile):
        error = DecodeError("unsupported")
        error.add_note(_unsupported(key))
        raise error
    reader = _Reader(_wire_view(data), node_limit, trace=trace)
    try:
        value = reader.next(key)
    except DecodeError as exc:
        exc.add_note(f"While decoding {key}{reader.path}")
        raise
    if reader.pos != len(reader.wire):
        error = DecodeError("wrong_size")
        error.add_note(f"{key} consumed {reader.pos} of {len(reader.wire)} bytes")
        raise error
    return value


def encode(
    key: str,
    value: Value,
    *,
    node_limit: int = 1_000_000,
    profile: Profile = Profile.RPR_3_0,
) -> bytes:
    """Encode a value; records and arrays are ordered tuples."""
    if not _supported(key, profile):
        error = ValueError("unsupported")
        error.add_note(_unsupported(key))
        raise error
    writer = _Writer(node_limit)
    try:
        writer.next(key, value)
    except (ValueError, TypeError) as exc:
        exc.add_note(f"While encoding {key}{writer.path}")
        raise
    return bytes(writer.out)
