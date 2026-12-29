"""Compare independently supplied RPR framing witnesses against the RPR 3.0 profile."""

from __future__ import annotations

import json
import sys
from argparse import ArgumentParser
from pathlib import Path
from typing import Final

from rpr_fom.rpr3 import dynamic, registry
from rpr_fom.rpr3.catalog_cabi import CatalogCAbi
from rpr_fom.rpr3.dynamic import Profile, Value, supported_keys

_PROFILE: Final = Profile.RPR_3_0
REQUIRED: Final = frozenset({"narrow-known-selector", "extended-before-sibling"})


type JsonValue = (
    None | bool | float | int | str | list[JsonValue] | dict[str, JsonValue]
)


def semantic(obj: JsonValue) -> Value:
    if isinstance(obj, list):
        return tuple(semantic(value) for value in obj)
    if isinstance(obj, dict) and obj.keys() == {"opaque_hex"}:
        wire = obj["opaque_hex"]
        if isinstance(wire, str):
            return bytes.fromhex(wire)
    if type(obj) is int or type(obj) is float:
        return obj
    raise ValueError(
        "expected numeric values, ordered arrays, or {'opaque_hex': '...'}"
    )


def cases_for(
    key: str, value: Value, *, has_later_sibling: bool = False
) -> set[str]:
    found: set[str] = set()
    if not isinstance(value, tuple):
        return found
    datatype = registry.datatype(key)
    if disc := datatype.discriminant:
        tag = value[0]
        if not isinstance(tag, int):
            raise ValueError(f"{key}: expected integer selector")
        branch = datatype.alternatives.get(tag)
        if branch is None:
            return found
        if datatype.entry.encoding == "RPRextendedVariantRecord":
            size = registry.datatype(disc.datatype).wire_size
            if size is not None and size < 4:
                found.add("narrow-known-selector")
            if has_later_sibling:
                found.add("extended-before-sibling")
        return found | cases_for(
            branch.datatype, value[1], has_later_sibling=has_later_sibling
        )
    element = datatype.element
    fields = datatype.fields
    for i, child in enumerate(value):
        target = element.key if element else fields[i].datatype
        found |= cases_for(
            target, child, has_later_sibling=has_later_sibling or i + 1 < len(value)
        )
    return found


def verify(path: Path, *, library: Path | None = None) -> set[str]:
    bundle = json.loads(path.read_text(encoding="utf-8"))
    if bundle.get("schema") != "rpr-wire-witness-v1" or not bundle.get("vectors"):
        raise ValueError("expected a nonempty rpr-wire-witness-v1 bundle")
    native = CatalogCAbi(library) if library is not None else None
    seen: set[str] = set()
    coverage: set[str] = set()
    extended = set(supported_keys(_PROFILE)) - set(
        supported_keys(Profile.STRICT_HLA)
    )
    for row in bundle["vectors"]:
        name, key, source = row["id"], row["key"], row["source"]
        if not all(isinstance(x, str) and x.strip() for x in (name, key, source)):
            raise ValueError("each vector needs id, key, and source")
        if name in seen:
            raise ValueError(f"duplicate witness id: {name}")
        seen.add(name)
        if key not in extended:
            raise ValueError(f"{name}: not an RPR-profile datatype")
        value = semantic(row["expected"])
        wire = bytes.fromhex(row["wire_hex"])
        if dynamic.decode(key, wire, profile=_PROFILE) != value:
            raise ValueError(f"{name}: supplied semantics do not match Python decode")
        if dynamic.encode(key, value, profile=_PROFILE) != wire:
            raise ValueError(f"{name}: Python encoded bytes do not match the witness")
        if native is not None:
            if native.decode(key, wire, profile=_PROFILE) != value:
                raise ValueError(
                    f"{name}: supplied semantics do not match native decode"
                )
            if native.encode(key, value, profile=_PROFILE) != wire:
                raise ValueError(
                    f"{name}: native encoded bytes do not match the witness"
                )
        coverage.update(cases_for(key, value))
    return coverage


def main() -> int:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument(
        "--library", type=Path, help="also compare the built native C ABI"
    )
    args = parser.parse_args()
    try:
        coverage = verify(args.bundle, library=args.library)
    except (ValueError, KeyError, TypeError, OSError) as exc:
        print(f"Witness mismatch: {exc}", file=sys.stderr)
        return 1
    if missing := REQUIRED - coverage:
        print(f"Byte comparison passed; still missing: {', '.join(sorted(missing))}")
        return 2
    print(
        "Both framing cases match the supplied bytes. Source provenance is not verified by this tool."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
