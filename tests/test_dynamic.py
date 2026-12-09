from pathlib import Path
from unittest import TestCase

from rpr3_semantics import DecodeError, dynamic, registry


class DynamicTests(TestCase):
    def test_fixture_coverage_and_round_trips(self) -> None:
        root = Path(__file__).resolve().parent
        metadata = {
            e.key: e
            for e in registry.entries()
            if e.kind
            in {"basic", "simple", "enum", "array", "fixed_record", "variant_record"}
        }
        coverage = set(dynamic.supported_keys()) & metadata.keys()
        self.assertEqual(len(coverage), 674)
        blocked = (
            (root.parent / "docs" / "dynamic-unresolved.csv").read_text().splitlines()
        )
        self.assertEqual(set(blocked[1:]), metadata.keys() - coverage)

        seen = set()
        paths = (root / "dynamic_vectors.tsv").read_text().splitlines()
        self.assertEqual(len(paths), 89)
        for line in paths:
            key, hex_wire = line.split("\t")
            seen.add(key)
            with self.subTest(key=key, wire=hex_wire):
                wire = bytes.fromhex(hex_wire)
                self.assertEqual(
                    dynamic.encode(key, dynamic.decode(key, memoryview(wire))), wire
                )
                with self.assertRaisesRegex(DecodeError, "wrong_size"):
                    dynamic.decode(key, wire + b"\0")
        self.assertEqual(seen, {k for k in coverage if not metadata[k].codec})
        self.assertEqual(len(seen), 48)

    def test_reference_layout_and_no_matching_alternative(self) -> None:
        # GRIM §6.9.7 gives the record's 16-bit discriminator and two pad bytes.
        key = "variant_record:StationNameLocationVariantStruct"
        wire = bytes.fromhex("000f00003f800000c0000000")
        self.assertEqual(dynamic.decode(key, wire), (15, (1.0, -2.0)))
        self.assertEqual(dynamic.encode(key, (15, (1.0, -2.0))), wire)
        self.assertEqual(dynamic.decode(key, b"\0\0"), (0,))
        self.assertEqual(dynamic.encode(key, (0,)), b"\0\0")
        with self.assertRaisesRegex(ValueError, "invalid_value"):
            dynamic.encode(key, (15,))
        with self.assertRaisesRegex(DecodeError, "limit"):
            dynamic.decode(key, wire, node_limit=1)

    def test_fixed_record_with_variable_field(self) -> None:
        # A count-prefixed UTF-16 code-unit sequence, then a counted byte field.
        key = "fixed_record:AttributeValuePairStruct"
        picked = ((0x1234, 0x5678), (0x9A, 0xBC, 0xDE))
        wire = bytes.fromhex("0000000212345678000000039abcde")
        self.assertEqual(dynamic.encode(key, picked), wire)
        self.assertEqual(dynamic.decode(key, wire), picked)
        with self.assertRaisesRegex(DecodeError, "wrong_size"):
            dynamic.decode(key, wire[:-1])
        with self.assertRaisesRegex(DecodeError, "count_out_of_range"):
            dynamic.decode(key, bytes.fromhex("0000000212345678ffffffff"))

    def test_unverified_rpr_extensions_fail_closed(self) -> None:
        key = "variant_record:EnvironmentRecVariantStruct"
        self.assertNotIn(key, dynamic.supported_keys())
        with self.assertRaisesRegex(DecodeError, "unsupported"):
            dynamic.decode(key, b"")

    def test_signed_logical_time_limits(self) -> None:
        key = "fixed_record:RPRUserDefinedTag"
        for t in (-(2**63), -7, 2**63 - 1):
            wire = t.to_bytes(8, "big", signed=True) + b"\x01"
            self.assertEqual(dynamic.decode(key, wire), (t, 1))
            self.assertEqual(dynamic.encode(key, (t, 1)), wire)
