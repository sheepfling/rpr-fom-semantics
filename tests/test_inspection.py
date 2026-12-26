"""Exercise catalog navigation and the editor and wire inspection workflows."""

import json
import subprocess
import sys
from unittest import TestCase

from rpr_fom.rpr3 import DecodeError, dynamic, registry


class InspectionTests(TestCase):
    def test_inherited_paths_and_suggestions(self) -> None:
        for name in ("Aircraft.EntityType", "AcknowledgeR.OriginatingEntity"):
            expected = registry.resolve(name)
            self.assertEqual(registry.search_catalog(name.lower())[0], expected)
            self.assertEqual(registry.search_catalog(name).count(expected), 1)
        self.assertFalse(
            registry.search_catalog("Aircraft.EntityType", kind="parameter")
        )
        with self.assertRaisesRegex(KeyError, "Did you mean Aircraft.EntityType"):
            registry.resolve("Aircraft.EntityTyp")
        with self.assertRaisesRegex(KeyError, "EntityIdentifier"):
            registry.object_class("Aircraft").attribute("EntityIdentifer")

    def test_nested_validation_reports_independent_errors(self) -> None:
        target = registry.datatype("EntityIdentifierStruct")
        with self.assertRaises(registry.ValidationError) as caught:
            target.validate(
                {
                    "FederateIdentifier": {"SiteID": -1, "ApplicationID": 65536},
                    "Other": 0,
                }
            )
        self.assertEqual(len(caught.exception.errors), 4)
        self.assertEqual(
            [(issue.path, issue.code) for issue in caught.exception.issues],
            [
                (f"{target.key}.{path}", code)
                for path, code in (
                    ("EntityNumber", "missing_field"),
                    ("Other", "unexpected_field"),
                    ("FederateIdentifier.SiteID", "invalid_value"),
                    ("FederateIdentifier.ApplicationID", "invalid_value"),
                )
            ],
        )
        for path in (
            "EntityNumber",
            "Other",
            "FederateIdentifier.SiteID",
            "FederateIdentifier.ApplicationID",
        ):
            self.assertIn(path, str(caught.exception))
        with self.assertRaises(registry.ValidationError) as caught:
            registry.datatype("OctetArray3").validate([-1, 256])
        self.assertEqual(len(caught.exception.errors), 3)
        self.assertEqual(caught.exception.issues[0].code, "count_out_of_range")
        self.assertEqual(caught.exception.issues[2].path, "array:OctetArray3[1]")
        self.assertIn("[1]", str(caught.exception))

    def test_independent_buffers_and_partial_updates(self) -> None:
        aircraft = registry.object_class("Aircraft")
        update = aircraft.new(attributes=["EntityType", "EntityIdentifier"])
        update["EntityIdentifier"] = {
            "FederateIdentifier": {"SiteID": 1, "ApplicationID": 2},
            "EntityNumber": 3,
        }
        aircraft.validate(update)
        self.assertEqual(
            aircraft.encode_attributes(update),
            {"EntityIdentifier": bytes.fromhex("000100020003"), "EntityType": bytes(8)},
        )
        interaction = registry.interaction_class("AcknowledgeR")
        args = interaction.new(parameters=["OriginatingEntity"])
        self.assertEqual(
            interaction.encode_parameters(args), {"OriginatingEntity": bytes(6)}
        )
        self.assertEqual(aircraft.encode_attributes({}), {})
        with self.assertRaises(registry.ValidationError) as caught:
            aircraft.encode_attributes(
                {"BadName": {}, "EntityType": {}, "EntityIdentifier": {}}
            )
        issues = caught.exception.issues
        self.assertEqual(
            (issues[0].member, issues[0].code), ("BadName", "unknown_member")
        )
        self.assertEqual(issues[1].member, "EntityType")
        self.assertEqual(tuple(i.message for i in issues), caught.exception.errors)
        for name in ("BadName", "EntityType", "EntityIdentifier"):
            self.assertIn(name, str(caught.exception))
        with self.assertRaises(ValueError):
            aircraft.new(attributes=["EntityType", "EntityType"])

    def test_member_issue_preserves_budget_failure(self) -> None:
        with self.assertRaises(registry.ValidationError) as caught:
            registry.object_class("Aircraft").validate({"EntityType": {}}, node_limit=0)
        (issue,) = caught.exception.issues
        self.assertEqual((issue.code, issue.member), ("limit", "EntityType"))
        self.assertEqual(caught.exception.errors, ("EntityType: limit",))

    def test_noncanonical_padding_and_opaque_bytes(self) -> None:
        station = registry.datatype("StationNameLocationVariantStruct")
        wire = bytes.fromhex("000f abcd 3f800000 c0000000")
        spans = station.explain(wire)
        self.assertEqual([span.offset for span in spans], [0, 2, 4, 8])
        self.assertEqual(spans[1].path, "<padding>")
        self.assertEqual(spans[1].data, bytes.fromhex("abcd"))
        self.assertEqual(spans[-1].path, "RelativeRangeAndBearing.Bearing")
        self.assertEqual(spans[-1].value, -2.0)
        with self.assertRaisesRegex(DecodeError, "wrong_size"):
            station.explain(wire[:-1])
        with self.assertRaisesRegex(DecodeError, "limit"):
            station.explain(wire, node_limit=1)
        extended = registry.datatype("EnvironmentRecVariantStruct")
        opaque = bytes.fromhex("ffffffff000000020102")
        parts = extended.explain(opaque)
        self.assertEqual(parts[1].value, 2)
        self.assertEqual(parts[-1].data, b"\x01\x02")
        with self.assertRaisesRegex(DecodeError, "unsupported"):
            extended.explain(opaque, profile=dynamic.Profile.STRICT_HLA)

    def test_schema_members_are_optional_and_fields_required(self) -> None:
        schema = json.loads(json.dumps(registry.object_class("Aircraft").json_schema()))
        self.assertIn("EntityType", schema["properties"])
        self.assertNotIn("required", schema)
        definitions = schema["$defs"]
        self.assertIn(
            "Domain", definitions["fixed_record:EntityTypeStruct"]["required"]
        )
        self.assertEqual(definitions["simple:UnsignedInteger8"]["maximum"], 255)
        self.assertFalse(
            definitions["fixed_record:EntityTypeStruct"]["additionalProperties"]
        )
        station = registry.datatype("StationNameLocationVariantStruct")
        variants = json.loads(json.dumps(station.json_schema()))["$defs"][station.key]
        self.assertEqual(len(variants["oneOf"]), 3)


class InspectionCLI(TestCase):
    def cli(self, *args: str, stdin: str = "", status: int = 0) -> str:
        result = subprocess.run(
            [sys.executable, "-m", "rpr_fom.rpr3", *args],
            input=stdin,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, status, result.stderr)
        return result.stderr if status else result.stdout

    def test_workflow(self) -> None:
        template = self.cli(
            "template",
            "Aircraft",
            "--member",
            "EntityType",
            "--member",
            "EntityIdentifier",
        )
        encoded = json.loads(self.cli("encode", "Aircraft", stdin=template))
        self.assertEqual(
            encoded, {"EntityType": "00" * 8, "EntityIdentifier": "00" * 6}
        )
        report = self.cli(
            "explain", "Aircraft.EntityIdentifier", encoded["EntityIdentifier"]
        )
        self.assertIn("FederateIdentifier.SiteID", report)
        schema = json.loads(self.cli("schema", "Aircraft.EntityType"))
        self.assertEqual(schema["title"], "fixed_record:EntityTypeStruct")
        edited = json.loads(template)
        edited["EntityType"].update(Domain=300, CountryCode=99999)
        error = self.cli("validate", "Aircraft", stdin=json.dumps(edited), status=2)
        self.assertIn("2 validation errors", error)
        self.assertIn("0..255", error)
        self.assertIn("0..65535", error)
