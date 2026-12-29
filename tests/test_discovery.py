"""Exercise discovery using the same vectors as the wire codecs."""

import json
from pathlib import Path
from unittest import TestCase

from rpr_fom.rpr3 import (
    DecodeError,
    Location,
    dynamic,
    registry,
    scalar_arrays,
    scalars,
)
from rpr_fom.rpr3.dynamic import Profile
from rpr_fom.rpr3.enums import CountryEnum16
from rpr_fom.rpr3.registry import TypedValue, ValidationError, WireRecord


class DiscoveryTests(TestCase):
    def test_search_and_exact_resolution(self) -> None:
        matches = registry.search("  loCATION ", kind="fixed_record")
        self.assertGreater(len(matches), 1)
        self.assertTrue(all(e.kind == "fixed_record" for e in matches))
        location = registry.datatype("LocationStruct")
        self.assertIn(location.entry, matches)
        self.assertEqual(location, registry.datatype("fixed_record:LocationStruct"))
        self.assertEqual([f.name for f in location.fields], ["X", "Y", "Z"])
        self.assertIs(location.python_type, Location)
        self.assertEqual(location.wire_size, 24)
        self.assertEqual(location.decode(Location(1, 2, 3).encode()), (1, 2, 3))
        self.assertIsNone(registry.lookup("LocationStruct"))
        for unknown in ("Location", "locationstruct", "field:LocationStruct.X"):
            with self.assertRaisesRegex(KeyError, "registry.search"):
                registry.datatype(unknown)
        self.assertEqual(registry.search("no such type"), ())

    def test_named_types_and_dynamic_fallback(self) -> None:
        country = registry.datatype("CountryEnum16")
        self.assertIs(country.python_type, CountryEnum16)
        self.assertEqual(country.wire_size, 2)
        self.assertEqual(country.fields, ())
        variant = registry.datatype("EnvironmentRecVariantStruct")
        self.assertIsNone(variant.named_codec)
        self.assertIsNone(variant.python_type)
        self.assertIsNone(variant.wire_size)
        with self.assertRaises(DecodeError) as caught:
            variant.decode(b"", profile=Profile.STRICT_HLA)
        self.assertEqual(caught.exception.code, "unsupported")
        self.assertIn("Profile.RPR_3_0", " ".join(caught.exception.__notes__))
        with self.assertRaisesRegex(ValueError, "limit"):
            country.encode(1, node_limit=0)

    def test_one_pass_member_selection_and_diagnostics(self) -> None:
        aircraft = registry.object_class("Aircraft")
        names = ("EntityType", "EntityIdentifier")
        self.assertEqual(tuple(aircraft.new(iter(names))), names)
        with self.assertRaisesRegex(ValueError, "distinct"):
            aircraft.new(iter(names + names))
        error = ValidationError(iter(names))
        error.add_note("context")
        self.assertEqual(error.errors, names)
        self.assertEqual(error.__notes__, ["context"])

    def test_typed_record_and_array_inputs(self) -> None:
        value = Location(1, 2, 3)
        record: WireRecord = value
        self.assertEqual(
            registry.datatype("LocationStruct").encode(record), value.encode()
        )
        array = registry.datatype("LocationStructArray")
        wire = array.encode((value,))
        decoded: TypedValue = array.decode_typed(wire)
        self.assertEqual(decoded, (value,))
        self.assertEqual(array.encode(decoded), wire)
        self.assertEqual(array.encode(((1, 2, 3),)), wire)
        self.assertEqual(array.decode_typed(array.encode(())), ())

    def test_discovered_codecs_round_trip_every_fixture(self) -> None:
        entries = registry.search("")
        self.assertEqual(len(entries), 710)
        self.assertEqual([e.key for e in entries], sorted(e.key for e in entries))
        seen: set[str] = set()
        for filename in ("dynamic_vectors.tsv", "rpr_extended_vectors.tsv"):
            for line in Path(__file__).with_name(filename).read_text().splitlines():
                key, hex_wire = line.split("\t")
                seen.add(key)
                with self.subTest(key=key):
                    wire = b"" if hex_wire == "-" else bytes.fromhex(hex_wire)
                    datatype = registry.datatype(key)
                    self.assertEqual(datatype, registry.datatype(datatype.entry.name))
                    self.assertEqual(datatype.encode(datatype.decode(wire)), wire)
                    if datatype.wire_size is not None:
                        self.assertEqual(datatype.wire_size, len(wire))
                    self.assertEqual(
                        datatype.encode_named(datatype.decode_named(wire)), wire
                    )
                    offset = 0
                    for span in datatype.explain(wire):
                        self.assertEqual(span.offset, offset)
                        self.assertEqual(
                            span.data, wire[offset : offset + len(span.data)]
                        )
                        offset += len(span.data)
                    self.assertEqual(offset, len(wire))
                    labelled = datatype.decode_named(wire, json_safe=True, labels=True)
                    restored = json.loads(json.dumps(labelled, allow_nan=False))
                    datatype.validate(restored)
                    self.assertEqual(datatype.encode_named(restored), wire)
                    codec = datatype.named_codec
                    self.assertEqual(codec is not None, bool(datatype.entry.codec))
                    if codec is None:
                        continue
                    self.assertEqual(datatype.encode(datatype.decode_typed(wire)), wire)
                    if isinstance(codec, type):
                        encoded = codec.decode(wire).encode()
                    elif isinstance(codec, scalars.Scalar):
                        self.assertEqual(codec.wire_size, datatype.wire_size)
                        encoded = codec.encode(codec.decode(wire))
                    elif isinstance(codec, scalar_arrays.Array):
                        items = codec.decode(wire)
                        self.assertEqual(codec.encoded_size(len(items)), len(wire))
                        encoded = codec.encode(items)
                    else:
                        encoded = codec.encode(codec.decode(wire))
                    self.assertEqual(encoded, wire)
        self.assertEqual(seen, {entry.key for entry in entries})


class DiagnosticTests(TestCase):
    def test_record_arity_and_nested_scalar(self) -> None:
        with self.assertRaises(ValueError) as caught:
            registry.datatype("LocationStruct").encode((1, 2))
        self.assertEqual(str(caught.exception), "invalid_value")
        self.assertIn(
            "3 fields (X, Y, Z), received 2", " ".join(caught.exception.__notes__)
        )
        with self.assertRaises(ValueError) as caught:
            dynamic.encode("array:LocationStructArray", ((1, 2, b"bad"),))
        notes = " ".join(caught.exception.__notes__)
        self.assertIn("LocationStructArray[0].Z", notes)
        self.assertIn("MeterFloat64, received bytes", notes)

    def test_short_wire_points_to_nested_field(self) -> None:
        with self.assertRaises(DecodeError) as caught:
            registry.datatype("EntityIdentifierStruct").decode(bytes(3))
        self.assertEqual(caught.exception.code, "wrong_size")
        notes = " ".join(caught.exception.__notes__)
        self.assertIn("FederateIdentifier.ApplicationID", notes)
        self.assertIn("offset 2, have 1", notes)

    def test_variants_preserve_the_payload_path_and_wire_offset(self) -> None:
        standard = registry.datatype("StationNameLocationVariantStruct")
        with self.assertRaises(ValueError) as caught:
            standard.encode((15,))
        self.assertIn("Selector 15 expects", " ".join(caught.exception.__notes__))
        extended = registry.datatype("EnvironmentRecVariantStruct")
        with self.assertRaises(DecodeError) as caught:
            extended.decode(bytes.fromhex("000a000000000008") + bytes(8))
        notes = " ".join(caught.exception.__notes__)
        self.assertIn("EnvironmentRecVariantStruct.payload.Y", notes)
        self.assertIn("offset 16", notes)
