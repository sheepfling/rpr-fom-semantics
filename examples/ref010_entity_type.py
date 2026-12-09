"""Decode RPR bytes and optionally label their entity classification."""

from typing import NamedTuple

from rpr3 import EntityType
from siso_ref010 import SisoRef010API

# RPR FOM 3.0's enumerated datatypes were based on REF-010 edition 35.
RPR3_REFERENCE_EDITION = 35
CESSNA_172_WIRE = bytes.fromhex("01 02 00 e1 28 01 00 00")


class LabeledEntityType(NamedTuple):
    value: EntityType
    code: str
    status: str
    label: str | None


def inspect_entity_type(wire: bytes, catalog: SisoRef010API) -> LabeledEntityType:
    value = EntityType.decode(wire)
    # RPR exposes a typed country enum where known. The lookup takes its
    # numeric code, not its Python enum name.
    fields = (
        value.kind,
        value.domain,
        int(value.country_code),
        value.category,
        value.subcategory,
        value.specific,
        value.extra,
    )
    code = ".".join(map(str, fields))
    result = catalog.resolve_entity(code)
    status = result.status.value
    # Do not present a partial or ambiguous ancestor match as the requested
    # entity. A zero-filled suffix may be unspecified without losing the label.
    label = (
        result.matched_path[-1].description
        if status in {"exact", "unspecified"} and result.matched_path
        else None
    )
    return LabeledEntityType(value, code, status, label)


def main() -> None:
    catalog = SisoRef010API.bundled(RPR3_REFERENCE_EDITION)
    result = inspect_entity_type(CESSNA_172_WIRE, catalog)
    print(f"{result.code}: {result.label or 'no unique label'} ({result.status})")


if __name__ == "__main__":
    main()
