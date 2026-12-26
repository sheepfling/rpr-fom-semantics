"""Independent byte vectors for the neutral Annex A geometry profile."""

from dataclasses import dataclass
from typing import Final
from unittest import TestCase

from _integration import optional_cabi_library
from rpr_fom.rpr3 import DecodeError, EncodeBuffer, Location, Orientation
from rpr_fom.rpr3 import composite_records as cr
from rpr_fom.rpr3.records import (
    AngularVelocityVector,
    CAngularVelocityVector,
    CDimension,
    CVelocityVector,
    Dimension,
    VelocityVector,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Component:
    value: (
        Location
        | Orientation
        | VelocityVector
        | AngularVelocityVector
        | Dimension
        | float
    )
    wire_hex: str


_P: Final = Component(
    value=Location(1, 2, 3), wire_hex="3ff000000000000040000000000000004008000000000000"
)
_V: Final = Component(value=VelocityVector(1, 2, 3), wire_hex="3f8000004000000040400000")
_W: Final = Component(value=AngularVelocityVector(1, 2, 3), wire_hex=_V.wire_hex)
_O: Final = Component(value=Orientation(1, 2, 3), wire_hex=_V.wire_hex)
_D: Final = Component(value=Dimension(1, 2, 3), wire_hex=_V.wire_hex)
_F: Final = Component(value=1.0, wire_hex="3f800000")


@dataclass(frozen=True, slots=True, kw_only=True)
class Case:
    class_name: str
    stem: str
    fields: tuple[Component, ...]


CASES: Final = (
    Case(class_name="Cone1GeomRec", stem="cone1_geom_rec", fields=(_P, _O, _F, _F)),
    Case(
        class_name="Cone2GeomRec",
        stem="cone2_geom_rec",
        fields=(_P, _O, _V, _W, _F, _F, _F, _F),
    ),
    Case(class_name="Ellipsoid1GeomRec", stem="ellipsoid1_geom_rec", fields=(_P, _D, _O)),
    Case(
        class_name="Ellipsoid2GeomRec",
        stem="ellipsoid2_geom_rec",
        fields=(_P, _D, _V, _O, _V, _W),
    ),
    Case(class_name="Line1GeomRec", stem="line1_geom_rec", fields=(_P, _P)),
    Case(class_name="Line2GeomRec", stem="line2_geom_rec", fields=(_P, _P, _V, _V)),
    Case(class_name="Point2GeomRec", stem="point2_geom_rec", fields=(_P, _V)),
    Case(class_name="RectVol1GeomRec", stem="rect_vol1_geom_rec", fields=(_P, _D, _O)),
    Case(class_name="RectVol3GeomRec", stem="rect_vol3_geom_rec", fields=(_P, _D, _O)),
    Case(class_name="Sphere1GeomRec", stem="sphere1_geom_rec", fields=(_P, _F)),
    Case(class_name="Sphere2GeomRec", stem="sphere2_geom_rec", fields=(_P, _F, _F, _V, _W)),
)


class CompositeRecords(TestCase):
    def test_construct_native_geometry_from_public_types(self) -> None:
        value = cr.CEllipsoid2GeomRec(
            sigma_value=CDimension(1, 2, 3),
            velocity=CVelocityVector(4, 5, 6),
            angular_velocity=CAngularVelocityVector(7, 8, 9),
        )
        self.assertEqual(value.sigma_value.x_axis_length, 1)
        self.assertEqual(value.velocity.y_velocity, 5)
        self.assertEqual(value.angular_velocity.z_angular_velocity, 9)

    def test_every_nested_record(self) -> None:
        path = optional_cabi_library()
        abi = cr.CompositeRecordsCAbi(path) if path else None
        for case in CASES:
            with self.subTest(record=case.class_name):
                typ = getattr(cr, case.class_name)
                value = typ(*(field.value for field in case.fields))
                wire = bytes.fromhex("".join(field.wire_hex for field in case.fields))
                self.assertEqual(typ.wire_size, len(wire))
                self.assertEqual(typ.wire_alignment, 8)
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
                if abi:
                    decode = getattr(abi, f"decode_{case.stem}")
                    encode = getattr(abi, f"encode_{case.stem}")
                    parsed = decode(wire)
                    self.assertEqual(encode(parsed), wire)
                    with self.assertRaisesRegex(DecodeError, "wrong_size"):
                        decode(wire + bytes(1))
