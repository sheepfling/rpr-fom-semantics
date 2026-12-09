"""Named enumerations preserve all registry values without changing wire behavior."""

import re
from enum import IntEnum
from unittest import TestCase

from rpr3 import enums, registry, scalars


class NamedEnumTests(TestCase):
    def test_every_declared_name_and_value(self) -> None:
        types = [entry for entry in registry.entries() if entry.kind == "enum"]
        self.assertEqual(len(types), 402)
        count = 0
        for entry in types:
            cls = getattr(enums, entry.name)
            self.assertTrue(issubclass(cls, IntEnum))
            expected = {
                "v_" + re.sub(r"[^A-Za-z0-9]+", "_", item.name).strip("_"): int(
                    item.literal
                )
                for item in registry.children(entry.key)
            }
            self.assertEqual(
                {name: int(value) for name, value in cls.__members__.items()}, expected
            )
            count += len(expected)
        self.assertEqual(count, 11335)

    def test_named_and_unknown_values_use_same_wire_codec(self) -> None:
        codec = scalars.codecs()["enum:PlatformSurfaceOtherVesselsSubcategoriesEnum8"]
        value = enums.PlatformSurfaceOtherVesselsSubcategoriesEnum8.v_Catamaran
        self.assertEqual(codec.encode(value), b"\x07")
        self.assertEqual(codec.decode(b"\xff"), 255)
