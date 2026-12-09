from pathlib import Path
from unittest import TestCase

from rpr3_semantics import (
    DecodeError,
    EntityIdentifier,
    EntityType,
    FederateIdentifier,
    Location,
    Orientation,
)


class GoldenRecords(TestCase):
    def test_shared_wire_values(self) -> None:
        vectors = (
            Path(__file__)
            .with_name("golden.txt")
            .read_text(encoding="ascii")
            .splitlines()
        )
        for vector in vectors:
            kind, wire, *raw = vector.split()
            data = bytes.fromhex(wire)
            with self.subTest(kind=kind, wire=wire):
                match kind:
                    case "identifier":
                        site, app, entity = map(int, raw)
                        value = EntityIdentifier.decode(data)
                        self.assertEqual(
                            value,
                            EntityIdentifier(FederateIdentifier(site, app), entity),
                        )
                        self.assertEqual(value.encode(), data)
                    case "type":
                        entity_type = EntityType.decode(data)
                        self.assertEqual(entity_type, EntityType(*map(int, raw)))
                        self.assertEqual(entity_type.encode(), data)
                    case "location":
                        loc = Location.decode(data)
                        self.assertEqual(loc, Location(*map(float, raw)))
                        self.assertEqual(loc.encode(), data)
                    case "orientation":
                        orientation = Orientation.decode(data)
                        self.assertEqual(orientation, Orientation(*map(float, raw)))
                        self.assertEqual(orientation.encode(), data)
                    case _:
                        self.fail(f"unknown kind: {kind}")
        self.assertEqual(len(vectors), 8)

    def test_invalid_record_lengths_and_nonfinite(self) -> None:
        for cls, size in [(EntityIdentifier, 6), (EntityType, 8), (Location, 24)]:
            for length in [0, size - 1, size + 1]:
                with (
                    self.subTest(cls=cls, length=length),
                    self.assertRaisesRegex(DecodeError, "wrong_size"),
                ):
                    cls.decode(bytes(length))
        with self.assertRaisesRegex(DecodeError, "nonfinite_location"):
            Location.decode(bytes.fromhex("7ff8000000000000" + "00" * 16))
        with self.assertRaisesRegex(DecodeError, "nonfinite_location"):
            Location(0, 0, float("inf"))

    def test_orientation_precision(self) -> None:
        self.assertNotEqual(Orientation(0.1, 0, 0).psi_rad, 0.1)
        with self.assertRaisesRegex(DecodeError, "nonfinite_orientation"):
            Orientation(1e99, 0, 0)
        with self.assertRaisesRegex(DecodeError, "nonfinite_orientation"):
            Orientation.decode(bytes.fromhex("7f800000" + "00" * 8))

    def test_ranges(self) -> None:
        for bad in [-1, 65536, True]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                FederateIdentifier(bad, 0)
        with self.assertRaises(ValueError):
            EntityType(256, 0, 0, 0, 0, 0, 0)
