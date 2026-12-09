from pathlib import Path
from re import fullmatch
from unittest import TestCase

from rpr3_semantics import DecodeError, Location, registry, static_record_arrays


class StaticRecordArrayTests(TestCase):
    def test_generated_vectors_exhaust_static_record_array_profile(self) -> None:
        vectors = (
            Path(__file__).with_name("static_record_array_vectors.inc").read_text()
        )
        codecs = static_record_arrays.codecs()
        seen: set[str] = set()
        for line in vectors.splitlines():
            if line.startswith("//"):
                continue
            match = fullmatch(r'ARRAY_VECTOR\((\w+), (\d+), "([a-f0-9]+)"\)', line)
            self.assertIsNotNone(match, line)
            assert match is not None
            name, count, data = match.groups()
            key = f"array:{name}"
            seen.add(key)
            codec = codecs[key]
            with self.subTest(key=key, count=count):
                wire = bytes.fromhex(data)
                self.assertEqual(codec.encoded_size(int(count)), len(wire))
                values = codec.decode(memoryview(wire))
                self.assertEqual(len(values), int(count))
                self.assertEqual(codec.encode(values), wire)
                self.assertRaisesRegex(
                    DecodeError, "wrong_size", codec.decode, wire + b"\0"
                )
                self.assertRaisesRegex(
                    DecodeError, "wrong_size", codec.decode, wire[:-1]
                )
        self.assertEqual(seen, set(codecs))
        self.assertEqual(
            seen,
            {
                entry.key
                for entry in registry.entries()
                if entry.codec == "static_record_array"
            },
        )
        self.assertEqual(len(seen), 25)

    def test_independent_prefix_alignment(self) -> None:
        codec = static_record_arrays.codecs()["array:LocationStructArray"]
        values = (Location(1.0, 2.0, 3.0),)
        wire = bytes.fromhex(
            "00000001000000003ff000000000000040000000000000004008000000000000"
        )
        self.assertEqual(codec.encode(values), wire)
        self.assertEqual(codec.decode(wire), values)
        self.assertEqual(codec.encode(()), bytes(4))
        self.assertEqual(codec.decode(bytes(4)), ())
        self.assertRaisesRegex(
            DecodeError, "count_out_of_range", codec.decode, b"\xff" * 4
        )

    def test_independent_inter_element_padding(self) -> None:
        codecs = static_record_arrays.codecs()
        codec = codecs["array:SpeedBumpStructArray"]
        # Four leading alignment bytes after the count; three between
        # the 69-byte records, and none following the final record.
        wire = (
            bytes.fromhex("0000000200000000")
            + bytes(66)
            + b"\x01\x02\x03"
            + bytes(3)
            + bytes(66)
            + b"\x04\x05\x06"
        )
        self.assertEqual(len(wire), 149)
        self.assertEqual(codec.element_stride, 72)
        self.assertEqual(codec.encode(codec.decode(wire)), wire)
        self.assertRaisesRegex(
            DecodeError,
            "count_out_of_range",
            codecs["array:ShaftDataStructArray1Plus"].decode,
            bytes(4),
        )
