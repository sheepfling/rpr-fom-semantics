"""Independent byte vectors for the neutral Annex A geometry profile."""

import os
from pathlib import Path
from unittest import TestCase

from rpr3 import DecodeError, Location, Orientation
from rpr3 import composite_records as cr
from rpr3.records import AngularVelocityVector, Dimension, VelocityVector

P = ("location", Location(1, 2, 3), "3ff000000000000040000000000000004008000000000000")
V = ("velocity_vector", VelocityVector(1, 2, 3), "3f8000004000000040400000")
W = ("angular_velocity_vector", AngularVelocityVector(1, 2, 3), V[2])
O = ("orientation", Orientation(1, 2, 3), V[2])
D = ("dimension", Dimension(1, 2, 3), V[2])
F = ("float", 1.0, "3f800000")

CASES = (
    ("Cone1GeomRec", "cone1_geom_rec", (P, O, F, F)),
    ("Cone2GeomRec", "cone2_geom_rec", (P, O, V, W, F, F, F, F)),
    ("Ellipsoid1GeomRec", "ellipsoid1_geom_rec", (P, D, O)),
    ("Ellipsoid2GeomRec", "ellipsoid2_geom_rec", (P, D, V, O, V, W)),
    ("Line1GeomRec", "line1_geom_rec", (P, P)),
    ("Line2GeomRec", "line2_geom_rec", (P, P, V, V)),
    ("Point2GeomRec", "point2_geom_rec", (P, V)),
    ("RectVol1GeomRec", "rect_vol1_geom_rec", (P, D, O)),
    ("RectVol3GeomRec", "rect_vol3_geom_rec", (P, D, O)),
    ("Sphere1GeomRec", "sphere1_geom_rec", (P, F)),
    ("Sphere2GeomRec", "sphere2_geom_rec", (P, F, F, V, W)),
)


class CompositeRecords(TestCase):
    def test_construct_native_geometry_from_public_types(self) -> None:
        from rpr3.records import CAngularVelocityVector, CDimension, CVelocityVector

        value = cr.CEllipsoid2GeomRec(
            sigma_value=CDimension(1, 2, 3),
            velocity=CVelocityVector(4, 5, 6),
            angular_velocity=CAngularVelocityVector(7, 8, 9),
        )
        self.assertEqual(value.sigma_value.x_axis_length, 1)
        self.assertEqual(value.velocity.y_velocity, 5)
        self.assertEqual(value.angular_velocity.z_angular_velocity, 9)

    def test_every_nested_record(self) -> None:
        path = os.environ.get("RPR3_CABI_LIBRARY")
        abi = cr.CompositeRecordsCAbi(Path(path)) if path else None
        for kind, key, vector in CASES:
            with self.subTest(record=kind):
                typ = getattr(cr, kind)
                value = typ(*(value for _, value, _ in vector))
                wire = bytes.fromhex("".join(encoded for _, _, encoded in vector))
                self.assertEqual(typ.wire_size, len(wire))
                self.assertEqual(typ.wire_alignment, 8)
                self.assertEqual(value.encode(), wire)
                target = bytearray(b"!" * (len(wire) + 2))
                self.assertEqual(value.encode_into(target, offset=1), len(wire))
                self.assertEqual(target, b"!" + wire + b"!")
                self.assertEqual(typ.decode(wire), value)
                with self.assertRaisesRegex(DecodeError, "wrong_size"):
                    typ.decode(wire[:-1])
                if abi:
                    decode = getattr(abi, f"decode_{key}")
                    encode = getattr(abi, f"encode_{key}")
                    parsed = decode(wire)
                    self.assertEqual(encode(parsed), wire)
                    with self.assertRaisesRegex(DecodeError, "wrong_size"):
                        decode(wire + bytes(1))
