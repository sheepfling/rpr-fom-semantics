"""Local source prose is documentation, not part of a wire declaration."""

import ast
from unittest import TestCase

from tools.annex_source import Annex
from tools.generate_record_semantics import (
    artifacts,
    cpp_comments,
    python_docstring,
    read,
)


class RecordSemanticsTests(TestCase):
    def test_local_annotations_and_narrow_override(self) -> None:
        xml = b"""<objectModel xmlns="urn:test"><dataTypes><fixedRecordDataTypes>
          <fixedRecordData><name>AngularVelocityVectorStruct</name>
            <semantics>Body orientation rate.</semantics>
            <field><name>XAngularVelocity</name>
              <dataType>AngularVelocityRadianPerSecondFloat32</dataType>
              <semantics>Acceleration component about the X axis.</semantics>
            </field>
            <field><name>YAngularVelocity</name>
              <dataType>AngularVelocityRadianPerSecondFloat32</dataType>
              <semantics>Updated wording stays unchanged.</semantics>
            </field>
            <field><name>ZAngularVelocity</name><dataType>OtherType</dataType>
              <semantics>Acceleration component about the Z axis.</semantics>
            </field>
          </fixedRecordData></fixedRecordDataTypes><variantRecordDataTypes>
          <variantRecordData><name>Example</name>
            <alternative><name>Only</name><semantics>Keep "quotes" and */ safe.</semantics></alternative>
          </variantRecordData></variantRecordDataTypes></dataTypes></objectModel>"""
        records = read(Annex({"test.xml": xml}))
        angular = records["fixed_record:AngularVelocityVectorStruct"]
        self.assertEqual(
            [note.corrected for note in angular], [False, True, False, False]
        )
        self.assertIn("body X axis", angular[1].text)
        self.assertEqual(angular[2].text, "Updated wording stays unchanged.")
        self.assertEqual(angular[3].text, "Acceleration component about the Z axis.")
        variant = records["variant_record:Example"]
        self.assertEqual(variant[1].key, "variant_arm:Example.Only")
        self.assertIn(" * /", "\n".join(cpp_comments(variant)))
        code = ast.parse("\n".join(["class Sample:", *python_docstring(variant)]))
        decl = code.body[0]
        self.assertIsInstance(decl, ast.ClassDef)
        if isinstance(decl, ast.ClassDef):
            self.assertIn('Keep "quotes" and */ safe.', ast.get_docstring(decl) or "")
        generated = artifacts(records)
        module = ast.parse(generated["src/rpr_fom/rpr3/record_semantics.py"])
        catalog = module.body[1]
        exports = module.body[2]
        assert isinstance(exports, ast.Assign)
        self.assertEqual(ast.literal_eval(exports.value), ["SEMANTICS"])
        assert isinstance(catalog, ast.AnnAssign) and catalog.value is not None
        self.assertEqual(len(ast.literal_eval(catalog.value)), 6)
