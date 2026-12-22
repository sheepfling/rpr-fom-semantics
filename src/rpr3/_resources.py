"""Open bundled tables from a source tree or a compressed wheel."""

from collections.abc import Iterator as _Iterator
from contextlib import contextmanager as _contextmanager
from gzip import GzipFile as _GzipFile
from importlib.resources import files as _files
from io import TextIOWrapper as _TextIOWrapper
from typing import TextIO as _TextIO


@_contextmanager
def open_table(name: str) -> _Iterator[_TextIO]:
    resources = _files("rpr3").joinpath("_data")
    compressed = resources.joinpath(f"{name}.gz")
    if compressed.is_file():
        with (
            compressed.open("rb") as raw,
            _GzipFile(fileobj=raw) as data,
            _TextIOWrapper(data, encoding="utf-8") as stream,
        ):
            yield stream
    else:
        with resources.joinpath(name).open(encoding="utf-8") as stream:
            yield stream
