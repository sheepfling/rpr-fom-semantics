"""Combined regeneration CLI and explicit update staging."""

import ast
import os
import re
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]


def run(source: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "tools.regenerate", str(source), *args],
        cwd=ROOT,
        check=False,
        text=True,
        capture_output=True,
    )


class RegenerateTests(TestCase):
    def test_record_semantics_requires_separate_output_root(self) -> None:
        result = run(ROOT / "unused.zip", "--include-record-semantics")
        self.assertEqual(result.returncode, 2)
        self.assertIn("outside this checkout", result.stderr)

    def test_staging_never_targets_a_second_checkout(self) -> None:
        with TemporaryDirectory() as tmp:
            other = Path(tmp)
            (other / ".git").mkdir()
            for flag in ("--candidate", "--include-record-semantics"):
                with self.subTest(flag=flag):
                    out = other / "nested" / "staging"
                    result = run(ROOT / "unused.zip", flag, "--output-root", str(out))
                    self.assertEqual(result.returncode, 2)
                    self.assertIn("outside any source checkout", result.stderr)
                    self.assertFalse(out.exists())

    def test_staging_preflights_nested_checkouts_and_symlinks(self) -> None:
        from tools.annex_source import check_staging_destinations

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            stage = root / "stage"
            nested = stage / "docs"
            (nested / ".git").mkdir(parents=True)
            with self.assertRaisesRegex(ValueError, "outside any source checkout"):
                check_staging_destinations(["docs/annex-source.json"], stage, ROOT)
            if sys.platform != "win32":
                (nested / "annex-source.json").symlink_to(stage / "valid.json")
                with self.assertRaisesRegex(ValueError, "outside any source checkout"):
                    check_staging_destinations(["docs/annex-source.json"], stage, ROOT)
                (stage / "src").symlink_to(root, target_is_directory=True)
                with self.assertRaisesRegex(ValueError, "escapes output root"):
                    check_staging_destinations(["src/record_semantics.py"], stage, ROOT)

    @skipUnless(
        os.environ.get("RPR3_ANNEX_A"), "requires the caller's pinned Annex A ZIP"
    )
    def test_local_record_semantics_keeps_projection_and_wire_data_identical(
        self,
    ) -> None:
        source = Path(os.environ["RPR3_ANNEX_A"])
        with TemporaryDirectory() as tmp:
            out = Path(tmp)
            result = run(
                source,
                "--include-record-semantics",
                "--include-enum-semantics",
                "--output-root",
                str(out),
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("Regenerated 56", result.stdout)
            py = out / "src/rpr3"
            tree = ast.parse((py / "record_semantics.py").read_text(encoding="utf-8"))
            catalog = tree.body[1]
            assert isinstance(catalog, ast.AnnAssign) and catalog.value is not None
            notes = ast.literal_eval(catalog.value)
            self.assertEqual(len(notes), 822)
            self.assertEqual(
                sum(
                    key.startswith(("fixed_record:", "variant_record:"))
                    for key in notes
                ),
                160,
            )
            for axis in "XYZ":
                key = f"field:AngularVelocityVectorStruct.{axis}AngularVelocity"
                self.assertIn(f"body {axis} axis", notes[key])
            for name in ("records.py", "composite_records.py", "static_records.py"):
                compile((py / name).read_bytes(), name, "exec")
            enum_tree = ast.parse((py / "enums.py").read_text(encoding="utf-8"))
            enum_defs = [
                node for node in enum_tree.body if isinstance(node, ast.ClassDef)
            ]
            self.assertEqual(len(enum_defs), 402)
            self.assertTrue(all(ast.get_docstring(node) for node in enum_defs))
            parsed = ast.parse((py / "records.py").read_text(encoding="utf-8"))
            record = next(
                node
                for node in parsed.body
                if isinstance(node, ast.ClassDef)
                and node.name == "AngularVelocityVector"
            )
            self.assertIn("[editorial override]", ast.get_docstring(record) or "")
            for name in (
                "dynamic_layouts.jsonl",
                "projection_strings.tsv",
                "registry.tsv",
            ):
                self.assertEqual(
                    (py / "_data" / name).read_bytes(),
                    (ROOT / "src/rpr3/_data" / name).read_bytes(),
                )

    @skipUnless(
        os.environ.get("RPR3_ANNEX_A"), "requires the caller's pinned Annex A ZIP"
    )
    def test_module_uses_explicit_checkout_from_another_directory(self) -> None:
        source = Path(os.environ["RPR3_ANNEX_A"]).resolve()
        with TemporaryDirectory() as tmp:
            result = subprocess.run(
                [sys.executable, "-m", "tools.regenerate", str(source),
                 "--checkout", str(ROOT), "--check"],
                cwd=tmp,
                env={**os.environ, "PYTHONPATH": str(ROOT)},
                check=False,
                text=True,
                capture_output=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("Verified 54", result.stdout)
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_unsafe_zip_is_rejected_before_staging(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            bad = root / "bad.zip"
            with ZipFile(bad, "w") as archive:
                archive.writestr("../example.xml", "<objectModel/>")
            out = root / "out"
            result = run(bad, "--candidate", "--output-root", str(out))
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("unsafe XML path", result.stderr)
            self.assertFalse(out.exists())

    @skipUnless(
        os.environ.get("RPR3_ANNEX_A"), "requires the caller's pinned Annex A ZIP"
    )
    def test_repack_directory_staleness_and_candidate(self) -> None:
        source = Path(os.environ["RPR3_ANNEX_A"])
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            xml = root / "xml"
            xml.mkdir()
            repack = root / "repacked.zip"
            with (
                ZipFile(source) as original,
                ZipFile(repack, "w", ZIP_DEFLATED) as mirror,
            ):
                for name in reversed(original.namelist()):
                    blob = original.read(name)
                    (xml / Path(name).name).write_bytes(blob)
                    mirror.writestr("wrapped/" + Path(name).name, blob)
            for source_copy in (xml, repack):
                result = run(source_copy, "--check")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("Verified 54", result.stdout)

            out = root / "out"
            result = run(xml, "--output-root", str(out))
            self.assertEqual(result.returncode, 0, result.stderr)
            (out / "docs" / "coverage.md").write_text("stale\n")
            stale = run(xml, "--check", "--output-root", str(out))
            self.assertNotEqual(stale.returncode, 0)
            self.assertIn("docs/coverage.md", stale.stderr)
            self.assertEqual((out / "docs" / "coverage.md").read_text(), "stale\n")

            base = next(xml.glob("RPR-Base_*.xml"))
            changed, edits = re.subn(
                rb"(<version>)[^<]+", rb"\g<1>3.0-candidate", base.read_bytes(), count=1
            )
            self.assertEqual(edits, 1)
            base.write_bytes(changed)
            reject = run(xml, "--output-root", str(out))
            self.assertNotEqual(reject.returncode, 0)
            self.assertIn("differs from the pin", reject.stderr)
            candidate = run(xml, "--candidate", "--output-root", str(out))
            self.assertEqual(candidate.returncode, 0, candidate.stderr)
            self.assertIn(f"changed: {base.name}", candidate.stdout)
            self.assertNotEqual(
                (ROOT / "docs" / "annex-source.json").read_bytes(),
                (out / "docs" / "annex-source.json").read_bytes(),
            )
            result = run(xml, "--candidate", "--output-root", str(out), "--check")
            self.assertEqual(result.returncode, 0, result.stderr)
