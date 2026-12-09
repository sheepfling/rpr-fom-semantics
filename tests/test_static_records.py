from pathlib import Path
from re import fullmatch
from unittest import TestCase

from rpr3 import DecodeError, EncodeBuffer, EntityType, registry, static_records


class StaticRecordTests(TestCase):
    def test_generated_vectors_exhaust_static_profile(self) -> None:
        vectors = Path(__file__).with_name("static_record_vectors.inc").read_text()
        keys: set[str] = set()
        for line in vectors.splitlines():
            if line.startswith("//"):
                continue
            match = fullmatch(r'RECORD_VECTOR\((\w+), "([a-f0-9]+)"\)', line)
            self.assertIsNotNone(match, line)
            assert match is not None
            name, hex_data = match.groups()
            key = f"fixed_record:{name}"
            self.assertNotIn(key, keys)
            keys.add(key)
            codec = static_records.CODECS[key]
            with self.subTest(key=key):
                wire = bytes.fromhex(hex_data)
                self.assertEqual(codec.wire_size, len(wire))
                value = codec.decode(memoryview(wire))
                self.assertEqual(value.encode(), wire)
                target = bytearray(b"!" * (len(wire) + 2))
                self.assertEqual(value.encode_into(target, offset=1), len(wire))
                self.assertEqual(target, b"!" + wire + b"!")
                target[:] = b"!" * len(target)
                with EncodeBuffer(target) as prepared:
                    self.assertEqual(value.encode_into_prepared(prepared, offset=1), len(wire))
                self.assertEqual(target, b"!" + wire + b"!")
                self.assertRaisesRegex(
                    DecodeError, "wrong_size", codec.decode, wire + b"\0"
                )
                self.assertRaisesRegex(
                    DecodeError, "wrong_size", codec.decode, wire[:-1]
                )
        self.assertEqual(keys, set(static_records.CODECS))
        self.assertEqual(
            keys,
            {item.key for item in registry.entries() if item.codec == "static_record"},
        )
        self.assertEqual(len(keys), 71)

    def test_independent_prefix_padding_and_no_trailing_padding(self) -> None:
        value = static_records.EntityTypeVPStruct(
            f_change_indicator=0xAB,
            f_entity_type=EntityType(1, 2, 0x1234, 3, 4, 5, 6),
        )
        data = bytes.fromhex("ab000102123403040506")
        self.assertEqual(value.encode(), data)
        self.assertEqual(type(value).decode(data), value)

        value2 = static_records.ArticulatedPartParameterTypeStruct(
            f_parameter_type_class=0x89ABCDEF,
            f_parameter_type_metric=0x42,
        )
        self.assertEqual(value2.encode(), bytes.fromhex("89abcdef42"))
        self.assertEqual(value2.wire_alignment, 4)
        self.assertEqual(value2.wire_size, 5)
