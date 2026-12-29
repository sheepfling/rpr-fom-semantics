"""Encode two Aircraft attributes and read back the entity identifier."""

from rpr_fom.rpr3 import EntityIdentifier
from rpr_fom.rpr3.registry import object_class


def main() -> None:
    aircraft = object_class("Aircraft")
    # Each attribute has its own wire value, even in a single update.
    parts = aircraft.encode_attributes(
        {
            "EntityIdentifier": {
                "FederateIdentifier": {"SiteID": 1, "ApplicationID": 2},
                "EntityNumber": 3,
            },
            "ForceIdentifier": 1,
        }
    )
    for name, data in parts.items():
        print(f"{name} = {data.hex()}")

    wire = parts["EntityIdentifier"]
    identity = EntityIdentifier.decode(wire)
    print(f"Entity number = {identity.entity_number}")
    assert identity.encode() == wire

    # With only a member name, use the catalog to recover the XML field names.
    codec = aircraft.attribute("EntityIdentifier")
    print(codec.decode_named(wire))


if __name__ == "__main__":
    main()
