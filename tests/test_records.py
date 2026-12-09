"""Independent wire vectors for each generated record."""

import os
from pathlib import Path
from struct import error as StructError
from unittest import TestCase

from rpr3 import DecodeError, EncodeBuffer, records

FLT = "3f800000c00000003f000000"  # 1, -2, 0.5
THREE = (1.0, -2.0, 0.5)
CASES = (
    (records.AccelerationVector, "acceleration_vector", THREE, FLT),
    (records.AngularVelocityVector, "angular_velocity_vector", THREE, FLT),
    (records.ClockTime, "clock_time", (-7, 0xFEDCBA98), "fffffff9fedcba98"),
    (records.Dimension, "dimension", THREE, FLT),
    (records.LocalEulerAngles, "local_euler_angles", THREE, FLT),
    (records.RelativePosition, "relative_position", THREE, FLT),
    (records.RelativeRangeBearing, "relative_range_bearing", (1.0, -2.0), FLT[:16]),
    (
        records.ScaledWorldOrientationQuaternion,
        "scaled_world_orientation_quaternion",
        (0xABCD, *THREE),
        "abcd0000" + FLT,
    ),
    (records.VelocityVector, "velocity_vector", THREE, FLT),
)


class GeneratedRecords(TestCase):
    def test_generated_profile(self) -> None:
        lib = os.environ.get("RPR3_CABI_LIBRARY")
        abi = records.RecordsCAbi(Path(lib)) if lib else None
        for typ, name, fields, expected in CASES:
            with self.subTest(record=typ.__name__):
                value = typ(*fields)
                wire = bytes.fromhex(expected)
                self.assertEqual(typ.wire_size, len(wire))
                self.assertEqual(typ.wire_alignment, 4)
                self.assertEqual(value.encode(), wire)
                target = bytearray(b"!" * (len(wire) + 2))
                self.assertEqual(value.encode_into(target, offset=1), len(wire))
                self.assertEqual(target, b"!" + wire + b"!")
                target[:] = b"!" * len(target)
                with EncodeBuffer(target) as prepared:
                    self.assertEqual(value.encode_into_prepared(prepared, offset=1), len(wire))
                self.assertEqual(target, b"!" + wire + b"!")
                self.assertEqual(typ.decode(wire), value)
                with self.assertRaisesRegex(DecodeError, "wrong_size"):
                    typ.decode(wire[:-1])
                if abi is not None:
                    self.assertEqual(getattr(abi, f"encode_{name}")(value), wire)
                    decode = getattr(abi, f"decode_{name}")
                    self.assertEqual(decode(wire), value)
                    with self.assertRaisesRegex(DecodeError, "wrong_size"):
                        decode(wire + b"\0")

    def test_native_path_does_not_silently_narrow_out_of_range_values(self) -> None:
        lib = os.environ.get("RPR3_CABI_LIBRARY")
        if not lib:
            self.skipTest("set RPR3_CABI_LIBRARY to run native round trips")
        abi = records.RecordsCAbi(Path(lib))
        with self.assertRaises(StructError):
            abi.encode_clock_time(records.ClockTime(-7, 2**32))
        with self.assertRaises(OverflowError):
            abi.encode_velocity_vector(records.VelocityVector(1e100, 0, 0))

    def test_native_float_special_values_are_wire_values(self) -> None:
        lib = os.environ.get("RPR3_CABI_LIBRARY")
        if not lib:
            self.skipTest("set RPR3_CABI_LIBRARY to run native round trips")
        abi = records.RecordsCAbi(Path(lib))
        wire = bytes.fromhex("7fc012347f80000080000000")
        for parsed in (
            records.VelocityVector.decode(wire),
            abi.decode_velocity_vector(wire),
        ):
            self.assertEqual(parsed.encode(), wire)
            self.assertEqual(abi.encode_velocity_vector(parsed), wire)
