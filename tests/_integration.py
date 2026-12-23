"""Resolve optional integration inputs when a test needs them."""

from os import environ
from pathlib import Path
from typing import Final
from unittest import SkipTest

ANNEX_A: Final = "RPR3_ANNEX_A"
CABI_LIBRARY: Final = "RPR3_CABI_LIBRARY"
PROJECTION_TEST: Final = "RPR3_PROJECTION_TEST"


def _required(name: str) -> str:
    value = environ.get(name)
    if not value:
        raise SkipTest(f"Set {name} to enable this integration test")
    return value


def annex_a() -> Path:
    return Path(_required(ANNEX_A))


def cabi_library() -> Path:
    return Path(_required(CABI_LIBRARY))


def optional_cabi_library() -> Path | None:
    """Allow the pure Python part of a mixed test to run without a native build."""
    value = environ.get(CABI_LIBRARY)
    return Path(value) if value else None


def projection_command() -> str:
    """Preserve PATH lookup and explicit relative executable paths."""
    return _required(PROJECTION_TEST)
