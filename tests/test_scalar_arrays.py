from unittest import TestCase

from rpr3_semantics import DecodeError, registry, scalar_arrays


class ScalarArrayTests(TestCase):
    def test_all_declared_scalar_element_arrays(self) -> None:
        expected = {
            item.key
            for item in registry.entries()
            if item.kind == "array"
            and (
                item.datatype.partition(":")[0] in {"basic", "simple", "enum"}
                or item.datatype
                in {
                    "external_type:HLAASCIIchar",
                    "external_type:HLAbyte",
                    "external_type:HLAunicodeChar",
                }
            )
        }
        codecs = scalar_arrays.codecs()
        self.assertEqual(set(codecs), expected)
        self.assertEqual(len(codecs), 23)
        self.assertEqual(
            expected,
            {
                entry.key
                for entry in registry.entries()
                if entry.codec == "scalar_array"
            },
        )
        for key, codec in codecs.items():
            with self.subTest(key=key):
                low = codec.minimum_count
                counts = {low, max(low, min(codec.maximum_count, 2))}
                for count in counts:
                    values = tuple(17 + (i % 3) for i in range(count))
                    payload = b"".join(codec.element.encode(v) for v in values)
                    prefix = count.to_bytes(4, "big") if codec.counted else b""
                    wire = prefix + payload
                    self.assertEqual(codec.encoded_size(count), len(wire))
                    self.assertEqual(codec.encode(values), wire)
                    self.assertEqual(codec.decode(wire), values)
                    self.assertEqual(codec.encode(codec.decode(wire)), wire)
                    self.assertRaises(DecodeError, codec.decode, wire + b"\x00")
                    if wire:
                        self.assertRaises(DecodeError, codec.decode, wire[:-1])

    def test_independent_wire_vectors_and_edges(self) -> None:
        codecs = scalar_arrays.codecs()
        fixed = codecs["array:OpaqueDatum32"]
        self.assertEqual(fixed.encode((0xAB, 0xCD, 0xEF, 1)), b"\xab\xcd\xef\x01")
        self.assertRaisesRegex(
            ValueError, "count_out_of_range", fixed.encode, (0, 1, 2)
        )
        counted = codecs["array:UnsignedInteger16Array1Plus"]
        self.assertEqual(
            counted.encode((0xABCD, 0xEF01)), bytes.fromhex("00000002abcdef01")
        )
        self.assertRaisesRegex(
            DecodeError, "count_out_of_range", counted.decode, bytes(4)
        )
        self.assertRaisesRegex(
            DecodeError, "count_out_of_range", counted.decode, b"\xff" * 4
        )
        octets = codecs["array:OctetArray"]
        self.assertEqual(octets.decode(bytes(4)), ())
        self.assertEqual(octets.encode(()), bytes(4))

    def test_external_wire_representations(self) -> None:
        codecs = scalar_arrays.codecs()
        self.assertEqual(
            codecs["array:ASCIIcharArray8"].decode(b"abcdefgh"), tuple(b"abcdefgh")
        )
        self.assertEqual(codecs["array:RPRnoData"].decode(b""), ())
        self.assertEqual(codecs["array:RPRnoData"].encode(()), b"")
        # A Unicode code unit is not a Unicode scalar value; preserve surrogate pairs.
        wire = bytes.fromhex("00000002d83dde42")
        utf16 = codecs["array:RTIobjectId"]
        self.assertEqual(utf16.decode(wire), (0xD83D, 0xDE42))
        self.assertEqual(utf16.encode((0xD83D, 0xDE42)), wire)
