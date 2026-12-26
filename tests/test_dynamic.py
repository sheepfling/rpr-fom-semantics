from pathlib import Path
from unittest import TestCase

from rpr_fom.rpr3 import DecodeError, dynamic, registry


class DynamicTests(TestCase):
    def test_fixture_coverage_and_round_trips(self) -> None:
        root = Path(__file__).resolve().parent
        metadata = {
            e.key: e
            for e in registry.entries()
            if e.kind
            in {"basic", "simple", "enum", "array", "fixed_record", "variant_record"}
        }
        strict = dynamic.Profile.STRICT_HLA
        coverage = set(dynamic.supported_keys(strict)) & metadata.keys()
        self.assertEqual(len(coverage), 674)
        blocked = (
            (root.parent / "docs" / "dynamic-profile-required.csv")
            .read_text()
            .splitlines()
        )
        self.assertEqual(set(blocked[1:]), metadata.keys() - coverage)

        seen: set[str] = set()
        paths = (root / "dynamic_vectors.tsv").read_text().splitlines()
        for line in paths:
            key, hex_wire = line.split("\t")
            seen.add(key)
            with self.subTest(key=key, wire=hex_wire):
                wire = b"" if hex_wire == "-" else bytes.fromhex(hex_wire)
                self.assertEqual(
                    dynamic.encode(key, dynamic.decode(key, memoryview(wire))), wire
                )
                self.assertEqual(
                    dynamic.encode(
                        key, dynamic.decode(key, wire, profile=strict), profile=strict
                    ),
                    wire,
                )
                with self.assertRaisesRegex(DecodeError, "wrong_size"):
                    dynamic.decode(key, wire + b"\0")
        self.assertEqual(seen, coverage)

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

    def test_strict_hla_rejects_rpr_extensions(self) -> None:
        key = "variant_record:EnvironmentRecVariantStruct"
        strict = dynamic.Profile.STRICT_HLA
        self.assertNotIn(key, dynamic.supported_keys(strict))
        self.assertIn(key, dynamic.supported_keys())
        with self.assertRaisesRegex(DecodeError, "unsupported"):
            dynamic.decode(key, b"", profile=strict)

    def test_signed_logical_time_limits(self) -> None:
        key = "fixed_record:RPRUserDefinedTag"
        for t in (-(2**63), -7, 2**63 - 1):
            wire = t.to_bytes(8, "big", signed=True) + b"\x01"
            self.assertEqual(dynamic.decode(key, wire), (t, 1))
            self.assertEqual(dynamic.encode(key, (t, 1)), wire)

    def test_default_profile_covers_every_remaining_catalog_key(self) -> None:
        strict = dynamic.Profile.STRICT_HLA
        root = Path(__file__).resolve().parent
        expected = {
            item.key
            for item in registry.entries()
            if item.kind
            in {"basic", "simple", "enum", "array", "fixed_record", "variant_record"}
        }
        self.assertEqual(len(expected), 710)
        self.assertLessEqual(expected, set(dynamic.supported_keys()))
        seen: set[str] = set()
        vectors = (root / "rpr_extended_vectors.tsv").read_text().splitlines()
        self.assertEqual(len(vectors), 111)
        for line in vectors:
            key, hex_data = line.split("\t")
            seen.add(key)
            with self.subTest(key=key, wire=hex_data):
                wire = b"" if hex_data == "-" else bytes.fromhex(hex_data)
                value = dynamic.decode(key, memoryview(wire))
                self.assertEqual(dynamic.encode(key, value), wire)
                with self.assertRaisesRegex(DecodeError, "wrong_size"):
                    dynamic.decode(key, wire + b"\0")
                for cut in range(len(wire)):
                    with self.assertRaises(DecodeError):
                        dynamic.decode(key, memoryview(wire)[:cut])
                with self.assertRaisesRegex(DecodeError, "unsupported"):
                    dynamic.decode(key, wire, profile=strict)
        self.assertEqual(seen, expected - set(dynamic.supported_keys(strict)))
        self.assertEqual(len(seen), 36)

    def test_grim_point_and_line_length_examples(self) -> None:
        profile = dynamic.Profile.RPR_3_0
        key = "variant_record:EnvironmentRecVariantStruct"
        # GRIM §6.9.5.1 specifies lengths 24 and 48 for these alternatives.
        # The selector values come from Annex A; the coordinates are fixture values.
        point = bytes.fromhex(
            "000a0000000000183ff000000000000040000000000000004008000000000000"
        )
        line_prefix = bytes.fromhex("000c000000000030")
        line = line_prefix + point[8:] * 2
        self.assertEqual(
            dynamic.decode(key, point, profile=profile), (655360, (1.0, 2.0, 3.0))
        )
        self.assertEqual(
            dynamic.encode(
                key, (786432, ((1.0, 2.0, 3.0), (1.0, 2.0, 3.0))), profile=profile
            ),
            line,
        )
        for incorrect in (0, 23, 25, 0xFFFFFFFF):
            changed = point[:4] + incorrect.to_bytes(4, "big") + point[8:]
            with self.assertRaisesRegex(DecodeError, "wrong_size"):
                dynamic.decode(key, changed, profile=profile)

    def test_opaque_unknown_frame_round_trips_without_guessing(self) -> None:
        profile = dynamic.Profile.RPR_3_0
        key = "variant_record:AttachedOrArticulatedPartParameterTypeVariantStruct"
        value = (0x28, b"\xf1\x22")
        framed = bytes.fromhex("2800000002000000f122")
        self.assertEqual(dynamic.encode(key, value, profile=profile), framed)
        self.assertEqual(dynamic.decode(key, framed, profile=profile), value)
        with self.assertRaisesRegex(DecodeError, "limit"):
            dynamic.decode(key, framed, profile=profile, node_limit=2)
        with self.assertRaisesRegex(TypeError, "invalid_value"):
            dynamic.encode(key, (0x28, (1,)), profile=profile)
