"""Cross-language value-tree adapter for the generated catalog C ABI."""

from __future__ import annotations

from collections.abc import Buffer, Iterable
from ctypes import (
    CDLL,
    POINTER,
    Array,
    Structure,
    byref,
    c_char_p,
    c_int32,
    c_size_t,
    c_uint8,
    c_uint32,
    c_uint64,
)
from pathlib import Path
from struct import Struct
from struct import error as StructError
from typing import Final

from . import DecodeError, _wire_view, dynamic

__all__ = [
    "CatalogCAbi",
]

# Value tags in the catalog C ABI.
_UNSIGNED: Final = 0
_SIGNED: Final = 1
_FLOAT32: Final = 2
_FLOAT64: Final = 3
_SEQUENCE: Final = 4
_OPAQUE: Final = 5
_NEED: Final = 11
_STATUS: Final = {
    1: "null_argument",
    2: "wrong_size",
    10: "count_out_of_range",
    11: "insufficient_capacity",
    20: "unsupported",
    21: "invalid_value",
    22: "limit",
    23: "allocation_failure",
}


class _Type(Structure):
    _fields_ = [("key", c_char_p), ("size", c_size_t)]


class _Node(Structure):
    bits: int
    offset: int
    count: int
    kind: int
    reserved: int
    _fields_ = [
        ("bits", c_uint64),
        ("offset", c_size_t),
        ("count", c_size_t),
        ("kind", c_uint32),
        ("reserved", c_uint32),
    ]


def _profile(profile: dynamic.Profile) -> int:
    if profile is dynamic.Profile.STRICT_HLA:
        return 0
    if profile is dynamic.Profile.RPR_3_0:
        return 1
    raise TypeError("expected dynamic.Profile")


def _buffer(data: Buffer) -> Array[c_uint8]:
    view = _wire_view(data)
    return (c_uint8 * len(view)).from_buffer_copy(view)


def _node_error(status: int) -> None:
    if status:
        raise DecodeError(_STATUS.get(status, f"native_status_{status}"))


def _flatten(
    key: str, value: dynamic.Value, nodes: list[_Node], opaque: bytearray
) -> None:
    if len(nodes) >= 1_000_000:
        raise ValueError("limit")
    shape = dynamic._layouts()[key]
    if shape.scalar:
        code = shape.scalar.format[-1]
        try:
            raw = shape.scalar.pack(value)
        except (StructError, OverflowError) as exc:
            raise ValueError("invalid_value") from exc
        if code in {"h", "i", "q"}:
            bits = int.from_bytes(raw, "big", signed=True) & 0xFFFFFFFFFFFFFFFF
            kind = _SIGNED
        else:
            bits = int.from_bytes(raw, "big")
            kind = {"f": _FLOAT32, "d": _FLOAT64}.get(code, _UNSIGNED)
        nodes.append(_Node(bits, 0, 0, kind, 0))
        return
    if not isinstance(value, tuple):
        raise TypeError("invalid_value")
    if len(value) > 1_000_000 - len(nodes) - 1:
        raise ValueError("limit")
    nodes.append(_Node(0, 0, len(value), _SEQUENCE, 0))
    if shape.kind in {"variant", "extended"}:
        if not value:
            raise ValueError("invalid_value")
        _flatten(shape.edges[0][0], value[0], nodes, opaque)
        arm = dynamic._alt(shape, value[0])
        if len(value) != (2 if arm or shape.kind == "extended" else 1):
            raise ValueError("invalid_value")
        if arm:
            _flatten(arm, value[1], nodes, opaque)
        elif shape.kind == "extended":
            body = value[1]
            if not isinstance(body, bytes):
                raise TypeError("invalid_value")
            nodes.append(_Node(0, len(opaque), len(body), _OPAQUE, 0))
            opaque.extend(body)
        return
    if shape.kind == "record" and len(value) != len(shape.edges):
        raise ValueError("invalid_value")
    if shape.kind in {"fixed", "counted"} and not shape.low <= len(value) <= shape.high:
        raise ValueError("count_out_of_range")
    for i, item in enumerate(value):
        child = shape.edges[i if shape.kind == "record" else 0][0]
        _flatten(child, item, nodes, opaque)


_F32: Final = Struct(">f")
_F64: Final = Struct(">d")


def _unflatten(nodes: Iterable[_Node], opaque: bytes) -> dynamic.Value:
    cursor = iter(nodes)

    def visit() -> dynamic.Value:
        node = next(cursor)
        if node.kind == _SEQUENCE:
            return tuple(visit() for _ in range(node.count))
        if node.kind == _OPAQUE:
            return opaque[node.offset : node.offset + node.count]
        if node.kind == _UNSIGNED:
            return node.bits
        if node.kind == _SIGNED:
            return node.bits if node.bits < 1 << 63 else node.bits - (1 << 64)
        if node.kind == _FLOAT32:
            return _F32.unpack(node.bits.to_bytes(4, "big"))[0]
        if node.kind == _FLOAT64:
            return _F64.unpack(node.bits.to_bytes(8, "big"))[0]
        raise DecodeError("invalid_value")

    return visit()


class CatalogCAbi:
    """Use the native codec over structured Python values, not just bytes."""

    def __init__(self, library: Path) -> None:
        """Load the catalog encoder and decoder from the supplied library path."""
        self._library = CDLL(str(library))
        self._decode = self._library.rpr3_catalog_decode
        self._decode.argtypes = [
            _Type,
            c_uint32,
            POINTER(c_uint8),
            c_size_t,
            POINTER(_Node),
            c_size_t,
            POINTER(c_uint8),
            c_size_t,
            POINTER(c_size_t),
            POINTER(c_size_t),
        ]
        self._decode.restype = c_int32
        self._encode = self._library.rpr3_catalog_encode
        self._encode.argtypes = [
            _Type,
            c_uint32,
            POINTER(_Node),
            c_size_t,
            POINTER(c_uint8),
            c_size_t,
            POINTER(c_uint8),
            c_size_t,
            POINTER(c_size_t),
        ]
        self._encode.restype = c_int32

    def decode(
        self,
        key: str,
        data: Buffer,
        *,
        profile: dynamic.Profile = dynamic.Profile.RPR_3_0,
    ) -> dynamic.Value:
        """Decode a complete wire value under the selected profile using its registry key."""
        name = key.encode("utf-8")
        kind = _Type(name, len(name))
        wire = _buffer(data)
        mode = _profile(profile)
        nodes_needed, opaque_needed = c_size_t(), c_size_t()
        status = self._decode(
            kind,
            mode,
            wire,
            len(wire),
            None,
            0,
            None,
            0,
            byref(nodes_needed),
            byref(opaque_needed),
        )
        if status != _NEED:
            _node_error(status)
        nodes = (_Node * nodes_needed.value)()
        opaque = (c_uint8 * opaque_needed.value)()
        _node_error(
            self._decode(
                kind,
                mode,
                wire,
                len(wire),
                nodes,
                len(nodes),
                opaque,
                len(opaque),
                byref(nodes_needed),
                byref(opaque_needed),
            )
        )
        return _unflatten(nodes, bytes(opaque))

    def encode(
        self,
        key: str,
        value: dynamic.Value,
        *,
        profile: dynamic.Profile = dynamic.Profile.RPR_3_0,
    ) -> bytes:
        """Encode a structured value under the selected profile using its registry key."""
        mode = _profile(profile)
        if not dynamic._supported(key, profile):
            raise DecodeError("unsupported")
        name = key.encode("utf-8")
        kind = _Type(name, len(name))
        entries: list[_Node] = []
        storage = bytearray()
        _flatten(key, value, entries, storage)
        nodes = (_Node * len(entries))(*entries)
        opaque = _buffer(storage)
        wire_needed = c_size_t()
        status = self._encode(
            kind,
            mode,
            nodes,
            len(nodes),
            opaque,
            len(opaque),
            None,
            0,
            byref(wire_needed),
        )
        if status != _NEED:
            _node_error(status)
        if wire_needed.value == 0:
            return b""
        wire = (c_uint8 * wire_needed.value)()
        _node_error(
            self._encode(
                kind,
                mode,
                nodes,
                len(nodes),
                opaque,
                len(opaque),
                wire,
                len(wire),
                byref(wire_needed),
            )
        )
        return bytes(wire)
