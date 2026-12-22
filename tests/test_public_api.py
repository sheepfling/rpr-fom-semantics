"""Check the supported Python namespace, including generated modules."""

from importlib import import_module
from pkgutil import iter_modules
from unittest import TestCase

import rpr3


class PublicApiTests(TestCase):
    def test_package_exports(self) -> None:
        self.assertCountEqual(
            rpr3.__all__,
            [
                "DecodeError",
                "EntityIdentifier",
                "EntityType",
                "FederateIdentifier",
                "Location",
                "Orientation",
            ],
        )

    def test_declared_exports_are_unique_and_available(self) -> None:
        submodules = {
            info.name
            for info in iter_modules(rpr3.__path__)
            if not info.name.startswith("_")
        }
        for name in ["rpr3", *(f"rpr3.{item}" for item in sorted(submodules))]:
            with self.subTest(module=name):
                module = import_module(name)
                self.assertTrue(module.__all__)
                self.assertEqual(len(module.__all__), len(set(module.__all__)))
                for export in module.__all__:
                    self.assertFalse(export.startswith("_"), export)
                    self.assertTrue(hasattr(module, export), export)

    def test_dependencies_are_not_reexported(self) -> None:
        from rpr3 import enums, records

        self.assertNotIn("IntEnum", enums.__all__)
        self.assertNotIn("dataclass", records.__all__)
        self.assertNotIn("Buffer", records.__all__)
        self.assertNotIn("CAbi", records.__all__)
