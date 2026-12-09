from pathlib import Path
from unittest import TestCase

from rpr3 import (
    DecodeError,
    EntityIdentifier,
    EntityType,
    FederateIdentifier,
    Location,
    Orientation,
)


class GoldenRecords(TestCase):
    def test_wire_sizes_without_instances(self) -> None:
        self.assertEqual(FederateIdentifier.wire_size, 4)
        self.assertEqual(EntityIdentifier.wire_size, 6)
        self.assertEqual(EntityType.wire_size, 8)
        self.assertEqual(Location.wire_size, 24)
        self.assertEqual(Orientation.wire_size, 12)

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
                        target = bytearray(b"!" * (len(data) + 2))
                        self.assertEqual(value.encode_into(target, offset=1), len(data))
                        self.assertEqual(target, b"!" + data + b"!")
                    case "type":
                        entity_type = EntityType.decode(data)
                        self.assertEqual(entity_type, EntityType(*map(int, raw)))
                        self.assertEqual(entity_type.encode(), data)
                        target = bytearray(b"!" * (len(data) + 2))
                        self.assertEqual(entity_type.encode_into(target, offset=1), len(data))
                        self.assertEqual(target, b"!" + data + b"!")
                    case "location":
                        loc = Location.decode(data)
                        self.assertEqual(loc, Location(*map(float, raw)))
                        self.assertEqual(loc.encode(), data)
                        target = bytearray(b"!" * (len(data) + 2))
                        self.assertEqual(loc.encode_into(target, offset=1), len(data))
                        self.assertEqual(target, b"!" + data + b"!")
                    case "orientation":
                        orientation = Orientation.decode(data)
                        self.assertEqual(orientation, Orientation(*map(float, raw)))
                        self.assertEqual(orientation.encode(), data)
                        target = bytearray(b"!" * (len(data) + 2))
                        self.assertEqual(orientation.encode_into(target, offset=1), len(data))
                        self.assertEqual(target, b"!" + data + b"!")
                    case _:
                        self.fail(f"unknown kind: {kind}")
        self.assertEqual(len(vectors), 8)

    def test_invalid_record_lengths(self) -> None:
        for cls, size in [
            (EntityIdentifier, 6),
            (EntityType, 8),
            (Location, 24),
            (Orientation, 12),
        ]:
            for length in [0, size - 1, size + 1]:
                with (
                    self.subTest(cls=cls, length=length),
                    self.assertRaisesRegex(DecodeError, "wrong_size"),
                ):
                    cls.decode(bytes(length))

    def test_special_float_wire_values(self) -> None:
        for cls, hex_data in [
            (Location, "7ff80000000012347ff00000000000008000000000000000"),
            (Orientation, "7fc01234ff80000080000000"),
        ]:
            with self.subTest(cls=cls):
                wire = bytes.fromhex(hex_data)
                record = cls.decode(wire)
                self.assertEqual(record.encode(), wire)

    def test_orientation_precision(self) -> None:
        self.assertNotEqual(Orientation(0.1, 0, 0).psi_rad, 0.1)
        with self.assertRaises(OverflowError):
            Orientation(1e99, 0, 0)

    def test_ranges(self) -> None:
        for bad in [-1, 65536, True]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                FederateIdentifier(bad, 0)
        with self.assertRaises(ValueError):
            EntityType(256, 0, 0, 0, 0, 0, 0)
