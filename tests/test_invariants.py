"""Exercise construction and profile checks independently of catalog factories."""

import unittest

from rpr_fom.rpr3 import (
    Location,
    dynamic,
    registry,
    scalar_arrays,
    scalars,
    static_record_arrays,
)


class InvariantTests(unittest.TestCase):
    def test_array_layouts(self) -> None:
        element = scalars.codecs()["basic:RPRunsignedInteger64BE"]
        with self.assertRaises(ValueError):
            scalar_arrays.Array(element, 1, 2, counted=False)
        for low, high in ((-1, 1), (2, 1), (0, 2**32)):
            with self.assertRaises(ValueError):
                scalar_arrays.Array(element, low, high, counted=True)
            with self.assertRaises(ValueError):
                static_record_arrays.RecordArray(Location, 8, low, high)
        for alignment in (0, -1, 3):
            with self.assertRaises(ValueError):
                static_record_arrays.RecordArray(Location, alignment, 0, 2)

    def test_registry_wrappers_require_matching_declarations(self) -> None:
        aircraft = registry.object_class("Aircraft").entry
        interaction = registry.interaction_class("CreateObjectRequest").entry
        with self.assertRaises(ValueError):
            registry.ObjectClass(interaction)
        with self.assertRaises(ValueError):
            registry.InteractionClass(aircraft)
        with self.assertRaises(ValueError):
            registry.Datatype(aircraft)
        self.assertEqual(registry.ObjectClass(aircraft).entry, aircraft)

    def test_unknown_profiles_are_rejected_even_for_common_layouts(self) -> None:
        location = registry.datatype("LocationStruct")
        # Deliberately violate the annotated input type to test runtime rejection.
        bad = "unknown"
        with self.assertRaises(TypeError):
            dynamic.supported_keys(bad)  # pyright: ignore[reportArgumentType]
        with self.assertRaises(TypeError):
            location.encode((1, 2, 3), profile=bad)  # pyright: ignore[reportArgumentType]
        with self.assertRaises(TypeError):
            location.decode(bytes(24), profile=bad)  # pyright: ignore[reportArgumentType]
        with self.assertRaises(TypeError):
            registry.object_class("Aircraft").validate({}, profile=bad)  # pyright: ignore[reportArgumentType]
