"""Keep generated tables diffable in Git and compact in the installed wheel."""

from gzip import compress
from pathlib import Path
from sys import argv
from tempfile import TemporaryDirectory
from typing import Final

from setuptools import setup
from setuptools.command.build_py import build_py

_COMPRESSED_TABLES: Final = (
    "projection_nodes.tsv",
    "projection_strings.tsv",
    "registry.tsv",
)


class BuildPy(build_py):
    def run(self) -> None:
        super().run()
        if self.editable_mode:
            return
        for path in self._table_outputs():
            path.with_suffix(path.suffix + ".gz").write_bytes(
                compress(path.read_bytes(), mtime=0),
            )
            path.unlink()

    def _table_outputs(self) -> tuple[Path, ...]:
        root = Path(self.build_lib) / "rpr_fom" / "rpr3" / "_data"
        return tuple(root / name for name in _COMPRESSED_TABLES)

    def get_outputs(self, include_bytecode: bool = True) -> list[str]:
        outputs = super().get_outputs(include_bytecode)
        if self.editable_mode:
            return outputs
        compressed = {str(path) for path in self._table_outputs()}
        return [f"{path}.gz" if path in compressed else path for path in outputs]


# Setuptools installs the entire build tree, including files left by earlier
# builds. Isolate wheel staging without deleting shared build or CMake outputs.
with TemporaryDirectory(prefix="rpr3-wheel-") as staging:
    setup(
        cmdclass={"build_py": BuildPy},
        options={"build": {"build_base": staging}} if "bdist_wheel" in argv else {},
    )
