from collections import Counter
from unittest import TestCase

from rpr3_semantics.catalog import lookup, symbols
from rpr3_semantics.keys import Attribute, InteractionClass, ObjectClass


class CatalogTests(TestCase):
    def test_coverage_and_order(self) -> None:
        entries = symbols()
        keys = [entry.key for entry in entries]
        self.assertEqual(keys, sorted(set(keys)))
        self.assertEqual(len(keys), 1238)
        kinds = Counter(key.split(":", 1)[0] for key in keys)
        self.assertEqual(kinds["module"], 15)
        self.assertEqual(kinds["fixed_record"], 141)
        self.assertEqual(kinds["variant_record"], 19)
        self.assertEqual(
            sum(
                kinds[key]
                for key in (
                    "basic",
                    "simple",
                    "enum",
                    "array",
                    "fixed_record",
                    "variant_record",
                )
            ),
            710,
        )
        self.assertEqual(
            len({module for entry in entries for module in entry.modules}), 15
        )
        self.assertTrue(all(lookup(entry.key) == entry for entry in entries))

    def test_full_keys_literals_and_no_invented_codec(self) -> None:
        location = lookup("fixed_record:LocationStruct")
        assert location is not None
        self.assertEqual(location.codec, "standalone")
        spatial = lookup("variant_record:SpatialVariantStruct")
        assert spatial is not None
        self.assertIsNone(spatial.codec)
        member = lookup("field:LocationStruct.X")
        assert member is not None
        self.assertEqual(member.detail, "MeterFloat64")
        enum = lookup("enumerator:CountryEnum16.Other")
        assert enum is not None
        self.assertEqual(enum.detail, "0")
        self.assertIsNone(lookup("LocationStruct"))
        self.assertIsNone(lookup("fixed_record:locationstruct"))

    def test_named_keys_cover_the_runtime_registry(self) -> None:
        for group, prefix in (
            (ObjectClass, "object_class:"),
            (InteractionClass, "interaction_class:"),
            (Attribute, "attribute:"),
        ):
            expected = {
                entry.key for entry in symbols() if entry.key.startswith(prefix)
            }
            self.assertEqual(expected, {entry.registry_key for entry in group})
        self.assertEqual(ObjectClass.BaseEntity.value, "HLAobjectRoot.BaseEntity")
        self.assertEqual(
            Attribute.BaseEntity_EntityIdentifier.value,
            "HLAobjectRoot.BaseEntity.EntityIdentifier",
        )
