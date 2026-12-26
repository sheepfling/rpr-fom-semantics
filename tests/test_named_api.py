"""Consumer-level coverage for the named and typed registry APIs."""

import json
import subprocess
import sys
from unittest import TestCase

from rpr_fom.rpr3 import (
    DecodeError,
    EntityIdentifier,
    FederateIdentifier,
    Location,
    registry,
)
from rpr_fom.rpr3.dynamic import Profile
from rpr_fom.rpr3.enums import CountryEnum16
from rpr_fom.rpr3.keys import InteractionClass, ObjectClass
from rpr_fom.rpr3.registry import CountBounds, NamedValue


class NamedValues(TestCase):
    def test_inherited_attribute_and_all_representations(self) -> None:
        key = ObjectClass.BaseEntity_PhysicalEntity_Platform_Aircraft
        aircraft = registry.object_class("Aircraft")
        for name in (key, key.value, key.registry_key):
            self.assertEqual(registry.object_class(name), aircraft)
        member = registry.find_class_member(key, "EntityIdentifier")
        self.assertIn(member, aircraft.inherited_attributes)
        self.assertIn(member, aircraft.attributes)
        identifier = aircraft.attribute("EntityIdentifier")
        wire = bytes.fromhex("000100020003")
        self.assertEqual(identifier.decode(wire), ((1, 2), 3))
        named: NamedValue = {
            "EntityNumber": 3,
            "FederateIdentifier": {"ApplicationID": 2, "SiteID": 1},
        }
        self.assertEqual(identifier.decode_named(wire), named)
        self.assertEqual(identifier.encode_named(named), wire)
        typed = EntityIdentifier(FederateIdentifier(1, 2), 3)
        self.assertEqual(identifier.decode_typed(wire), typed)
        self.assertEqual(identifier.encode(typed), wire)
        with self.assertRaises(TypeError):
            identifier.encode(Location(0, 0, 0))
        with self.assertRaises(KeyError):
            aircraft.attribute("entityidentifier")
        with self.assertRaises(KeyError):
            registry.object_class("Air")

    def test_interaction_and_external_parameter(self) -> None:
        key = InteractionClass.Acknowledge_AcknowledgeR
        interaction = registry.interaction_class(key)
        self.assertIn(
            registry.find_class_member(key, "OriginatingEntity"),
            interaction.inherited_parameters,
        )
        self.assertEqual(
            interaction.parameter("OriginatingEntity"),
            registry.datatype("EntityIdentifierStruct"),
        )
        title = registry.interaction_class("CreateObjectRequest").parameter(
            "ObjectClass"
        )
        self.assertEqual(title.key, "external_type:HLAunicodeString")
        self.assertEqual(title.decode_named(title.encode_named((65, 66))), (65, 66))

    def test_array_and_enum_metadata(self) -> None:
        array = registry.datatype("LocationStructArray")
        self.assertEqual(array.element, registry.lookup("fixed_record:LocationStruct"))
        self.assertEqual(array.wire_alignment, 8)
        bounds = array.count_bounds
        assert isinstance(bounds, CountBounds)
        self.assertEqual(bounds.minimum, 0)
        self.assertEqual(bounds.maximum, 2147483647)
        self.assertEqual(bounds, (0, 2147483647))
        low, high = bounds
        self.assertEqual(low, bounds[0])
        self.assertEqual(high, bounds[1])
        self.assertEqual(json.dumps(bounds), "[0, 2147483647]")
        self.assertIsNone(registry.datatype("LocationStruct").count_bounds)
        self.assertEqual(registry.datatype("ASCIIcharArray8").count_bounds, (8, 8))
        self.assertEqual(
            array.decode_named(array.encode((Location(1, 2, 3),))),
            ({"X": 1, "Y": 2, "Z": 3},),
        )
        country = registry.datatype("CountryEnum16")
        self.assertEqual(country.enum_values["Other"], 0)
        self.assertIs(country.decode_typed(bytes(2)), CountryEnum16.v_Other)
        self.assertEqual(country.decode_typed(b"\xff\xff"), 65535)

    def test_shared_metadata_and_independent_editable_results(self) -> None:
        station = registry.datatype("StationNameLocationVariantStruct")
        self.assertIs(station, registry.datatype(station.key))
        alternatives = station.alternatives
        declaration = alternatives.pop(15)
        self.assertIs(station.alternatives[15], declaration)
        aircraft = registry.object_class("Aircraft")
        self.assertIs(aircraft.attributes, aircraft.attributes)
        first = aircraft.new(["EntityIdentifier"])
        second = aircraft.new(["EntityIdentifier"])
        self.assertIsNot(first["EntityIdentifier"], second["EntityIdentifier"])

    def test_variant_selectors_and_opaque_payload(self) -> None:
        station = registry.datatype("StationNameLocationVariantStruct")
        self.assertEqual(station.alternatives[15].name, "RelativeRangeAndBearing")
        self.assertEqual(station.decode_named(bytes(2)), {"StationName": 0})
        with self.assertRaisesRegex(ValueError, "RelativeRangeAndBearing"):
            station.encode_named({"StationName": 15, "RelativeLocation": {}})
        with self.assertRaises(LookupError):
            station.decode_typed(bytes(2))
        extended = registry.datatype("EnvironmentRecVariantStruct")
        self.assertTrue(extended.requires_rpr)
        wire = bytes.fromhex("ffffffff000000020102")
        value = extended.decode_named(wire)
        self.assertEqual(value, {"Type": 0xFFFFFFFF, "_payload": b"\x01\x02"})
        self.assertEqual(extended.encode_named(value), wire)
        with self.assertRaisesRegex(ValueError, "unsupported"):
            extended.encode_named(value, profile=Profile.STRICT_HLA)
        with self.assertRaisesRegex(DecodeError, "unsupported"):
            extended.decode_named(wire, profile=Profile.STRICT_HLA)

    def test_strict_field_sets_and_budget(self) -> None:
        target = registry.datatype("LocationStruct")
        with self.assertRaisesRegex(ValueError, "Z.*extra"):
            target.encode_named({"X": 1, "Y": 2, "extra": 3})
        with self.assertRaisesRegex(ValueError, "limit"):
            target.encode_named({"X": 1, "Y": 2, "Z": 3}, node_limit=3)
        with self.assertRaisesRegex(ValueError, "limit"):
            target.encode(Location(1, 2, 3), node_limit=3)
        with self.assertRaisesRegex(DecodeError, "limit"):
            target.decode_typed(bytes(24), node_limit=3)


class CommandLine(TestCase):
    def run_cli(self, *args: str, status: int = 0) -> str:
        result = subprocess.run(
            [sys.executable, "-m", "rpr_fom.rpr3", *args],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, status, result.stderr)
        return result.stderr if status else result.stdout

    def test_cli(self) -> None:
        self.assertIn(
            "fixed_record:LocationStruct",
            self.run_cli("search", "location", "--kind", "fixed_record"),
        )
        self.assertIn(
            "from rpr_fom.rpr3 import Location", self.run_cli("show", "LocationStruct")
        )
        value = json.loads(
            self.run_cli("decode", "EntityIdentifierStruct", "000100020003")
        )
        self.assertEqual(value["FederateIdentifier"]["ApplicationID"], 2)
        self.assertIn(
            "LocationStruct.X", self.run_cli("decode", "LocationStruct", "00", status=2)
        )
        self.assertIn(
            "EntityIdentifierStruct", self.run_cli("members", "object", "Aircraft")
        )
        reference = self.run_cli("reference")
        self.assertEqual(reference.count("<details>"), 710 + 95 + 100)
        self.assertIn("rpr3::dynamic::decode", reference)
