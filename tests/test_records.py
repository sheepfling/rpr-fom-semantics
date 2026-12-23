"""Independent wire vectors for each generated record."""

import os
from pathlib import Path
from struct import error as StructError
from typing import NamedTuple
from unittest import TestCase

from rpr3 import DecodeError, records

FLT = "3f800000c00000003f000000"  # 1, -2, 0.5
THREE = (1.0, -2.0, 0.5)


class Case(NamedTuple):
    value: (
        records.AccelerationVector
        | records.AngularVelocityVector
        | records.ClockTime
        | records.Dimension
        | records.LocalEulerAngles
        | records.RelativePosition
        | records.RelativeRangeBearing
        | records.ScaledWorldOrientationQuaternion
        | records.VelocityVector
    )
    stem: str
    wire_hex: str


CASES = (
    Case(records.AccelerationVector(*THREE), "acceleration_vector", FLT),
    Case(records.AngularVelocityVector(*THREE), "angular_velocity_vector", FLT),
    Case(records.ClockTime(-7, 0xFEDCBA98), "clock_time", "fffffff9fedcba98"),
    Case(records.Dimension(*THREE), "dimension", FLT),
    Case(records.LocalEulerAngles(*THREE), "local_euler_angles", FLT),
    Case(records.RelativePosition(*THREE), "relative_position", FLT),
    Case(records.RelativeRangeBearing(1.0, -2.0), "relative_range_bearing", FLT[:16]),
    Case(
        records.ScaledWorldOrientationQuaternion(0xABCD, *THREE),
        "scaled_world_orientation_quaternion",
        "abcd0000" + FLT,
    ),
    Case(records.VelocityVector(*THREE), "velocity_vector", FLT),
)


class GeneratedRecords(TestCase):
    def test_generated_profile(self) -> None:
        lib = os.environ.get("RPR3_CABI_LIBRARY")
        abi = records.RecordsCAbi(Path(lib)) if lib else None
        for value, name, expected in CASES:
            typ = type(value)
            with self.subTest(record=typ.__name__):
                wire = bytes.fromhex(expected)
                self.assertEqual(typ.wire_size, len(wire))
                self.assertEqual(typ.wire_alignment, 4)
                self.assertEqual(value.encode(), wire)
                target = bytearray(b"!" * (len(wire) + 2))
                self.assertEqual(value.encode_into(target, offset=1), len(wire))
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
