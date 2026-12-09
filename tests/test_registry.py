from collections import Counter
from unittest import TestCase

from rpr3_semantics import registry


class RegistryTests(TestCase):
    def test_counts_and_reference_integrity(self) -> None:
        entries = registry.entries()
        keys = tuple(item.key for item in entries)
        self.assertEqual(len(keys), 13866)
        self.assertEqual(keys, tuple(sorted(set(keys))))
        self.assertEqual(
            Counter(x.kind for x in entries),
            {
                "array": 69,
                "attribute": 586,
                "basic": 4,
                "discriminant": 19,
                "enum": 402,
                "enumerator": 11335,
                "external_type": 10,
                "field": 580,
                "fixed_record": 141,
                "interaction_class": 100,
                "module": 15,
                "object_class": 95,
                "parameter": 334,
                "simple": 75,
                "variant_arm": 82,
                "variant_record": 19,
            },
        )
        self.assertEqual(sum(item.codec == "standalone" for item in entries), 26)
        for item in entries:
            for ref in (item.owner, item.datatype, *item.selectors):
                if ref:
                    self.assertIsNotNone(registry.lookup(ref), (item.key, ref))
        self.assertEqual(sum(len(item.selectors) for item in entries), 84)

    def test_record_order_and_links(self) -> None:
        fields = registry.children("fixed_record:LocationStruct")
        self.assertEqual(
            [(f.name, f.ordinal) for f in fields], [("X", 1), ("Y", 2), ("Z", 3)]
        )
        primitive = registry.lookup(fields[0].datatype)
        self.assertIsNotNone(primitive)
        assert primitive is not None
        self.assertEqual(primitive.datatype, "external_type:HLAfloat64BE")
        self.assertIsNone(registry.lookup("field:LocationStruct.x"))
        self.assertEqual(
            [
                x.kind
                for x in registry.children("variant_record:GridAxisDataVariantStruct")
            ],
            ["discriminant", "variant_arm", "variant_arm"],
        )

    def test_inherited_and_declared_members(self) -> None:
        scope = "object_class:HLAobjectRoot.BaseEntity.PhysicalEntity.Platform.Aircraft"
        identity = registry.find_class_member(scope, "EntityIdentifier")
        self.assertIsNotNone(identity)
        assert identity is not None
        self.assertEqual(identity.owner, "object_class:HLAobjectRoot.BaseEntity")
        self.assertEqual(identity.datatype, "fixed_record:EntityIdentifierStruct")
        members = registry.effective_members(scope)
        self.assertIn(identity, members)
        self.assertEqual(len({x.name for x in members}), len(members))
        note = registry.find_class_member(
            "interaction_class:HLAinteractionRoot.Comment", "OriginatingEntity"
        )
        self.assertIsNotNone(note)
        assert note is not None
        self.assertEqual(note.kind, "parameter")
        self.assertIsNone(registry.find_class_member(scope, "NotAnAttribute"))
