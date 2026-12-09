"""Exercise every scalar key and every declared enum literal."""

from struct import error
from unittest import TestCase

from rpr3_semantics import DecodeError, registry, scalars


class ScalarTests(TestCase):
    def test_every_scalar(self) -> None:
        declared = {
            item.key
            for item in registry.entries()
            if item.kind in {"basic", "simple", "enum"}
        }
        implemented = scalars.codecs()
        self.assertEqual(set(implemented), declared)
        self.assertEqual(len(implemented), 481)
        for key, codec in implemented.items():
            with self.subTest(key=key):
                wire = bytes(range(0x3F, 0x3F + codec.wire_size))
                self.assertEqual(codec.encode(codec.decode(wire)), wire)
                for wrong in (wire[:-1], wire + b"\0"):
                    with self.assertRaises(DecodeError):
                        codec.decode(wrong)

    def test_every_enumerator(self) -> None:
        entries = [e for e in registry.entries() if e.kind == "enumerator"]
        self.assertEqual(len(entries), 11335)
        implemented = scalars.codecs()
        for item in entries:
            with self.subTest(key=item.key):
                codec = implemented[item.owner]
                value = int(item.literal)
                expected = value.to_bytes(codec.wire_size, "big", signed=value < 0)
                self.assertEqual(codec.encode(value), expected)
                self.assertEqual(codec.decode(expected), value)

    def test_edges(self) -> None:
        implemented = scalars.codecs()
        uint64 = implemented["basic:RPRunsignedInteger64BE"]
        self.assertEqual(uint64.decode(b"\xff" * 8), 2**64 - 1)
        self.assertEqual(uint64.encode(2**64 - 1), b"\xff" * 8)
        with self.assertRaises(error):
            uint64.encode(2**64)
        binary32 = implemented["simple:Float32"]
        for raw in ("80000000", "7f800000", "ff800000", "7fc00001"):
            wire = bytes.fromhex(raw)
            self.assertEqual(binary32.encode(binary32.decode(wire)), wire)
