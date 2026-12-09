"""Test the qualification harness with deliberately synthetic fixtures only."""

import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from check_rpr_witnesses import REQUIRED, verify


class WitnessHarnessTests(TestCase):
    def test_known_narrow_variant_and_a_following_array_sibling(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "witness.json"
            bundle = {
                "schema": "rpr-wire-witness-v1",
                "vectors": [
                    {
                        "id": "synthetic-narrow",
                        "key": "variant_record:AttachedOrArticulatedPartParameterTypeVariantStruct",
                        "source": "Handwritten synthetic test; not independent encoder data",
                        "expected": [0, [0x89ABCDEF, 0x42]],
                        "wire_hex": "000000000000000589abcdef42",
                    },
                    {
                        "id": "synthetic-sibling",
                        "key": "array:VariableParameterVariantStructArray",
                        "source": "Handwritten synthetic test; not independent encoder data",
                        "expected": [
                            [3, [10, [1, 2, 0x1234, 3, 4, 5, 6]]],
                            [3, [20, [1, 2, 0x5678, 3, 4, 5, 6]]],
                        ],
                        "wire_hex": (
                            "0000000200000000"
                            "030000000000000a0a000102123403040506000000000000"
                            "030000000000000a14000102567803040506"
                        ),
                    },
                ],
            }
            path.write_text(json.dumps(bundle), encoding="utf-8")
            self.assertEqual(verify(path), REQUIRED)
            bundle["vectors"].pop()
            path.write_text(json.dumps(bundle), encoding="utf-8")
            self.assertEqual(verify(path), {"narrow-known-selector"})
            bundle["vectors"][0]["wire_hex"] = "000000000000000589abcdef43"
            path.write_text(json.dumps(bundle), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "supplied semantics"):
                verify(path)
