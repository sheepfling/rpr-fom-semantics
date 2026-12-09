"""Validate native, Python and wire parity under both catalog profiles."""

import os
from pathlib import Path
from unittest import TestCase, skipUnless

from rpr3_semantics import DecodeError, dynamic, registry
from rpr3_semantics.catalog_cabi import CatalogCAbi


class CatalogNamesTests(TestCase):
    def test_c_names_cover_all_datatypes_and_every_fixed_field(self) -> None:
        root = Path(__file__).resolve().parents[1]
        text = (root / "include/rpr3/catalog_cabi_names.inc").read_text()
        target_types = [
            entry
            for entry in registry.entries()
            if entry.kind
            in {"basic", "simple", "enum", "array", "fixed_record", "variant_record"}
        ]
        self.assertEqual(len(target_types), 710)
        self.assertEqual(
            text.count("static const rpr3_catalog_type "), len(target_types)
        )
        for entry in target_types:
            self.assertIn(f"rpr3_type_{entry.kind}_{entry.name} =", text)
            self.assertIn(f'"{entry.key}", sizeof', text)
        fields = [entry for entry in registry.entries() if entry.kind == "field"]
        self.assertEqual(text.count("enum { rpr3_field_"), len(fields))
        for field in fields:
            owner = field.owner.split(":", 1)[1]
            self.assertIn(
                f"rpr3_field_{owner}_{field.name} = {field.ordinal - 1}", text
            )


@skipUnless(os.environ.get("RPR3_CABI_LIBRARY"), "requires native catalog library")
class CatalogAbiTests(TestCase):
    def test_every_catalog_datatype_passes_across_flat_abi(self) -> None:
        root = Path(__file__).resolve().parent
        native = CatalogCAbi(Path(os.environ["RPR3_CABI_LIBRARY"]))
        keys: set[str] = set()
        n = 0
        for name, profile in (
            ("dynamic_vectors.tsv", dynamic.Profile.STRICT_HLA),
            ("rpr_extended_vectors.tsv", dynamic.Profile.RPR_ALIGNED_U32),
        ):
            for line in (root / name).read_text().splitlines():
                key, hex_bytes = line.split("\t")
                wire = b"" if hex_bytes == "-" else bytes.fromhex(hex_bytes)
                with self.subTest(key=key, fixture=n):
                    expected = dynamic.decode(key, wire, profile=profile)
                    decoded = native.decode(
                        key, memoryview(b"x" + wire)[1:], profile=profile
                    )
                    self.assertEqual(decoded, expected)
                    self.assertEqual(
                        native.encode(key, expected, profile=profile), wire
                    )
                keys.add(key)
                n += 1
        self.assertEqual(n, 867)
        self.assertEqual(len(keys), 710)

    def test_rejects_unspecified_profile_and_bad_buffers(self) -> None:
        api = CatalogCAbi(Path(os.environ["RPR3_CABI_LIBRARY"]))
        with self.assertRaisesRegex(DecodeError, "unsupported"):
            api.decode("variant_record:EnvironmentRecVariantStruct", b"")
        with self.assertRaisesRegex(DecodeError, "wrong_size"):
            api.decode("fixed_record:LocationStruct", bytes(25))
        self.assertEqual(api.encode("array:RPRnoData", ()), b"")
        self.assertEqual(api.decode("array:RPRnoData", b""), ())
