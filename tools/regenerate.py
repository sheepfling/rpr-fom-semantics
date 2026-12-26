"""Regenerate C++ and Python from a locked Annex A ZIP or flat XML directory."""

from __future__ import annotations

import json
import os
import sys
from argparse import ArgumentParser
from collections.abc import Mapping
from pathlib import Path
from tempfile import NamedTemporaryFile
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile

from src.rpr_fom.rpr3._layouts import scalar_formats

from . import (
    audit_coverage,
    check_annex,
    generate_catalog,
    generate_catalog_cabi,
    generate_dynamic,
    generate_enums,
    generate_projection,
    generate_record_semantics,
    generate_records,
    generate_registry,
    generate_scalar_arrays,
    generate_scalars,
    generate_static_records,
)
from .annex_source import (
    Annex,
    check_staging_destinations,
    load,
    module_roots,
    pinned_manifest,
    require_staging_root,
)


def render(
    source: Annex,
    *,
    include_record_semantics: bool = False,
    include_enum_semantics: bool = False,
) -> dict[str, str | bytes]:
    check_annex.check(source)
    registry = generate_registry.load(source)
    entries = generate_catalog.rows(registry)
    formats = scalar_formats(module_roots(source), registry)
    notes = generate_record_semantics.read(source) if include_record_semantics else {}
    return (
        generate_catalog.artifacts(entries)
        | generate_records.outputs_for(source, notes=notes)
        | {f"docs/{name}": text for name, text in audit_coverage.audit(source).items()}
        | generate_registry.artifacts(registry)
        | generate_scalars.artifacts(registry, formats)
        | generate_enums.artifacts(
            registry,
            formats,
            notes=generate_enums.source_notes(source)
            if include_enum_semantics
            else None,
        )
        | generate_scalar_arrays.artifacts(registry, formats)
        | generate_static_records.artifacts(registry, formats, notes=notes)
        | generate_catalog_cabi.artifacts(registry)
        | generate_dynamic.artifacts(registry, formats)
        | generate_projection.artifacts(generate_projection.project(source))
        | (
            generate_record_semantics.artifacts(notes)
            if include_record_semantics
            else {}
        )
        | {
            "docs/annex-source.json": json.dumps(source.manifest(), indent=2) + "\n",
        }
    )


def write(outputs: Mapping[str, str | bytes], root: Path, *, check: bool) -> None:
    root = root.resolve()
    differing: list[str] = []
    destinations: dict[Path, bytes] = {}
    for key, text in outputs.items():
        destination = root / key
        if not destination.resolve().is_relative_to(root):
            raise ValueError(f"generated path escapes output root: {key}")
        data = text if isinstance(text, bytes) else text.encode("utf-8")
        if not generate_projection.matches(destination, data):
            destinations[destination] = data
            differing.append(key)
    if check and differing:
        raise ValueError(
            "generated files missing or stale:\n  " + "\n  ".join(differing)
        )
    if check:
        return
    # Finish every generator before writing. Replace individual files atomically.
    for destination, data in destinations.items():
        destination.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=destination.parent, delete=False) as stream:
            path = Path(stream.name)
            try:
                stream.write(data)
                stream.close()
                path.chmod(0o644)
                os.replace(path, destination)
            finally:
                path.unlink(missing_ok=True)


def main() -> int:
    parser = ArgumentParser(description=__doc__)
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
        "--include-record-semantics",
        action="store_true",
        help="add Annex A record prose to locally staged code",
    )
    parser.add_argument(
        "--include-enum-semantics",
        action="store_true",
        help="add Annex A enumeration prose to locally staged code",
    )
    parser.add_argument(
        "--checkout",
        type=Path,
        default=Path("."),
        help="source checkout containing the content lock",
    )
    parser.add_argument(
        "--output-root", type=Path, help="destination; defaults to checkout"
    )
    args = parser.parse_args()
    checkout = args.checkout.resolve()
    output_root = (args.output_root or checkout).resolve()
    staging = (
        args.include_record_semantics or args.include_enum_semantics or args.candidate
    )
    if staging:
        try:
            require_staging_root(output_root, checkout)
        except ValueError as exc:
            parser.error(str(exc))
    try:
        source = load(args.source)
        old = pinned_manifest(checkout)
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
        if staging:
            check_staging_destinations(outputs, output_root, checkout)
        write(outputs, output_root, check=args.check)
    except (ValueError, OSError, KeyError, BadZipFile, ParseError) as exc:
        print(f"regeneration failed: {exc}", file=sys.stderr)
        return 1
    print(
        f"{'Verified' if args.check else 'Regenerated'} {len(outputs)} files from {len(source.payloads)} XML modules."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
