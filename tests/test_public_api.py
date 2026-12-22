"""Check the supported Python namespace, including generated modules."""

import __future__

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

    def test_public_names_match_exports(self) -> None:
        submodules = {
            info.name
            for info in iter_modules(rpr3.__path__)
            if not info.name.startswith("_")
        }
        for name in ["rpr3", *(f"rpr3.{item}" for item in sorted(submodules))]:
            with self.subTest(module=name):
                module = import_module(name)
                # Python binds loaded submodules on their parent package.
                public = {
                    key
                    for key, value in vars(module).items()
                    if not key.startswith("_")
                    and value is not __future__.annotations
                    and not (module is rpr3 and key in submodules)
                }
                self.assertTrue(module.__all__)
                self.assertCountEqual(module.__all__, public)
