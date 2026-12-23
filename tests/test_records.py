"""Independent wire vectors for each generated record."""

import os
from dataclasses import dataclass
from pathlib import Path
from struct import error as StructError
from unittest import TestCase

from rpr3 import DecodeError, records

FLT = "3f800000c00000003f000000"  # 1, -2, 0.5
THREE = (1.0, -2.0, 0.5)


@dataclass(frozen=True, slots=True, kw_only=True)
class Case:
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
    Case(
        value=records.AccelerationVector(*THREE),
        stem="acceleration_vector",
        wire_hex=FLT,
    ),
    Case(
        value=records.AngularVelocityVector(*THREE),
        stem="angular_velocity_vector",
        wire_hex=FLT,
    ),
    Case(
        value=records.ClockTime(-7, 0xFEDCBA98),
        stem="clock_time",
        wire_hex="fffffff9fedcba98",
    ),
    Case(value=records.Dimension(*THREE), stem="dimension", wire_hex=FLT),
    Case(
        value=records.LocalEulerAngles(*THREE), stem="local_euler_angles", wire_hex=FLT
    ),
    Case(
        value=records.RelativePosition(*THREE), stem="relative_position", wire_hex=FLT
    ),
    Case(
        value=records.RelativeRangeBearing(1.0, -2.0),
        stem="relative_range_bearing",
        wire_hex=FLT[:16],
    ),
    Case(
        value=records.ScaledWorldOrientationQuaternion(0xABCD, *THREE),
        stem="scaled_world_orientation_quaternion",
        wire_hex="abcd0000" + FLT,
    ),
    Case(value=records.VelocityVector(*THREE), stem="velocity_vector", wire_hex=FLT),
)


class GeneratedRecords(TestCase):
    def test_generated_profile(self) -> None:
        lib = os.environ.get("RPR3_CABI_LIBRARY")
        abi = records.RecordsCAbi(Path(lib)) if lib else None
        for case in CASES:
            value = case.value
            typ = type(value)
            with self.subTest(record=typ.__name__):
                wire = bytes.fromhex(case.wire_hex)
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
                    self.assertEqual(getattr(abi, f"encode_{case.stem}")(value), wire)
                    decode = getattr(abi, f"decode_{case.stem}")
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
