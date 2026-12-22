"""Open bundled tables from a source tree or a compressed wheel."""

from collections.abc import Iterator
from contextlib import contextmanager
from gzip import GzipFile
from importlib.resources import files
from io import TextIOWrapper
from typing import TextIO


@contextmanager
def open_table(name: str) -> Iterator[TextIO]:
    resources = files("rpr3").joinpath("_data")
    compressed = resources.joinpath(f"{name}.gz")
    if compressed.is_file():
        with (
            compressed.open("rb") as raw,
            GzipFile(fileobj=raw) as data,
            TextIOWrapper(data, encoding="utf-8") as stream,
        ):
            yield stream
    else:
        with resources.joinpath(name).open(encoding="utf-8") as stream:
            yield stream
