"""Combined regeneration CLI and explicit update staging."""

import os
import re
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "tools" / "regenerate.py"


def run(source: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(CLI), str(source), *args],
        cwd=ROOT,
        check=False,
        text=True,
        capture_output=True,
    )


class RegenerateTests(TestCase):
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
                self.assertIn("Verified 43", result.stdout)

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
