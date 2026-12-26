"""Decode RPR bytes and optionally label their entity classification."""

from typing import Final, NamedTuple

from siso_ref010 import EntityType as Ref010EntityType
from siso_ref010 import SisoRef010API

from rpr_fom.rpr3 import EntityType

# RPR FOM 3.0's enumerated datatypes were based on REF-010 edition 35.
RPR3_REFERENCE_EDITION: Final = 35
CESSNA_172_WIRE: Final = bytes.fromhex("01 02 00 e1 28 01 00 00")


class LabeledEntityType(NamedTuple):
    value: EntityType
    code: str
    status: str
    label: str | None


def inspect_entity_type(wire: bytes, catalog: SisoRef010API) -> LabeledEntityType:
    value = EntityType.decode(wire)
    # Keep the mapping between the two public models explicit. In particular,
    # REF-010 calls the numeric RPR country_code field country.
    classification = Ref010EntityType(
        kind=int(value.kind),
        domain=int(value.domain),
        country=int(value.country_code),
        category=int(value.category),
        subcategory=int(value.subcategory),
        specific=int(value.specific),
        extra=int(value.extra),
    )
    result = catalog.resolve_entity(classification)
    status = result.status.value
    # Do not present a partial or ambiguous ancestor match as the requested
    # entity. A zero-filled suffix may be unspecified without losing the label.
    label = (
        result.matched_path[-1].description
        if status in {"exact", "unspecified"} and result.matched_path
        else None
    )
    return LabeledEntityType(value, str(classification), status, label)


def main() -> None:
    catalog = SisoRef010API.bundled(RPR3_REFERENCE_EDITION)
    result = inspect_entity_type(CESSNA_172_WIRE, catalog)
    print(f"{result.code}: {result.label or 'no unique label'} ({result.status})")


if __name__ == "__main__":
    main()
