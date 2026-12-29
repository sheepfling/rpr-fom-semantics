"""Named enumerations preserve all registry values without changing wire behavior."""

import re
from dataclasses import replace
from enum import IntEnum
from unittest import TestCase

from rpr_fom.rpr3 import EntityType, enums, registry, scalars, static_records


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

    def test_records_accept_members_and_keep_unknown_values(self) -> None:
        record = static_records.SpeedBumpStruct
        zero = record.decode(bytes(record.wire_size))
        color = enums.ColorEnum8.v_Red_VGA
        known = replace(zero, f_color=color)
        self.assertIs(record.decode(known.encode()).f_color, color)
        encoded = replace(zero, f_color=255).encode()
        unknown = record.decode(encoded)
        self.assertIs(type(unknown.f_color), int)
        self.assertEqual(unknown.f_color, 255)
        self.assertEqual(unknown.encode(), encoded)
        country = enums.CountryEnum16.v_Andorra_AND
        entity = EntityType(1, 2, country, 3, 4, 5, 6)
        self.assertIs(EntityType.decode(entity.encode()).country_code, country)
