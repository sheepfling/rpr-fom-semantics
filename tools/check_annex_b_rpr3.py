"""Check RPR FOM 3.0 framing against the supplied SISO Annex B HLA 1.3 OMT."""

from __future__ import annotations

import re
from argparse import ArgumentParser
from dataclasses import dataclass
from hashlib import file_digest, sha256
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from rpr_fom.rpr3 import dynamic
from rpr_fom.rpr3.catalog_cabi import CatalogCAbi
from rpr_fom.rpr3.dynamic import Profile
from rpr_fom.rpr3.registry import children
from src.rpr_fom.rpr3._framing import (
    ANNEX_B_OMT_SHA256,
    ANNEX_B_SHA256,
    EXTENDED_LAYOUTS,
)


@dataclass(frozen=True, slots=True)
class Component:
    name: str
    datatype: str
    cardinality: str


@dataclass(frozen=True, slots=True)
class Arm:
    selectors: tuple[str, ...]
    datatype: str


@dataclass(slots=True)
class Signature:
    discriminant: str
    datatype: str
    arms: dict[str, Arm]


def components(omt: str) -> dict[str, list[Component]]:
    records: dict[str, list[Component]] = {}
    for match in re.finditer(
        r'(?ms)^    \(ComplexDataType \(Name "([^"]+)"[^\n]*\n(.*?)^    \)',
        omt,
    ):
        fields: list[Component] = []
        for field in re.finditer(
            r'(?ms)^        \(ComplexComponent \(FieldName "([^"]+)"\).*?^        \)',
            match[2],
        ):
            kind = re.search(r'\(DataType "([^"]+)"\)', field[0])
            count = re.search(r'\(Cardinality "([^"]+)"\)', field[0])
            if kind is None or count is None:
                raise ValueError(
                    f"{match[1]}.{field[1]}: could not resolve OMT component"
                )
            fields.append(Component(field[1], kind[1], count[1]))
        records[match[1]] = fields
    return records


def normative_variants() -> dict[str, Signature]:
    result: dict[str, Signature] = {}
    for name in EXTENDED_LAYOUTS:
        members = children("variant_record:" + name)
        (disc,) = [item for item in members if item.kind == "discriminant"]
        result[name] = Signature(
            disc.name,
            disc.datatype.split(":", 1)[1],
            {
                arm.name: Arm(
                    tuple(rule.rsplit(".", 1)[1] for rule in arm.selectors),
                    arm.datatype.split(":", 1)[1],
                )
                for arm in members
                if arm.kind == "variant_arm"
            },
        )
    return result


def informative_variants(xml: bytes) -> dict[str, Signature]:
    def text_fields(node: ET.Element) -> dict[str, str]:
        return {
            **{
                child.tag.rsplit("}", 1)[-1]: (child.text or "").strip()
                for child in node
            },
            **dict(node.attrib),
        }

    out: dict[str, Signature] = {}
    for node in ET.fromstring(xml).iter():
        if node.tag.rsplit("}", 1)[-1] != "variantRecordData":
            continue
        fields = text_fields(node)
        if fields.get("encoding") != "RPRextendedVariantRecord":
            continue
        arms = [text_fields(child) for child in node.findall("{*}alternative")]
        out[fields["name"]] = Signature(
            fields["discriminant"],
            fields["dataType"],
            {
                arm["name"]: Arm(
                    tuple(part.strip() for part in arm["enumerator"].split(",")),
                    arm["dataType"],
                )
                for arm in arms
            },
        )
    return out


def check_xml_profiles(bundle: ZipFile) -> None:
    normative = normative_variants()
    seen_2010 = informative_variants(bundle.read("RPR_FOM_v3.0_1516-2010.xml"))
    if seen_2010 != normative:
        raise ValueError(
            "the monolithic 1516-2010 custom variants diverge from Annex A"
        )
    seen_2000 = informative_variants(bundle.read("RPR_FOM_v3.0_1516-2000.xml"))
    placeholder = seen_2000["ModeSDownlinkAircraftParameterVariantStruct"].arms.pop(
        "None"
    )
    if (
        placeholder != Arm(("Not_Used_Invalid_Value_",), "RPRnoData")
        or seen_2000 != normative
    ):
        raise ValueError(
            "the 1516-2000 custom variants diverge beyond the known no-data placeholder"
        )


def check(archive: Path, *, library: Path | None = None) -> None:
    with archive.open("rb") as stream:
        if file_digest(stream, "sha256").hexdigest() != ANNEX_B_SHA256:
            raise ValueError("not the observed SISO-STD-001.1-2025 Annex B bundle")
    with ZipFile(archive) as bundle:
        omt = bundle.read("RPR_FOM_v3.0_1.3.omt")
        check_xml_profiles(bundle)
    if sha256(omt).hexdigest() != ANNEX_B_OMT_SHA256:
        raise ValueError("Annex B OMT content hash mismatch")
    records = components(omt.decode("utf-8-sig").replace("\r\n", "\n"))
    observed: dict[str, int] = {}
    for name, framing in EXTENDED_LAYOUTS.items():
        pad = framing.padding
        fields = records[name]
        # The OMT explicitly places the length second, *before* padding.
        if fields[1] != Component("AlternativeEncodedLength", "unsigned long", "1"):
            raise ValueError(
                f"{name}: length is not immediately after the discriminator"
            )
        padding = fields[2]
        found = int(padding.cardinality) if padding.name == "Padding" and padding.datatype == "octet" else 0
        if found != pad:
            raise ValueError(f"{name}: OMT prefix padding {found}, codec table {pad}")
        observed[name] = found

    # Verify two independent layouts: compute expected bytes from the OMT
    # component ordering and counts without using implementation layout data.
    # The semantic sample values are synthetic, not a vendor capture.
    profile = Profile.RPR_3_0
    narrow = "AttachedOrArticulatedPartParameterTypeVariantStruct"
    expected = (
        b"\x01"
        + (4).to_bytes(4, "big")
        + bytes(observed[narrow])
        + (6).to_bytes(4, "big")
    )
    key = f"variant_record:{narrow}"
    if dynamic.encode(key, (1, 6), profile=profile) != expected:
        raise ValueError("narrow discriminator layout mismatch")
    if dynamic.decode(key, expected, profile=profile) != (1, 6):
        raise ValueError("narrow discriminator decode mismatch")
    if library is not None:
        native = CatalogCAbi(library)
        if native.encode(key, (1, 6), profile=profile) != expected or native.decode(
            key, expected, profile=profile
        ) != (1, 6):
            raise ValueError("native narrow discriminator layout mismatch")
    else:
        native = None

    data_record = records["GridDataStruct"]
    if (
        data_record[1] != Component("Padding", "octet", "2")
        or data_record[-1].name != "PaddingTo32"
    ):
        raise ValueError("GridDataStruct enclosing padding did not match OMT")
    sibling = records["GridDataStructArray"][1]
    if sibling.datatype != "GridDataStruct" or sibling.cardinality != "0+":
        raise ValueError("could not establish the following array sibling")
    pad = observed["GridDataRepresentationVariantStruct"]

    def grid_record(octets: bytes) -> bytes:
        body = len(octets).to_bytes(4, "big") + octets
        # Sample type, OMT record pad, type-0 discriminator, length, OMT variant pad.
        return bytes(6) + len(body).to_bytes(4, "big") + bytes(pad) + body

    first, second = grid_record(b"ABC"), grid_record(b"DEFG")
    expected = (2).to_bytes(4, "big") + first + bytes(-len(first) % 4) + second
    key = "array:GridDataStructArray"
    value = ((0, (0, (tuple(b"ABC"),))), (0, (0, (tuple(b"DEFG"),))))
    if dynamic.encode(key, value, profile=profile) != expected:
        raise ValueError("nested variant framing or sibling offset mismatch")
    if dynamic.decode(key, expected, profile=profile) != value:
        raise ValueError("nested variant decode mismatch")
    if native is not None and (
        native.encode(key, value, profile=profile) != expected
        or native.decode(key, expected, profile=profile) != value
    ):
        raise ValueError("native nested variant layout mismatch")


def main() -> int:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("annex_b", type=Path)
    parser.add_argument(
        "--library", type=Path, help="also compare the built native C ABI"
    )
    args = parser.parse_args()
    check(args.annex_b, library=args.library)
    print(
        "Annex B: all 13 prefixes, a narrow-tag case, and a nested-sibling layout match."
    )
    print(
        "Annex A agrees with monolithic 1516-2010; the older 1516-2000 no-data arm was not imported."
    )
    print("This is a documentary cross-check, not a live vendor encoder capture.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
