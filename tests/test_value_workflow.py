"""Consumer checks for catalog navigation, named JSON, and opt-in defaults."""

import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from rpr_fom.rpr3 import grim, registry
from rpr_fom.rpr3.dynamic import Profile
from rpr_fom.rpr3.registry import NamedValue


class ValueWorkflow(TestCase):
    def test_catalog_navigation(self) -> None:
        aircraft = registry.resolve("Aircraft")
        self.assertEqual(aircraft.kind, "object_class")
        self.assertEqual(registry.search_catalog("aircraft")[0], aircraft)
        self.assertEqual(registry.resolve(aircraft.key), aircraft)
        self.assertEqual(
            registry.resolve("Aircraft.EntityType").owner,
            "object_class:HLAobjectRoot.BaseEntity",
        )
        self.assertEqual(
            registry.resolve("AcknowledgeR.OriginatingEntity").kind, "parameter"
        )
        self.assertEqual(
            registry.resolve("HLAinteractionRoot.Acknowledge").kind, "interaction_class"
        )
        self.assertEqual(
            registry.resolve("EntityType").datatype, "fixed_record:EntityTypeStruct"
        )
        self.assertEqual(len(registry.search_catalog("")), 710 + 95 + 100 + 586 + 334)
        with self.assertRaisesRegex(ValueError, "Ambiguous"):
            registry.resolve("PercentComplete")
        with self.assertRaises(KeyError):
            registry.resolve("Aircr")

    def test_every_template_is_editable_json(self) -> None:
        for entry in registry.search(""):
            with self.subTest(key=entry.key):
                target = registry.datatype(entry.key)
                value = json.loads(json.dumps(target.new(), allow_nan=False))
                target.validate(value)
                wire = target.encode_named(value)
                self.assertEqual(target.decode_named(wire, json_safe=True), value)
        point = registry.datatype("LocationStruct")
        first = point.new()
        assert isinstance(first, dict)
        first["X"] = 42
        self.assertNotEqual(point.new(), first)

    def test_validation_matches_encoding(self) -> None:
        entity = registry.object_class("Aircraft").attribute("EntityType")
        value = entity.new()
        assert isinstance(value, dict)
        value["CountryCode"] = 65536
        with self.assertRaisesRegex(ValueError, "EntityTypeStruct.CountryCode"):
            entity.validate(value)
        with self.assertRaises(ValueError):
            entity.encode_named(value)
        with self.assertRaisesRegex(ValueError, "count_out_of_range"):
            registry.datatype("OctetArray3").validate([1, 2])
        with self.assertRaisesRegex(ValueError, "limit"):
            entity.validate(entity.new(), node_limit=7)
        with self.assertRaisesRegex(ValueError, "unsupported"):
            registry.datatype("EnvironmentRecVariantStruct").validate(
                {}, profile=Profile.STRICT_HLA
            )

    def test_labels_preserve_unknowns_and_reject_stale_names(self) -> None:
        country = registry.datatype("CountryEnum16")
        self.assertEqual(
            country.decode_named(bytes(2), labels=True), {"value": 0, "label": "Other"}
        )
        self.assertEqual(country.decode_named(b"\xff\xff", labels=True), 65535)
        with self.assertRaisesRegex(ValueError, "label"):
            country.encode_named({"value": 1, "label": "Other"})
        target = registry.datatype("EnvironmentRecVariantStruct")
        value = target.new(selector=0xFFFFFFFF)
        self.assertEqual(value, {"Type": 0xFFFFFFFF, "_payload": ""})
        with self.assertRaisesRegex(ValueError, "hexadecimal"):
            target.validate({"Type": 0xFFFFFFFF, "_payload": "xx"})
        with self.assertRaisesRegex(ValueError, "limit"):
            target.validate(value, node_limit=2)

    def test_nonfinite_floats_use_explicit_json_strings(self) -> None:
        target = registry.datatype("LocationStruct")
        value: NamedValue = {"X": "inf", "Y": "-inf", "Z": "nan"}
        wire = target.encode_named(value)
        self.assertEqual(target.decode_named(wire, json_safe=True), value)


class Defaults(TestCase):
    def test_declaring_scopes_and_provenance(self) -> None:
        for class_key, table, page in (
            (registry.object_class("ArealObject").entry.key, 25, 84),
            (registry.interaction_class("ArealObjectTransaction").entry.key, 43, 95),
        ):
            declared = [
                m for m in registry.effective_members(class_key) if m.owner == class_key
            ]
            self.assertEqual(len(declared), 8)
            for member in declared:
                rule = grim.lookup(class_key, member.name)
                assert rule is not None
                self.assertEqual(rule.member_key, member.key)
                self.assertEqual(rule.table, table)
                self.assertTrue(rule.source.endswith(f"#page={page}"))
                if member.name == "PointsData":
                    self.assertEqual(rule.requirement, "required")
                    with self.assertRaises(ValueError):
                        grim.default(class_key, member.name)
                else:
                    value = grim.default(class_key, member.name)
                    registry.datatype(member.datatype).validate(value)
                    self.assertEqual(
                        value, 100 if member.name == "PercentComplete" else 0
                    )
        mine = registry.object_class("MinefieldObject").entry.key
        self.assertEqual(grim.default(mine, "PercentComplete"), 100)
        self.assertIsNone(
            grim.lookup(
                registry.object_class("PointObject").entry.key, "PercentComplete"
            )
        )

    def test_previous_state_and_explicit_values(self) -> None:
        scope = registry.object_class("ArealObject").entry.key
        self.assertEqual(grim.with_defaults(scope, {})["PercentComplete"], 100)
        self.assertNotIn("PointsData", grim.with_defaults(scope, {}))
        explicit: dict[str, NamedValue] = {"PercentComplete": 0}
        self.assertEqual(grim.with_defaults(scope, explicit)["PercentComplete"], 0)
        self.assertEqual(explicit, {"PercentComplete": 0})
        points: list[NamedValue] = []
        supplied: dict[str, NamedValue] = {"PointsData": points}
        snapshot = grim.with_defaults(scope, supplied)
        self.assertIs(snapshot["PointsData"], points)
        snapshot.clear()
        self.assertIn("PointsData", supplied)
        self.assertEqual(grim.with_defaults(scope, {}, previous=explicit), explicit)
        self.assertEqual(grim.with_defaults(scope, {}, previous={}), {})
        self.assertEqual(
            registry.object_class("ArealObject")
            .attribute("PercentComplete")
            .decode(b"\0"),
            0,
        )
        transaction = registry.interaction_class("ArealObjectTransaction")
        with self.assertRaises(ValueError):
            grim.with_defaults(transaction.entry.key, {}, previous={})

    def test_conditions_are_never_guessed(self) -> None:
        scope = registry.object_class("MinefieldData").entry.key
        rule = grim.lookup(scope, "WireVertices")
        assert rule is not None
        self.assertEqual(rule.requirement, "conditional")
        self.assertEqual(rule.table, 59)
        self.assertNotIn("WireVertices", grim.with_defaults(scope, {}))
        with self.assertRaisesRegex(ValueError, "conditional"):
            grim.default(scope, "WireVertices")


class CliWorkflow(TestCase):
    def cli(self, *args: str, stdin: str = "", status: int = 0) -> str:
        result = subprocess.run(
            [sys.executable, "-m", "rpr_fom.rpr3", *args],
            input=stdin,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, status, result.stderr)
        return result.stderr if status else result.stdout.strip()

    def test_help_and_wire_input_guidance(self) -> None:
        self.assertIn("decode Aircraft.EntityIdentifier 000100020003", self.cli("--help"))
        for command in ("decode", "explain"):
            self.assertIn("Class.Member", self.cli(command, "--help"))
            error = self.cli(command, "Aircraft", "000100020003", status=2)
            self.assertIn("show Aircraft", error)
            for text in ("0x0001", "001"):
                error = self.cli(command, "Aircraft.EntityIdentifier", text, status=2)
                self.assertIn("hex byte pairs", error)

    def test_search_and_inspect(self) -> None:
        key = self.cli("search", "Aircraft").splitlines()[0]
        self.assertTrue(key.startswith("object_class:"))
        self.assertIn("EntityIdentifierStruct", self.cli("show", "Aircraft"))
        self.assertIn(
            "Fallback: 100",
            self.cli(
                "show",
                "attribute:HLAobjectRoot.EnvironmentObject.ArealObject.PercentComplete",
            ),
        )
        self.assertIn("Ambiguous", self.cli("show", "PercentComplete", status=2))

    def test_construct_validate_and_round_trip(self) -> None:
        name = "Aircraft.EntityType"
        template = json.loads(self.cli("template", name))
        template.update(EntityKind=1, Domain=2, CountryCode=225)
        with TemporaryDirectory() as root:
            path = Path(root) / "entity.json"
            path.write_text(json.dumps(template))
            self.assertIn("Valid", self.cli("validate", name, "--file", str(path)))
            wire = self.cli("encode", name, "--file", str(path))
        self.assertEqual(wire, "010200e100000000")
        labelled = self.cli("decode", name, wire, "--labels")
        self.assertEqual(json.loads(labelled)["CountryCode"]["value"], 225)
        self.assertEqual(self.cli("encode", name, stdin=labelled), wire)
        self.assertIn(
            "Duplicate", self.cli("encode", name, stdin='{"x":1,"x":2}', status=2)
        )
