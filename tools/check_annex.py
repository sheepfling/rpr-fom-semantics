"""Check the source fingerprints and field layout of the selected records."""

from argparse import ArgumentParser
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Final
from xml.etree import ElementTree

from .annex_source import Annex, load_locked


@dataclass(frozen=True, slots=True)
class Field:
    name: str
    datatype: str


@dataclass(frozen=True, slots=True)
class Primitive:
    module: str
    tag: str
    name: str
    representation: str


RECORDS: Final = MappingProxyType({
    "FederateIdentifierStruct": (
        Field("SiteID", "UnsignedInteger16"),
        Field("ApplicationID", "UnsignedInteger16"),
    ),
    "EntityIdentifierStruct": (
        Field("FederateIdentifier", "FederateIdentifierStruct"),
        Field("EntityNumber", "UnsignedInteger16"),
    ),
    "EntityTypeStruct": (
        Field("EntityKind", "UnsignedInteger8"),
        Field("Domain", "UnsignedInteger8"),
        Field("CountryCode", "CountryEnum16"),
        Field("Category", "UnsignedInteger8"),
        Field("Subcategory", "UnsignedInteger8"),
        Field("Specific", "UnsignedInteger8"),
        Field("Extra", "UnsignedInteger8"),
    ),
    "OrientationStruct": tuple(
        Field(axis, "AngleRadianFloat32") for axis in ("Psi", "Theta", "Phi")
    ),
    "LocationStruct": tuple(Field(axis, "MeterFloat64") for axis in "XYZ"),
})


def check(annex: Annex) -> None:
    source = annex
    modules = {
        name: ElementTree.fromstring(source.family(name))
        for name in ("Base", "Foundation", "Enumerations")
    }
    base = modules["Base"]
    records = {
        node.findtext("{*}name"): node for node in base.findall(".//{*}fixedRecordData")
    }
    for name, expected in RECORDS.items():
        record = records[name]
        actual = tuple(
            Field(field.findtext("{*}name", ""), field.findtext("{*}dataType", ""))
            for field in record.findall("{*}field")
        )
        if record.findtext("{*}encoding") != "HLAfixedRecord" or actual != expected:
            raise ValueError(f"record mismatch: {name}")
    for expected_type in (
        Primitive("Base", "simpleData", "UnsignedInteger16", "RPRunsignedInteger16BE"),
        Primitive("Base", "simpleData", "UnsignedInteger8", "RPRunsignedInteger8BE"),
        Primitive("Base", "simpleData", "MeterFloat64", "HLAfloat64BE"),
        Primitive("Base", "simpleData", "AngleRadianFloat32", "HLAfloat32BE"),
        Primitive("Enumerations", "enumeratedData", "CountryEnum16", "RPRunsignedInteger16BE"),
    ):
        typename = next(
            (
                n
                for n in modules[expected_type.module].findall(f".//{{*}}{expected_type.tag}")
                if n.findtext("{*}name") == expected_type.name
            ),
            None,
        )
        if typename is None or typename.findtext("{*}representation") != expected_type.representation:
            raise ValueError(f"representation mismatch: {expected_type.name}")
    primitive = next(
        n
        for n in modules["Foundation"].findall(".//{*}basicData")
        if n.findtext("{*}name") == "RPRunsignedInteger16BE"
    )
    if (
        primitive.findtext("{*}endian") != "Big"
        or primitive.findtext("{*}size") != "16"
    ):
        raise ValueError("RPR unsigned 16-bit representation mismatch")
    print("Five handwritten fixed records and their primitive representations match.")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("annex_a", type=Path)
    parser.add_argument("--checkout", type=Path, default=Path("."))
    args = parser.parse_args()
    check(load_locked(args.annex_a, args.checkout))
