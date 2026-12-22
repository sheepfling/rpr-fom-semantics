"""Cross-language value-tree adapter for the generated catalog C ABI."""

from __future__ import annotations

from collections.abc import Buffer as _Buffer
from collections.abc import Iterable as _Iterable
from ctypes import CDLL as _CDLL
from ctypes import POINTER as _POINTER
from ctypes import Array as _Array
from ctypes import Structure as _Structure
from ctypes import byref as _byref
from ctypes import c_char_p as _c_char_p
from ctypes import c_int32 as _c_int32
from ctypes import c_size_t as _c_size_t
from ctypes import c_uint8 as _c_uint8
from ctypes import c_uint32 as _c_uint32
from ctypes import c_uint64 as _c_uint64
from pathlib import Path as _Path
from struct import Struct as _Struct
from struct import error as _StructError
from typing import Final as _Final

from . import DecodeError as _DecodeError
from . import _wire_view
from . import dynamic as _dynamic

__all__ = [
    "CatalogCAbi",
]

# Value tags in the catalog C ABI.
_UNSIGNED: _Final = 0
_SIGNED: _Final = 1
_FLOAT32: _Final = 2
_FLOAT64: _Final = 3
_SEQUENCE: _Final = 4
_OPAQUE: _Final = 5
_NEED: _Final = 11
_STATUS: _Final = {
    1: "null_argument",
    2: "wrong_size",
    10: "count_out_of_range",
    11: "insufficient_capacity",
    20: "unsupported",
    21: "invalid_value",
    22: "limit",
    23: "allocation_failure",
}


class _Type(_Structure):
    _fields_ = [("key", _c_char_p), ("size", _c_size_t)]


class _Node(_Structure):
    bits: int
    offset: int
    count: int
    kind: int
    reserved: int
    _fields_ = [
        ("bits", _c_uint64),
        ("offset", _c_size_t),
        ("count", _c_size_t),
        ("kind", _c_uint32),
        ("reserved", _c_uint32),
    ]


def _profile(profile: _dynamic.Profile) -> int:
    if profile is _dynamic.Profile.STRICT_HLA:
        return 0
    if profile is _dynamic.Profile.RPR_3_0:
        return 1
    raise TypeError("expected dynamic.Profile")


def _buffer(data: _Buffer) -> _Array[_c_uint8]:
    view = _wire_view(data)
    return (_c_uint8 * len(view)).from_buffer_copy(view)


def _node_error(status: int) -> None:
    if status:
        raise _DecodeError(_STATUS.get(status, f"native_status_{status}"))


def _flatten(
    key: str, value: _dynamic.Value, nodes: list[_Node], opaque: bytearray
) -> None:
    if len(nodes) >= 1_000_000:
        raise ValueError("limit")
    shape = _dynamic._layouts()[key]
    if shape.scalar:
        code = shape.scalar.format[-1]
        try:
            raw = shape.scalar.pack(value)
        except (_StructError, OverflowError) as exc:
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
        arm = _dynamic._alt(shape, value[0])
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


_F32: _Final = _Struct(">f")
_F64: _Final = _Struct(">d")


def _unflatten(nodes: _Iterable[_Node], opaque: bytes) -> _dynamic.Value:
    cursor = iter(nodes)

    def visit() -> _dynamic.Value:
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
        raise _DecodeError("invalid_value")

    return visit()


class CatalogCAbi:
    """Use the native codec over structured Python values, not just bytes."""

    def __init__(self, library: _Path) -> None:
        self._library = _CDLL(str(library))
        self._decode = self._library.rpr3_catalog_decode
        self._decode.argtypes = [
            _Type,
            _c_uint32,
            _POINTER(_c_uint8),
            _c_size_t,
            _POINTER(_Node),
            _c_size_t,
            _POINTER(_c_uint8),
            _c_size_t,
            _POINTER(_c_size_t),
            _POINTER(_c_size_t),
        ]
        self._decode.restype = _c_int32
        self._encode = self._library.rpr3_catalog_encode
        self._encode.argtypes = [
            _Type,
            _c_uint32,
            _POINTER(_Node),
            _c_size_t,
            _POINTER(_c_uint8),
            _c_size_t,
            _POINTER(_c_uint8),
            _c_size_t,
            _POINTER(_c_size_t),
        ]
        self._encode.restype = _c_int32

    def decode(
        self,
        key: str,
        data: _Buffer,
        *,
        profile: _dynamic.Profile = _dynamic.Profile.RPR_3_0,
    ) -> _dynamic.Value:
        name = key.encode("utf-8")
        kind = _Type(name, len(name))
        wire = _buffer(data)
        mode = _profile(profile)
        nodes_needed, opaque_needed = _c_size_t(), _c_size_t()
        status = self._decode(
            kind,
            mode,
            wire,
            len(wire),
            None,
            0,
            None,
            0,
            _byref(nodes_needed),
            _byref(opaque_needed),
        )
        if status != _NEED:
            _node_error(status)
        nodes = (_Node * nodes_needed.value)()
        opaque = (_c_uint8 * opaque_needed.value)()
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
                _byref(nodes_needed),
                _byref(opaque_needed),
            )
        )
        return _unflatten(nodes, bytes(opaque))

    def encode(
        self,
        key: str,
        value: _dynamic.Value,
        *,
        profile: _dynamic.Profile = _dynamic.Profile.RPR_3_0,
    ) -> bytes:
        mode = _profile(profile)
        if not _dynamic._supported(key, profile):
            raise _DecodeError("unsupported")
        name = key.encode("utf-8")
        kind = _Type(name, len(name))
        entries: list[_Node] = []
        storage = bytearray()
        _flatten(key, value, entries, storage)
        nodes = (_Node * len(entries))(*entries)
        opaque = _buffer(storage)
        wire_needed = _c_size_t()
        status = self._encode(
            kind,
            mode,
            nodes,
            len(nodes),
            opaque,
            len(opaque),
            None,
            0,
            _byref(wire_needed),
        )
        if status != _NEED:
            _node_error(status)
        if wire_needed.value == 0:
            return b""
        wire = (_c_uint8 * wire_needed.value)()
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
                _byref(wire_needed),
            )
        )
        return bytes(wire)
