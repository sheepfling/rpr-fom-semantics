"""Isolate wheel builds from stale setuptools output."""

from sys import argv
from tempfile import TemporaryDirectory

from setuptools import setup

# Setuptools installs the entire build tree, including files left by earlier
# builds. Isolate wheel staging without deleting shared build or CMake outputs.
with TemporaryDirectory(prefix="rpr3-wheel-") as staging:
    setup(
        options={"build": {"build_base": staging}} if "bdist_wheel" in argv else {},
    )
