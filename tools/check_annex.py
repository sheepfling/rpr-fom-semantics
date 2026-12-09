"""Check the source fingerprints and field layout of the selected records."""

import argparse
from pathlib import Path
from xml.etree import ElementTree

from .annex_source import Annex, load_locked

RECORDS = {
    "FederateIdentifierStruct": (
        ("SiteID", "UnsignedInteger16"),
        ("ApplicationID", "UnsignedInteger16"),
    ),
    "EntityIdentifierStruct": (
        ("FederateIdentifier", "FederateIdentifierStruct"),
        ("EntityNumber", "UnsignedInteger16"),
    ),
    "EntityTypeStruct": (
        ("EntityKind", "UnsignedInteger8"),
        ("Domain", "UnsignedInteger8"),
        ("CountryCode", "CountryEnum16"),
        ("Category", "UnsignedInteger8"),
        ("Subcategory", "UnsignedInteger8"),
        ("Specific", "UnsignedInteger8"),
        ("Extra", "UnsignedInteger8"),
    ),
    "OrientationStruct": tuple(
        (axis, "AngleRadianFloat32") for axis in ("Psi", "Theta", "Phi")
    ),
    "LocationStruct": tuple((axis, "MeterFloat64") for axis in "XYZ"),
}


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
            (field.findtext("{*}name"), field.findtext("{*}dataType"))
            for field in record.findall("{*}field")
        )
        if record.findtext("{*}encoding") != "HLAfixedRecord" or actual != expected:
            raise ValueError(f"record mismatch: {name}")
    for module, tag, name, representation in (
        ("Base", "simpleData", "UnsignedInteger16", "RPRunsignedInteger16BE"),
        ("Base", "simpleData", "UnsignedInteger8", "RPRunsignedInteger8BE"),
        ("Base", "simpleData", "MeterFloat64", "HLAfloat64BE"),
        ("Base", "simpleData", "AngleRadianFloat32", "HLAfloat32BE"),
        ("Enumerations", "enumeratedData", "CountryEnum16", "RPRunsignedInteger16BE"),
    ):
        typename = next(
            (
                n
                for n in modules[module].findall(f".//{{*}}{tag}")
                if n.findtext("{*}name") == name
            ),
            None,
        )
        if typename is None or typename.findtext("{*}representation") != representation:
            raise ValueError(f"representation mismatch: {name}")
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
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("annex_a", type=Path)
    parser.add_argument("--checkout", type=Path, default=Path("."))
    args = parser.parse_args()
    check(load_locked(args.annex_a, args.checkout))
