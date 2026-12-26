"""Verify an RPR Python wheel without importing from the source checkout."""

from argparse import ArgumentParser
from gzip import decompress
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory
from typing import Final
from venv import EnvBuilder
from zipfile import ZipFile

MAX_WHEEL_BYTES: Final = 1024 * 1024

# Explicit contract: don't derive this list from the wheel or package globs.
_RESOURCES: Final = frozenset(
    {
        "_data/catalog.tsv",
        "_data/registry.tsv.gz",
        "_data/scalars.tsv",
        "_data/scalar_arrays.tsv",
        "_data/dynamic_layouts.jsonl",
        "_data/projection_attributes.tsv",
        "_data/projection_bindings.tsv",
        "_data/projection_modules.tsv",
        "_data/projection_nodes.tsv.gz",
        "_data/projection_strings.tsv.gz",
    },
)

_SMOKE: Final = """\
import sys
from importlib.metadata import distribution
from importlib.util import find_spec
from pathlib import Path

from rpr_fom import rpr3
from rpr_fom.rpr3 import catalog, dynamic, grim, projection, registry, scalar_arrays, scalars
from rpr_fom.rpr3.enums import PlatformSurfaceOtherVesselsSubcategoriesEnum8

assert sys.prefix != sys.base_prefix
assert find_spec("rpr3") is None
assert rpr3.Location.__module__ == "rpr_fom.rpr3"
assert distribution("rpr-fom-semantics").metadata["Name"] == "rpr-fom-semantics"
assert Path(rpr3.__file__).resolve().is_relative_to(Path(sys.prefix).resolve())
assert catalog.lookup("fixed_record:LocationStruct") is not None
assert len(registry.children("fixed_record:LocationStruct")) == 3
assert len(registry.search("")) == 710
location = registry.datatype("LocationStruct")
assert location.python_type is rpr3.Location
assert location.decode(location.encode((1, 2, 3))) == (1, 2, 3)
point = rpr3.Location(1, 2, 3)
storage = bytearray(point.wire_size)
with rpr3.EncodeBuffer(storage) as writer:
    assert writer.write(point) == len(storage)
assert storage == point.encode()
storage.append(0)
assert location.decode_typed(location.encode(point)) == point
identity = registry.object_class("Aircraft").attribute("EntityIdentifier")
assert identity.decode_named(bytes(6))["EntityNumber"] == 0
identity.validate(identity.new())
assert registry.resolve("Aircraft.EntityIdentifier").datatype == identity.key
assert grim.default(registry.object_class("ArealObject").entry.key, "PercentComplete") == 100
assert registry.datatype("EntityTypeVPStruct").named_codec is not None
assert len(scalars.codecs()) == 481
assert PlatformSurfaceOtherVesselsSubcategoriesEnum8.v_Catamaran == 7
assert len(scalar_arrays.codecs()) == 23
assert len(projection.modules()) == 15
assert projection.get(49982) is not None
(field,) = projection.occurrences("field:LocationStruct.X")
assert field.child("dataType").text == "MeterFloat64"
annex_types = {
    entry.key for entry in registry.entries()
    if entry.kind in {"basic", "simple", "enum", "array", "fixed_record", "variant_record"}
}
assert len(annex_types) == 710
assert annex_types <= set(dynamic.supported_keys())
assert len(annex_types.intersection(dynamic.supported_keys(dynamic.Profile.STRICT_HLA))) == 674

key = "variant_record:AttachedOrArticulatedPartParameterTypeVariantStruct"
wire = bytes.fromhex("000000000500000089abcdef42")
assert dynamic.encode(key, dynamic.decode(key, wire)) == wire
aircraft = registry.object_class("Aircraft")
values = aircraft.new(attributes=["EntityIdentifier", "EntityType"])
aircraft.validate(values)
parts = aircraft.encode_attributes(values)
assert parts == {"EntityIdentifier": bytes(6), "EntityType": bytes(8)}
assert identity.explain(parts["EntityIdentifier"])[0].path == "FederateIdentifier.SiteID"
assert "EntityIdentifier" in aircraft.json_schema()["properties"]
print("Installed rpr_fom.rpr3 resources and default RPR codec verified.")
"""


def check_wheel(wheel: Path) -> None:
    wheel = wheel.resolve(strict=True)
    size = wheel.stat().st_size
    if size > MAX_WHEEL_BYTES:
        raise SystemExit(f"Wheel exceeds 1 MiB budget ({size:,} bytes)")
    root = Path(__file__).resolve().parents[1]
    source = root / "src" / "rpr_fom" / "rpr3"
    expected = {f"rpr_fom/rpr3/{name}" for name in _RESOURCES}
    expected.update({"rpr_fom/__init__.py", "rpr_fom/py.typed"})
    expected.update(
        f"rpr_fom/rpr3/{path.name}"
        for path in source.glob("*.py")
        if path.name != "record_semantics.py"
    )
    if not wheel.name.startswith("rpr_fom_semantics-"):
        raise SystemExit(f"Unexpected wheel name: {wheel.name}")
    version = wheel.name.split("-")[1]
    metadata = f"rpr_fom_semantics-{version}.dist-info/"
    with ZipFile(wheel) as archive:
        members = set(archive.namelist())
        if len(members) != len(archive.infolist()):
            raise SystemExit("Wheel contains duplicate entries")
        unexpected = {
            name for name in members - expected if not name.startswith(metadata)
        }
        if unexpected:
            raise SystemExit(
                f"Wheel contains unexpected files: {', '.join(sorted(unexpected))}"
            )
        top_level = metadata + "top_level.txt"
        if top_level in members and archive.read(top_level).splitlines() != [b"rpr_fom"]:
            raise SystemExit("Wheel metadata must declare only the rpr_fom package")
        if missing := expected - members:
            raise SystemExit(f"Wheel is missing files: {', '.join(sorted(missing))}")
        for name in sorted(_RESOURCES):
            if name.endswith(".gz") and not decompress(archive.read(f"rpr_fom/rpr3/{name}")):
                raise SystemExit(f"Wheel contains an empty table: {name}")
    print(f"Wheel size {size:,} bytes (1 MiB budget)")

    with TemporaryDirectory(prefix="rpr3-wheel-check-") as directory:
        scratch = Path(directory)
        builder = EnvBuilder(with_pip=True)
        env_dir = scratch / "venv"
        builder.create(env_dir)
        python = builder.ensure_directories(env_dir).env_exe
        run(
            [
                python,
                "-I",
                "-m",
                "pip",
                "--isolated",
                "install",
                "--no-index",
                "--no-deps",
                str(wheel),
            ],
            cwd=scratch,
            check=True,
        )
        run([python, "-I", "-c", _SMOKE], cwd=scratch, check=True)
        run([python, "-I", root / "examples" / "aircraft.py"], cwd=scratch, check=True)
        run(
            [
                python,
                "-I",
                "-m",
                "rpr_fom.rpr3",
                "decode",
                "EntityIdentifierStruct",
                "000100020003",
            ],
            cwd=scratch,
            check=True,
        )


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("wheel", type=Path)
    check_wheel(parser.parse_args().wheel)


if __name__ == "__main__":
    main()
