"""Optional integration tests against an installed REF-010 package."""

from typing import Final
from unittest import SkipTest, TestCase
from unittest.mock import patch

from rpr_fom.rpr3 import registry

try:
    from siso_ref010 import EntityType as Ref010EntityType
    from siso_ref010 import SisoRef010API

    from examples.ref010_entity_type import (
        CESSNA_172_WIRE,
        RPR3_REFERENCE_EDITION,
        inspect_entity_type,
    )
except ModuleNotFoundError as exc:
    if exc.name != "siso_ref010":
        raise
    raise SkipTest("Install siso-ref010 to run the optional interop tests") from exc


# Annex A associates EntityKindEnum8 with REF-010 table UID 7.
_ENTITY_KIND_UID: Final = 7
_RPR_PLATFORM_KEY: Final = "enumerator:EntityKindEnum8.Platform"


class Ref010ExampleTest(TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.catalog = SisoRef010API.bundled(RPR3_REFERENCE_EDITION)

    def test_known_civilian_type_keeps_original_wire_bytes(self) -> None:
        with patch.object(
            self.catalog, "resolve_entity", wraps=self.catalog.resolve_entity,
        ) as resolve:
            result = inspect_entity_type(CESSNA_172_WIRE, self.catalog)
        resolve.assert_called_once()
        classification = resolve.call_args.args[0]
        self.assertIsInstance(classification, Ref010EntityType)
        self.assertEqual(classification.as_tuple(), (1, 2, 225, 40, 1, 0, 0))
        self.assertEqual(result.code, "1.2.225.40.1.0.0")
        self.assertEqual(result.status, "unspecified")
        self.assertEqual(result.label, "Cessna 172")
        self.assertEqual(result.value.encode(), CESSNA_172_WIRE)

    def test_unknown_type_stays_numeric_and_round_trips(self) -> None:
        wire = bytes.fromhex("ff ff ff ff ff ff ff ff")
        result = inspect_entity_type(wire, self.catalog)
        self.assertEqual(result.code, "255.255.65535.255.255.255.255")
        self.assertEqual(result.status, "unknown")
        self.assertIsNone(result.label)
        self.assertEqual(result.value.encode(), wire)

    def test_entity_kind_platform_matches_ref010_by_uid(self) -> None:
        platform = registry.lookup(_RPR_PLATFORM_KEY)
        assert platform is not None
        match = self.catalog.resolve_enumeration_value(
            _ENTITY_KIND_UID, int(platform.literal)
        )
        self.assertEqual(match.status.value, "exact")
        self.assertEqual([row.description for row in match.matches], ["Platform"])
