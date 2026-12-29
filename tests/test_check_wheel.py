"""Reject contaminated or oversized wheels before installation."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from zipfile import ZipFile

from tools.check_wheel import MAX_WHEEL_BYTES, check_wheel


class WheelChecks(TestCase):
    def setUp(self) -> None:
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.wheel = Path(directory.name) / "rpr_fom_semantics-1.0-py3-none-any.whl"

    def test_rejects_stale_files_even_under_budget(self) -> None:
        for name in (
            "rpr3_semantics/registry.tsv",
            "rpr3/__init__.py",
            "rpr_fom/rpr3/obsolete.py",
            "rpr_fom/rpr3/_data/registry.tsv",
            "rpr_fom/rpr3/_data/registry.tsv.gz",
            "rpr_fom/rpr3/_data/dynamic_layouts.jsonl",
            "rpr_fom/rpr3/_data/RPR-Base.xml",
            "other_package/__init__.py",
        ):
            with self.subTest(name=name):
                with ZipFile(self.wheel, "w") as archive:
                    archive.writestr(name, b"stale")
                with self.assertRaisesRegex(SystemExit, "unexpected files") as error:
                    check_wheel(self.wheel)
                self.assertIn(name, str(error.exception))

    def test_rejects_retired_package_in_metadata(self) -> None:
        with ZipFile(self.wheel, "w") as archive:
            archive.writestr(
                "rpr_fom_semantics-1.0.dist-info/top_level.txt", b"rpr_fom\nrpr3\n"
            )
        with self.assertRaisesRegex(SystemExit, "only the rpr_fom package"):
            check_wheel(self.wheel)

    def test_rejects_duplicate_members(self) -> None:
        with ZipFile(self.wheel, "w") as archive:
            archive.writestr("rpr_fom/py.typed", b"")
            with self.assertWarns(UserWarning):
                archive.writestr("rpr_fom/py.typed", b"")
        with self.assertRaisesRegex(SystemExit, "duplicate entries"):
            check_wheel(self.wheel)

    def test_download_budget_includes_archive_overhead(self) -> None:
        with ZipFile(self.wheel, "w") as archive:
            archive.writestr("rpr3/__init__.py", bytes(MAX_WHEEL_BYTES))
        with self.assertRaisesRegex(SystemExit, "exceeds 1 MiB"):
            check_wheel(self.wheel)
