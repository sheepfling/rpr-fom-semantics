"""Independent wire vectors for each generated record."""

from dataclasses import dataclass
from struct import error as StructError
from typing import Final
from unittest import TestCase

from _integration import cabi_library, optional_cabi_library
from rpr_fom.rpr3 import DecodeError, EncodeBuffer
from rpr_fom.rpr3.records import (
    AccelerationVector,
    AngularVelocityVector,
    ClockTime,
    Dimension,
    LocalEulerAngles,
    RecordsCAbi,
    RelativePosition,
    RelativeRangeBearing,
    ScaledWorldOrientationQuaternion,
    VelocityVector,
)

_FLT: Final = "3f800000c00000003f000000"  # 1, -2, 0.5
_THREE: Final = (1.0, -2.0, 0.5)


@dataclass(frozen=True, slots=True, kw_only=True)
class Case:
    value: (
        AccelerationVector
        | AngularVelocityVector
        | ClockTime
        | Dimension
        | LocalEulerAngles
        | RelativePosition
        | RelativeRangeBearing
        | ScaledWorldOrientationQuaternion
        | VelocityVector
    )
    stem: str
    wire_hex: str


CASES: Final = (
    Case(
        value=AccelerationVector(*_THREE),
        stem="acceleration_vector",
        wire_hex=_FLT,
    ),
    Case(
        value=AngularVelocityVector(*_THREE),
        stem="angular_velocity_vector",
        wire_hex=_FLT,
    ),
    Case(
        value=ClockTime(-7, 0xFEDCBA98),
        stem="clock_time",
        wire_hex="fffffff9fedcba98",
    ),
    Case(value=Dimension(*_THREE), stem="dimension", wire_hex=_FLT),
    Case(value=LocalEulerAngles(*_THREE), stem="local_euler_angles", wire_hex=_FLT),
    Case(value=RelativePosition(*_THREE), stem="relative_position", wire_hex=_FLT),
    Case(
        value=RelativeRangeBearing(1.0, -2.0),
        stem="relative_range_bearing",
        wire_hex=_FLT[:16],
    ),
    Case(
        value=ScaledWorldOrientationQuaternion(0xABCD, *_THREE),
        stem="scaled_world_orientation_quaternion",
        wire_hex="abcd0000" + _FLT,
    ),
    Case(value=VelocityVector(*_THREE), stem="velocity_vector", wire_hex=_FLT),
)


class GeneratedRecords(TestCase):
    def test_generated_profile(self) -> None:
        lib = optional_cabi_library()
        abi = RecordsCAbi(lib) if lib else None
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
                target[:] = b"!" * len(target)
                with EncodeBuffer(target) as writer:
                    self.assertEqual(writer.write(value, offset=1), len(wire))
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
        lib = cabi_library()
        abi = RecordsCAbi(lib)
        with self.assertRaises(StructError):
            abi.encode_clock_time(ClockTime(-7, 2**32))
        with self.assertRaises(OverflowError):
            abi.encode_velocity_vector(VelocityVector(1e100, 0, 0))

    def test_native_float_special_values_are_wire_values(self) -> None:
        lib = cabi_library()
        abi = RecordsCAbi(lib)
        wire = bytes.fromhex("7fc012347f80000080000000")
        for parsed in (
            VelocityVector.decode(wire),
            abi.decode_velocity_vector(wire),
        ):
            self.assertEqual(parsed.encode(), wire)
            self.assertEqual(abi.encode_velocity_vector(parsed), wire)
