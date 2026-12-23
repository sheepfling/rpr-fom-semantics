"""Test configuration at the integration boundary independently of local inputs."""

from os import environ
from pathlib import Path
from unittest import SkipTest, TestCase
from unittest.mock import patch

from _integration import (
    ANNEX_A,
    CABI_LIBRARY,
    PROJECTION_TEST,
    annex_a,
    cabi_library,
    optional_cabi_library,
    projection_command,
)


class IntegrationSettingsTests(TestCase):
    def test_missing_and_empty_inputs_only_skip_dependent_checks(self) -> None:
        with patch.dict(environ, clear=True):
            for value in (None, ""):
                with self.subTest(value=value):
                    if value is not None:
                        environ.update(
                            {
                                ANNEX_A: value,
                                CABI_LIBRARY: value,
                                PROJECTION_TEST: value,
                            }
                        )
                    self.assertIsNone(optional_cabi_library())
                    with self.assertRaisesRegex(SkipTest, ANNEX_A):
                        annex_a()
                    with self.assertRaisesRegex(SkipTest, CABI_LIBRARY):
                        cabi_library()
                    with self.assertRaisesRegex(SkipTest, PROJECTION_TEST):
                        projection_command()

    def test_inputs_are_resolved_when_requested(self) -> None:
        with patch.dict(
            environ,
            {
                ANNEX_A: "local/archive.zip",
                CABI_LIBRARY: "build/library.so",
                PROJECTION_TEST: "./project",
            },
        ):
            self.assertEqual(annex_a(), Path("local/archive.zip"))
            self.assertEqual(cabi_library(), Path("build/library.so"))
            self.assertEqual(optional_cabi_library(), cabi_library())
            self.assertEqual(projection_command(), "./project")
            environ[PROJECTION_TEST] = "project"
            self.assertEqual(projection_command(), "project")
