import csv
from collections import Counter
from pathlib import Path
from unittest import TestCase

from rpr3_semantics.catalog import lookup, symbols


class CoverageTests(TestCase):
    def test_inventory_equals_catalog_and_flags_only_working_codecs(self) -> None:
        path = Path(__file__).resolve().parents[1] / "docs" / "datatypes.csv"
        with path.open(encoding="utf-8", newline="") as stream:
            rows = tuple(csv.DictReader(stream))
        expected_keys = {
            entry.key
            for entry in symbols()
            if entry.key.split(":", 1)[0]
            in {"basic", "simple", "enum", "array", "fixed_record", "variant_record"}
        }
        keys = [f"{row['kind']}:{row['symbol']}" for row in rows]
        self.assertEqual(len(keys), 710)
        self.assertEqual(set(keys), expected_keys)
        self.assertEqual(len({row["module"] for row in rows}), 14)
        self.assertEqual(sum(int(row["record_member_count"]) for row in rows), 662)
        self.assertEqual(
            Counter(row["disposition"] for row in rows)["cpp_python_cabi"], 26
        )
        self.assertEqual(
            Counter(row["disposition"] for row in rows)["cpp_python_scalar"], 481
        )
        for key, row in zip(keys, rows, strict=True):
            value = lookup(key)
            assert value is not None
            self.assertEqual(
                value.codec,
                {
                    "cpp_python_cabi": "standalone",
                    "cpp_python_scalar": "scalar",
                    "cpp_python_scalar_array": "scalar_array",
                    "cpp_python_static_record": "static_record",
                    "cpp_python_static_record_array": "static_record_array",
                }.get(row["disposition"]),
            )
