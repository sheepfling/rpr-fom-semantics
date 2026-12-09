import os
from pathlib import Path
from unittest import TestCase, skipUnless

from rpr3_semantics import (
    DecodeError,
    EntityIdentifier,
    EntityType,
    Location,
    Orientation,
)
from rpr3_semantics.cabi import CAbi


@skipUnless(
    os.environ.get("RPR3_CABI_LIBRARY"),
    "set RPR3_CABI_LIBRARY to run native round trips",
)
class CAbiTests(TestCase):
    def test_both_directions_match_wire_and_pure_python(self) -> None:
        abi = CAbi(Path(os.environ["RPR3_CABI_LIBRARY"]))
        for line in (
            Path(__file__)
            .with_name("golden.txt")
            .read_text(encoding="ascii")
            .splitlines()
        ):
            kind, hex_data, *_ = line.split()
            wire = bytes.fromhex(hex_data)
            with self.subTest(kind=kind, wire=hex_data):
                match kind:
                    case "identifier":
                        self.assertEqual(
                            abi.decode_entity_identifier(wire),
                            EntityIdentifier.decode(wire),
                        )
                        self.assertEqual(
                            abi.encode(EntityIdentifier.decode(wire)), wire
                        )
                    case "type":
                        self.assertEqual(
                            abi.decode_entity_type(wire), EntityType.decode(wire)
                        )
                        self.assertEqual(abi.encode(EntityType.decode(wire)), wire)
                    case "location":
                        self.assertEqual(
                            abi.decode_location(wire), Location.decode(wire)
                        )
                        self.assertEqual(abi.encode(Location.decode(wire)), wire)
                    case "orientation":
                        value = Orientation.decode(wire)
                        self.assertEqual(abi.decode_orientation(wire), value)
                        self.assertEqual(abi.encode(value), wire)
                    case _:
                        self.fail(f"unknown kind {kind}")

    def test_invalid_buffers(self) -> None:
        abi = CAbi(Path(os.environ["RPR3_CABI_LIBRARY"]))
        with self.assertRaisesRegex(DecodeError, "wrong_size"):
            abi.decode_location(bytes(23))

    def test_special_floats_through_abi(self) -> None:
        abi = CAbi(Path(os.environ["RPR3_CABI_LIBRARY"]))
        for decode, hex_data in [
            (abi.decode_location, "7ff80000000012347ff00000000000008000000000000000"),
            (abi.decode_orientation, "7fc01234ff80000080000000"),
        ]:
            with self.subTest(decoder=decode.__name__):
                wire = bytes.fromhex(hex_data)
                record = decode(wire)
                self.assertFalse(record.is_finite())
                self.assertEqual(abi.encode(record), wire)
