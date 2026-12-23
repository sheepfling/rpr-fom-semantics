import os
import subprocess
from collections import Counter
from pathlib import Path
from unittest import TestCase
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from rpr3 import projection, registry
from rpr3.projection import TextState, lookup_module, occurrences


class ProjectionTests(TestCase):
    def test_all_modules_and_nodes(self) -> None:
        modules = projection.modules()
        self.assertEqual(len(modules), 15)
        seen: set[int] = set()
        states: Counter[TextState] = Counter()
        attributes = 0
        for module in modules:
            self.assertIsNone(module.root.parent)
            self.assertEqual(module.root.local_name, "objectModel")
            self.assertIs(lookup_module(module.name), module)
            stack = [module.root]
            while stack:
                node = stack.pop()
                self.assertNotIn(node.id, seen)
                seen.add(node.id)
                self.assertIs(projection.get(node.id), node)
                self.assertTrue(all(c.parent == node.id for c in node.children()))
                stack.extend(node.children())
                states[node.text_state] += 1
                attributes += len(node.attributes())
        self.assertEqual(seen, set(range(1, 49983)))
        self.assertEqual(attributes, 2091)
        self.assertEqual(states[TextState.WITHHELD], 2996)

    def test_every_annex_declaration_links_back_to_source(self) -> None:
        count = 0
        for entry in registry.entries():
            nodes = occurrences(entry.key)
            self.assertEqual(bool(nodes), entry.kind != "external_type", entry.key)
            count += len(nodes)
        self.assertEqual(count, 13886)
        (attribute,) = occurrences(
            "attribute:HLAobjectRoot.BaseEntity.EntityIdentifier"
        )
        for name, expected in (
            ("dataType", "EntityIdentifierStruct"),
            ("order", "Receive"),
            ("transportation", "HLAbestEffort"),
        ):
            child = attribute.child(name)
            assert child is not None, name
            self.assertEqual(child.text, expected)

    def test_against_original_zip_if_available(self) -> None:
        source = os.environ.get("RPR3_ANNEX_A")
        if not source:
            self.skipTest("set RPR3_ANNEX_A to compare every element to the original")
        with ZipFile(source) as archive:
            for filename in archive.namelist():
                module = lookup_module(Path(filename).stem)
                self.assertIsNotNone(module)
                assert module is not None
                expected = ET.fromstring(archive.read(filename))
                stack = [(expected, module.root)]
                while stack:
                    xml, actual = stack.pop()
                    self.assertEqual(xml.tag, actual.tag)
                    self.assertEqual(
                        tuple(xml.attrib.items()),
                        tuple((item.name, item.value) for item in actual.attributes()),
                    )
                    if actual.text_state is TextState.WITHHELD:
                        self.assertIn(
                            actual.local_name,
                            {
                                "applicationDomain",
                                "description",
                                "glyph",
                                "other",
                                "pocEmail",
                                "pocName",
                                "pocOrg",
                                "purpose",
                                "semantics",
                            },
                        )
                        self.assertTrue(xml.text and xml.text.strip())
                        self.assertFalse(actual.text)
                    else:
                        expected_text = xml.text or ""
                        self.assertEqual(
                            actual.text, expected_text if expected_text.strip() else ""
                        )
                    stack.extend(zip(xml, actual.children(), strict=True))

    def test_cpp_python_logical_parity(self) -> None:
        command = os.environ.get("RPR3_PROJECTION_TEST")
        if not command:
            self.skipTest(
                "set RPR3_PROJECTION_TEST to the native projection test binary"
            )
        digest = 14695981039346656037

        def push(value: str | int) -> None:
            nonlocal digest
            for octet in str(value).encode("utf-8") + b"\xff":
                digest = (digest ^ octet) * 1099511628211 & 0xFFFFFFFFFFFFFFFF

        for module in projection.modules():
            push(module.name)
            push(module.root.id)
        for i in range(1, 49983):
            node = projection.get(i)
            assert node is not None
            for field in (
                node.tag,
                node.parent or 0,
                node.first_child,
                node.child_count,
                node.first_attribute,
                node.attribute_count,
                node.text,
                int(node.text_state),
            ):
                push(field)
            for attribute in node.attributes():
                push(attribute.name)
                push(attribute.value)
        observed = subprocess.check_output([command], text=True)
        self.assertEqual(observed.strip(), str(digest))
