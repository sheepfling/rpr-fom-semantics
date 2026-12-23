"""Exercise the buffer protocol in every decoder family."""

import os
from array import array
from collections.abc import Buffer, Callable, Iterable
from pathlib import Path
from typing import get_type_hints
from unittest import TestCase, skipUnless

from test_composite_records import CASES as COMPOSITE_CASES
from test_records import CASES as RECORD_CASES

from rpr3 import (
    DecodeError,
    EntityIdentifier,
    EntityType,
    Location,
    Orientation,
    array_records,
    cabi,
    composite_records,
    records,
    scalar_arrays,
    scalars,
)


def buffers(wire: bytes) -> Iterable[Buffer]:
    yield wire
    yield bytearray(wire)
    yield memoryview(wire)
    yield memoryview(b"_" + wire + b"_")[1:-1]
    yield memoryview(bytearray(wire)).cast("b")
    if len(wire) % 2 == 0 and wire:
        wide = array("H")
        wide.frombytes(wire)
        yield wide
        yield memoryview(wide)
        yield memoryview(wide).cast("B", shape=(2, len(wire) // 2))


class BufferDecoderTests(TestCase):
    def check_wire[Decoded](
        self,
        decode: Callable[[Buffer], Decoded],
        encode: Callable[[Decoded], bytes],
        wire: bytes,
    ) -> None:
        annotations = get_type_hints(decode)
        self.assertIs(annotations.get("data", annotations.get("wire")), Buffer)
        for source in buffers(wire):
            with self.subTest(codec=decode.__qualname__, buffer=type(source)):
                self.assertEqual(encode(decode(source)), wire)
        with self.assertRaisesRegex(DecodeError, "wrong_size"):
            decode(memoryview(wire + b"x"))
        raw = bytearray(len(wire) * 2)
        raw[::2] = wire
        with self.assertRaisesRegex(DecodeError, "non_contiguous_buffer"):
            decode(memoryview(raw)[::2])

    def test_pure_python_decoders(self) -> None:
        for typ in (EntityIdentifier, EntityType, Location, Orientation):
            self.check_wire(
                typ.decode, lambda item: item.encode(), bytes(typ.wire_size)
            )
        for case in RECORD_CASES:
            typ = type(case.value)
            self.check_wire(
                typ.decode, lambda item: item.encode(), bytes.fromhex(case.wire_hex)
            )
        for case in COMPOSITE_CASES:
            typ = getattr(composite_records, case.class_name)
            self.check_wire(
                typ.decode,
                lambda item: item.encode(),
                bytes.fromhex("".join(field.wire_hex for field in case.fields)),
            )
        for value in (
            array_records.ClockTimeArray((records.ClockTime(-7, 19),)),
            array_records.OrientationArray((Orientation(1, 2, -3),)),
        ):
            typ = type(value)
            self.check_wire(typ.decode, lambda item: item.encode(), value.encode())
        scalar = scalars.codecs()["basic:RPRunsignedInteger64BE"]
        self.check_wire(scalar.decode, scalar.encode, bytes.fromhex("fedcba9876543210"))
        for name in ("OpaqueDatum32", "UnsignedInteger16Array1Plus"):
            codec = scalar_arrays.codecs()[f"array:{name}"]
            wire = codec.encode([17] * max(2, codec.minimum_count))
            self.check_wire(codec.decode, codec.encode, wire)

    @skipUnless(os.environ.get("RPR3_CABI_LIBRARY"), "requires built C ABI")
    def test_native_wrappers(self) -> None:
        lib = Path(os.environ["RPR3_CABI_LIBRARY"])
        abi = cabi.CAbi(lib)
        for name, typ in (
            ("entity_identifier", EntityIdentifier),
            ("entity_type", EntityType),
            ("location", Location),
            ("orientation", Orientation),
        ):
            self.check_wire(
                getattr(abi, f"decode_{name}"), abi.encode, bytes(typ.wire_size)
            )
        generated = records.RecordsCAbi(lib)
        for case in RECORD_CASES:
            name = case.stem
            self.check_wire(
                getattr(generated, f"decode_{name}"),
                getattr(generated, f"encode_{name}"),
                bytes.fromhex(case.wire_hex),
            )
        nested = composite_records.CompositeRecordsCAbi(lib)
        for case in COMPOSITE_CASES:
            name = case.stem
            wire = bytes.fromhex("".join(field.wire_hex for field in case.fields))
            self.check_wire(
                getattr(nested, f"decode_{name}"),
                getattr(nested, f"encode_{name}"),
                wire,
            )
