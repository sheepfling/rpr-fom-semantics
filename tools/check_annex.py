"""Check the source fingerprints and field layout of the selected records."""

import argparse
import hashlib
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile

SHA256 = "dd93536035e254d90e6838ae7084479dbeebb0488c52d3eee681a1c162b8fbc8"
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


def check(annex: Path) -> None:
    if hashlib.sha256(annex.read_bytes()).hexdigest() != SHA256:
        raise ValueError("input ZIP does not match the inspected Annex A bytes")
    with ZipFile(annex) as zf:
        modules = {
            name: ElementTree.fromstring(zf.read(f"RPR-{name}_v3.0.xml"))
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
    print(f"Annex A {SHA256}: five fixed records and primitive representations match")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("annex_a", type=Path)
    check(parser.parse_args().annex_a)
