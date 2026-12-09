"""Regenerate C++ and Python from a locked Annex A ZIP or flat XML directory."""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from collections.abc import Mapping
from pathlib import Path
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile

import audit_coverage
import check_annex
import generate_catalog
import generate_catalog_cabi
import generate_dynamic
import generate_enums
import generate_projection
import generate_record_semantics
import generate_records
import generate_registry
import generate_scalar_arrays
import generate_scalars
import generate_static_records
from annex_source import ROOT, Annex, load, pinned_manifest


def render(source: Annex, *, include_record_semantics: bool = False, include_enum_semantics: bool = False) -> dict[str, str]:
    check_annex.check(source)
    entries, _ = generate_catalog.rows(source)
    registry = generate_registry.load(source)
    scalars = generate_scalars.artifacts(source, registry)
    notes = generate_record_semantics.read(source) if include_record_semantics else {}
    return (
        generate_catalog.artifacts(entries)
        | generate_records.outputs_for(source, notes=notes)
        | {f"docs/{name}": text for name, text in audit_coverage.audit(source).items()}
        | generate_registry.artifacts(registry)
        | scalars
        | generate_enums.artifacts(
            registry, scalars["src/rpr3/scalars.tsv"],
            notes=generate_enums.source_notes(source) if include_enum_semantics else None,
        )
        | generate_scalar_arrays.artifacts(
            registry, scalars["src/rpr3/scalars.tsv"]
        )
        | generate_static_records.artifacts(
            registry, scalars["src/rpr3/scalars.tsv"], notes=notes
        )
        | generate_catalog_cabi.artifacts(registry)
        | generate_dynamic.artifacts(
            registry, scalars["src/rpr3/scalars.tsv"]
        )
        | generate_projection.artifacts(generate_projection.project(source))
        | (generate_record_semantics.artifacts(notes) if include_record_semantics else {})
        | {
            "docs/annex-source.json": json.dumps(source.manifest(), indent=2) + "\n",
        }
    )


def write(outputs: Mapping[str, str], root: Path, *, check: bool) -> None:
    root = root.resolve()
    differing = []
    destinations = []
    for key, text in outputs.items():
        destination = root / key
        if not destination.resolve().is_relative_to(root):
            raise ValueError(f"generated path escapes output root: {key}")
        data = text.encode("utf-8")
        unchanged = destination.is_file() and destination.read_bytes() == data
        if not unchanged:
            destinations.append((destination, data))
            differing.append(key)
    if check and differing:
        raise ValueError(
            "generated files missing or stale:\n  " + "\n  ".join(differing)
        )
    if check:
        return
    # Finish every generator before writing. Replace individual files atomically.
    for destination, data in destinations:
        destination.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            dir=destination.parent, delete=False
        ) as stream:
            path = Path(stream.name)
            try:
                stream.write(data)
                stream.close()
                path.chmod(0o644)
                os.replace(path, destination)
            finally:
                path.unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "source", type=Path, help="Annex A ZIP or extracted XML directory"
    )
    parser.add_argument(
        "--check", action="store_true", help="verify without modifying files"
    )
    parser.add_argument(
        "--candidate",
        action="store_true",
        help="stage changed XML without altering the lock",
    )
    parser.add_argument(
        "--include-record-semantics", action="store_true",
        help="add Annex A record prose to locally staged code",
    )
    parser.add_argument(
        "--include-enum-semantics", action="store_true",
        help="add Annex A enumeration prose to locally staged code",
    )
    parser.add_argument("--output-root", type=Path, default=ROOT)
    args = parser.parse_args()
    if args.include_record_semantics and args.output_root.resolve().is_relative_to(ROOT):
        parser.error("--include-record-semantics requires --output-root outside this checkout")
    if args.include_enum_semantics and args.output_root.resolve().is_relative_to(ROOT):
        parser.error("--include-enum-semantics requires --output-root outside this checkout")
    if args.candidate and args.output_root.resolve().is_relative_to(ROOT):
        parser.error("--candidate requires --output-root outside this checkout")
    try:
        source = load(args.source)
        old = pinned_manifest()
        current = source.manifest()
        if not args.candidate and old != current:
            raise ValueError(
                "XML differs from the pin; use --candidate --output-root /path/to/staging"
            )
        if args.candidate:
            previous = old["modules"]
            proposed = current["modules"]
            for name in sorted(previous.keys() | proposed.keys()):
                if previous.get(name) != proposed.get(name):
                    status = (
                        "added"
                        if name not in previous
                        else "removed"
                        if name not in proposed
                        else "changed"
                    )
                    print(f"{status}: {name}")
            print(f"Candidate content SHA-256: {current['modules_sha256']}")
        outputs = render(
            source,
            include_record_semantics=args.include_record_semantics,
            include_enum_semantics=args.include_enum_semantics,
        )
        write(outputs, args.output_root, check=args.check)
    except (ValueError, OSError, KeyError, BadZipFile, ParseError) as exc:
        print(f"regeneration failed: {exc}", file=sys.stderr)
        return 1
    print(
        f"{'Verified' if args.check else 'Regenerated'} {len(outputs)} files from {len(source.payloads)} XML modules."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
