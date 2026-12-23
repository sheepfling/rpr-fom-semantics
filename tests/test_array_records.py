import os
from ctypes import CDLL, POINTER, Structure, byref, c_int32, c_size_t, c_uint8, c_uint32
from dataclasses import dataclass
from unittest import TestCase

from rpr3 import DecodeError, Orientation
from rpr3.array_records import ClockTimeArray, OrientationArray
from rpr3.cabi import COrientation
from rpr3.records import ClockTime


class _ClockTime(Structure):
    """Independent ABI fixture matching the public C header."""

    _fields_ = [("hours", c_int32), ("time_past_the_hour", c_uint32)]


@dataclass(frozen=True, slots=True, kw_only=True)
class Case:
    stem: str
    native: type[_ClockTime] | type[COrientation]
    value: ClockTimeArray | OrientationArray
    wire_hex: str


VECTORS = (
    Case(
        stem="clock_time",
        native=_ClockTime,
        value=ClockTimeArray((ClockTime(-7, 0xFEDCBA98), ClockTime(0, 1))),
        wire_hex="00000002fffffff9fedcba980000000000000001",
    ),
    Case(
        stem="orientation",
        native=COrientation,
        value=OrientationArray((Orientation(-1, 2, -0.0),)),
        wire_hex="00000001bf8000004000000080000000",
    ),
)


class ArrayRecords(TestCase):
    def test_array_wires(self) -> None:
        for case in VECTORS:
            data = case.value
            with self.subTest(kind=type(data).__name__):
                typ = type(data)
                wire = bytes.fromhex(case.wire_hex)
                self.assertEqual(wire, data.encode())
                self.assertEqual(typ.decode(wire), data)
                self.assertEqual(data.encoded_size, len(wire))
                self.assertEqual(typ.decode(bytes(4)).records, ())
                for malformed in (wire[:-1], wire + bytes(1), b"\x7f\xff\xff\xff"):
                    with self.assertRaisesRegex(DecodeError, "wrong_size"):
                        typ.decode(malformed)
                with self.assertRaisesRegex(DecodeError, "count_out_of_range"):
                    typ.decode(b"\xff\xff\xff\xff")

    def test_native_variable_array_buffers(self) -> None:
        path = os.environ.get("RPR3_CABI_LIBRARY")
        if not path:
            self.skipTest("set RPR3_CABI_LIBRARY to run native round trips")
        dll = CDLL(path)
        for case in VECTORS:
            stem = case.stem
            native = case.native
            with self.subTest(stem=stem):
                wire = bytes.fromhex(case.wire_hex)
                binary = (c_uint8 * len(wire)).from_buffer_copy(wire)
                decode = getattr(dll, f"rpr3_{stem}_array_decode")
                decode.argtypes = [
                    POINTER(c_uint8),
                    c_size_t,
                    POINTER(native),
                    c_size_t,
                    POINTER(c_size_t),
                ]
                encode = getattr(dll, f"rpr3_{stem}_array_encode")
                encode.argtypes = [
                    POINTER(native),
                    c_size_t,
                    POINTER(c_uint8),
                    c_size_t,
                    POINTER(c_size_t),
                ]
                count = c_size_t(99)
                self.assertEqual(decode(binary, len(wire), None, 0, byref(count)), 11)
                self.assertEqual(count.value, 99)
                out = (native * 2)()
                self.assertEqual(decode(binary, len(wire) - 1, out, 2, byref(count)), 2)
                self.assertEqual(count.value, 99)
                self.assertEqual(decode(binary, len(wire), out, 2, byref(count)), 0)
                self.assertEqual(count.value, int.from_bytes(wire[:4], "big"))
                target = (c_uint8 * (len(wire) + 2))(*([0xA5] * (len(wire) + 2)))
                size = c_size_t(99)
                self.assertEqual(
                    encode(out, count.value, target, len(wire) - 1, byref(size)), 11
                )
                self.assertEqual(bytes(target), b"\xa5" * len(target))
                self.assertEqual(size.value, 99)
                self.assertEqual(
                    encode(out, count.value, target, len(target), byref(size)), 0
                )
                self.assertEqual(size.value, len(wire))
                self.assertEqual(bytes(target), wire + b"\xa5\xa5")
