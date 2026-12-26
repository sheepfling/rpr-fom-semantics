from array import array
from typing import cast
from unittest import TestCase
from unittest.mock import patch

from rpr_fom.rpr3 import EncodeBuffer, Location, Orientation
from rpr_fom.rpr3.composite_records import RectVol1GeomRec
from rpr_fom.rpr3.records import Dimension
from rpr_fom.rpr3.static_records import ArticulatedPartVPStruct


class EncodeIntoTests(TestCase):
    def test_reused_typed_view_measures_offset_in_bytes(self) -> None:
        value = Location(1.0, 2.0, 3.0)
        target = memoryview(array("I", [0] * 8))
        self.assertEqual(value.encode_into(target, 3), 24)
        self.assertEqual(target.cast("B")[3:27], value.encode())
        self.assertEqual(target.cast("B")[:3], bytes(3))
        self.assertEqual(target.cast("B")[27:], bytes(5))

    def test_invalid_targets_are_rejected_before_writing(self) -> None:
        value = Location(1.0, 2.0, 3.0)
        target = bytearray(b"!" * 24)
        for dest, offset, error in (
            (bytes(24), 0, TypeError),
            (memoryview(target)[::2], 0, ValueError),
            (target, -1, ValueError),
            (target, 1, ValueError),
        ):
            with self.subTest(dest=type(dest), offset=offset), self.assertRaises(error):
                value.encode_into(dest, offset)
        self.assertEqual(target, b"!" * 24)

    def test_nested_path_does_not_materialize_child_bytes(self) -> None:
        value = RectVol1GeomRec(
            Location(1.0, 2.0, 3.0),
            Dimension(4.0, 5.0, 6.0),
            Orientation(0.0, 0.5, 1.0),
        )
        expected = value.encode()
        target = bytearray(value.wire_size)
        with (
            patch.object(Location, "encode", side_effect=AssertionError),
            patch.object(Dimension, "encode", side_effect=AssertionError),
            patch.object(Orientation, "encode", side_effect=AssertionError),
        ):
            self.assertEqual(value.encode_into(target), len(expected))
        self.assertEqual(target, expected)

    def test_swapped_fields_rejected_even_when_combined_width_matches(self) -> None:
        value = RectVol1GeomRec(
            cast(Location, Orientation(0.0, 0.5, 1.0)),
            Dimension(4.0, 5.0, 6.0),
            cast(Orientation, Location(1.0, 2.0, 3.0)),
        )
        with self.assertRaises(ValueError):
            value.encode()
        target = bytearray(b"!" * value.wire_size)
        with self.assertRaises(ValueError):
            value.encode_into(target)
        self.assertEqual(target, b"!" * value.wire_size)

    def test_owned_views_release_on_validation_and_packing_failure(self) -> None:
        value = Location(1.0, 2.0, 3.0)
        short = bytearray()
        with self.assertRaises(ValueError) as caught:
            value.encode_into(short)
        self.assertIsNotNone(caught.exception)
        # Keep the traceback alive in an ordinary exception handler.
        try:
            value.encode_into(short)
        except ValueError:
            short.extend(b"!" * value.wire_size)
        self.assertEqual(value.encode_into(short), value.wire_size)
        target = bytearray(b"!" * Dimension.wire_size)
        try:
            Dimension(1e99, 0.0, 0.0).encode_into(target)
        except OverflowError:
            target.extend(b"!")
        else:
            self.fail("expected binary32 overflow")
        self.assertEqual(len(target), Dimension.wire_size + 1)

    def test_caller_owned_view_survives_failure(self) -> None:
        value = Location(1.0, 2.0, 3.0)
        target = memoryview(array("I", [0] * 8))
        with self.assertRaises(ValueError):
            value.encode_into(target, 10)
        self.assertEqual(value.encode_into(target), value.wire_size)

    def test_subclass_can_override_nested_encoding(self) -> None:
        class CustomLocation(Location):
            def encode(self) -> bytes:
                return Location(self.x_m + 3, self.y_m, self.z_m).encode()

        custom = CustomLocation(1.0, 2.0, 3.0)
        direct = bytearray(custom.wire_size)
        self.assertEqual(custom.encode_into(direct), custom.wire_size)
        self.assertEqual(direct, Location(1.0, 2.0, 3.0).encode())

        value = RectVol1GeomRec(
            custom,
            Dimension(4.0, 5.0, 6.0),
            Orientation(0.0, 0.5, 1.0),
        )
        target = bytearray(value.wire_size)
        self.assertEqual(value.encode_into(target), value.wire_size)
        self.assertEqual(target, value.encode())

    def test_subclass_output_must_fit_the_fixed_width(self) -> None:
        class ShortLocation(Location):
            def encode(self) -> bytes:
                return b""

        value = ShortLocation(1.0, 2.0, 3.0)
        record = RectVol1GeomRec(
            value,
            Dimension(4.0, 5.0, 6.0),
            Orientation(0.0, 0.5, 1.0),
        )
        target = bytearray(b"!" * (record.wire_size + 2))
        with self.assertRaises(ValueError):
            record.encode_into(target, 1)
        self.assertEqual(target, b"!" * (record.wire_size + 2))

    def test_nested_adapter_remains_supported(self) -> None:
        class LocationAdapter:
            def encode(self) -> bytes:
                return Location(1.0, 2.0, 3.0).encode()

        value = RectVol1GeomRec(
            cast(Location, LocationAdapter()),
            Dimension(4.0, 5.0, 6.0),
            Orientation(0.0, 0.5, 1.0),
        )
        target = bytearray(value.wire_size)
        self.assertEqual(value.encode_into(target), value.wire_size)
        self.assertEqual(target, value.encode())

    def test_fast_path_checks_capacity_and_preserves_caller_view(self) -> None:
        value = Location(1.0, 2.0, 3.0)
        target = memoryview(bytearray(b"!" * value.wire_size))
        with self.assertRaises(ValueError):
            value.encode_into(target, 1)
        self.assertEqual(target, b"!" * value.wire_size)
        self.assertEqual(value.encode_into(target), value.wire_size)
        self.assertEqual(target, value.encode())

    def test_inherited_writer_uses_declared_width(self) -> None:
        class NarrowLocation(Location):
            wire_size = 8

        value = NarrowLocation(1.0, 2.0, 3.0)
        tiny = bytearray(b"!" * value.wire_size)
        with self.assertRaises(ValueError):
            value.encode_into(tiny)
        self.assertEqual(tiny, b"!" * value.wire_size)
        target = bytearray(b"!" * (Location.wire_size + 2))
        self.assertEqual(value.encode_into(target, 1), Location.wire_size)
        self.assertEqual(target, b"!" + Location(1.0, 2.0, 3.0).encode() + b"!")


class PreparedEncodeTests(TestCase):
    def test_mixed_records_use_explicit_byte_offsets(self) -> None:
        class NarrowLocation(Location):
            wire_size = 8

        location = NarrowLocation(1, 2, 3)
        orientation = Orientation(0, 0.5, 1)
        storage = bytearray(b"!" * 38)
        with EncodeBuffer(storage) as writer:
            self.assertEqual(writer.write(location, offset=1), 24)
            self.assertEqual(writer.write(orientation, offset=25), 12)
            with self.assertRaises(ValueError):
                writer.write(location, offset=25)
        self.assertEqual(
            storage, b"!" + location.encode() + orientation.encode() + b"!"
        )
        storage.append(0)

    def test_release_on_exception_while_traceback_is_live(self) -> None:
        storage = bytearray(12)
        try:
            with EncodeBuffer(storage) as writer:
                writer.write(Dimension(1e99, 0, 0))
        except OverflowError:
            storage.append(0)
        else:
            self.fail("expected binary32 overflow")

    def test_repeated_writes_reset_padding_and_keep_sentinels(self) -> None:
        value = ArticulatedPartVPStruct(1, 2, 3, 4, 5.0)
        width = value.wire_size
        out = bytearray(b"!" * (width * 2 + 2))
        expected = value.encode()
        with EncodeBuffer(out) as prepared:
            self.assertEqual(prepared.write(value, 1), width)
            self.assertEqual(prepared.write(value, width + 1), width)
        self.assertEqual(out, b"!" + expected * 2 + b"!")
        self.assertEqual(expected[1:2] + expected[9:12], bytes(4))
        out.extend(b"!")

    def test_typed_export_is_independent_of_original_view(self) -> None:
        storage = array("I", [0] * 8)
        view = memoryview(storage)
        value = Location(1, 2, 3)
        with EncodeBuffer(view) as prepared:
            view.release()
            prepared.write(value, 3)
            with self.assertRaises(BufferError):
                storage.append(1)
        storage.append(1)
        self.assertEqual(memoryview(storage).cast("B")[3:27], value.encode())

    def test_prepared_failure_keeps_bounds_and_original_view(self) -> None:
        storage = bytearray(b"!" * 24)
        original = memoryview(storage)
        value = Location(1, 2, 3)
        with EncodeBuffer(original) as prepared:
            for offset in (-1, 1):
                with self.assertRaises(ValueError):
                    prepared.write(value, offset)
            self.assertRaises(TypeError, prepared.write, value, 0.0)
            self.assertEqual(storage, b"!" * 24)
        with self.assertRaises(ValueError):
            prepared.write(value)
        prepared.close()
        self.assertEqual(len(original), 24)

    def test_prepared_rejects_readonly_and_noncontiguous_buffers(self) -> None:
        with self.assertRaises(TypeError):
            EncodeBuffer(bytes(24))
        caller_view = memoryview(bytearray(48))[::2]
        with self.assertRaises(ValueError):
            EncodeBuffer(caller_view)
        self.assertEqual(len(caller_view), 24)

    def test_prepared_first_field_adapter_uses_the_same_width_checks(self) -> None:
        class CustomLocation(Location):
            def encode(self) -> bytes:
                return Location(9, 8, 7).encode()

        class ShortLocation(Location):
            def encode(self) -> bytes:
                return b""

        dimension = Dimension(4.0, 5.0, 6.0)
        orientation = Orientation(0.0, 0.5, 1.0)
        custom = RectVol1GeomRec(CustomLocation(1, 2, 3), dimension, orientation)
        short = RectVol1GeomRec(ShortLocation(1, 2, 3), dimension, orientation)
        storage = bytearray(b"!" * custom.wire_size)
        with EncodeBuffer(storage) as prepared:
            with self.assertRaises(ValueError):
                prepared.write(short)
            self.assertEqual(storage, b"!" * custom.wire_size)
            self.assertEqual(prepared.write(custom), custom.wire_size)
        self.assertEqual(storage, custom.encode())

    def test_prepared_late_adapter_failure_can_leave_a_partial_record(self) -> None:
        class ShortOrientation(Orientation):
            def encode(self) -> bytes:
                return b""

        location = Location(1, 2, 3)
        dimension = Dimension(4, 5, 6)
        bad = RectVol1GeomRec(location, dimension, ShortOrientation(0, 0, 0))
        storage = bytearray(b"!" * (bad.wire_size + 2))
        with EncodeBuffer(storage) as prepared, self.assertRaises(ValueError):
            prepared.write(bad, 1)
        self.assertEqual(
            storage, b"!" + location.encode() + dimension.encode() + b"!" * 13
        )
