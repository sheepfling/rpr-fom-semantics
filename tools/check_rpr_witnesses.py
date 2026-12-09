"""Compare independently supplied RPR framing witnesses against the opt-in profile."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import cast

from rpr3_semantics import dynamic
from rpr3_semantics.catalog_cabi import CatalogCAbi

PROFILE = dynamic.Profile.RPR_ALIGNED_U32
REQUIRED = frozenset({"narrow-known-selector", "extended-before-sibling"})


def semantic(obj: object) -> dynamic.Value:
    if isinstance(obj, list):
        return tuple(semantic(value) for value in obj)
    if isinstance(obj, dict) and obj.keys() == {"opaque_hex"}:
        wire = obj["opaque_hex"]
        if isinstance(wire, str):
            return bytes.fromhex(wire)
    if type(obj) in {int, float}:
        return cast(int | float, obj)
    raise ValueError(
        "expected numeric values, ordered arrays, or {'opaque_hex': '...'}"
    )


def cases_for(
    key: str, value: dynamic.Value, *, has_later_sibling: bool = False
) -> set[str]:
    shape = dynamic._layouts()[key]
    found: set[str] = set()
    if not isinstance(value, tuple):
        return found
    if shape.kind in {"variant", "extended"}:
        branch = dynamic._alt(shape, value[0])
        if branch is None:
            return found
        disc = dynamic._layouts()[shape.edges[0][0]].scalar
        if shape.kind == "extended":
            if disc is not None and disc.size < 4:
                found.add("narrow-known-selector")
            if has_later_sibling:
                found.add("extended-before-sibling")
        return found | cases_for(branch, value[1], has_later_sibling=has_later_sibling)
    for i, child in enumerate(value):
        target = shape.edges[i if shape.kind == "record" else 0][0]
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
    for row in bundle["vectors"]:
        name, key, source = row["id"], row["key"], row["source"]
        if not all(isinstance(x, str) and x.strip() for x in (name, key, source)):
            raise ValueError("each vector needs id, key, and source")
        if name in seen:
            raise ValueError(f"duplicate witness id: {name}")
        seen.add(name)
        if dynamic._supported(
            key, dynamic.Profile.STRICT_HLA
        ) or not dynamic._supported(key, PROFILE):
            raise ValueError(f"{name}: not an RPR-profile datatype")
        value = semantic(row["expected"])
        wire = bytes.fromhex(row["wire_hex"])
        if dynamic.decode(key, wire, profile=PROFILE) != value:
            raise ValueError(f"{name}: supplied semantics do not match Python decode")
        if dynamic.encode(key, value, profile=PROFILE) != wire:
            raise ValueError(f"{name}: Python encoded bytes do not match the witness")
        if native is not None:
            if native.decode(key, wire, profile=PROFILE) != value:
                raise ValueError(
                    f"{name}: supplied semantics do not match native decode"
                )
            if native.encode(key, value, profile=PROFILE) != wire:
                raise ValueError(
                    f"{name}: native encoded bytes do not match the witness"
                )
        coverage.update(cases_for(key, value))
    return coverage


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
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
