"""Generate exact Annex A declaration metadata, not codecs or RTI behavior."""

from __future__ import annotations

import json
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path

from src.rpr_fom.rpr3._declarations import Entry, parse

from .annex_source import Annex, load_locked, module_roots
from .generate_catalog import CODECS


def _columns(entry: Entry) -> tuple[str, ...]:
    return (
        entry.key,
        entry.name,
        ",".join(entry.modules),
        entry.owner,
        entry.datatype,
        ",".join(entry.selectors),
        entry.literal,
        entry.encoding,
        entry.cardinality,
        entry.codec,
        str(entry.ordinal),
    )


def load(annex: Annex) -> list[Entry]:
    entries = parse(module_roots(annex), CODECS)
    for entry in entries:
        if any(ch in value for value in _columns(entry) for ch in "\t\r\n\x00"):
            raise ValueError(f"unsafe registry column: {entry.key}")
    return entries


def artifacts(entries: list[Entry]) -> dict[str, str]:
    counts = Counter(entry.key.split(":", 1)[0] for entry in entries)
    return {
        "include/rpr3/registry_data.inc": "".join(
            "    {"
            + ", ".join(
                json.dumps(c, ensure_ascii=False) + "sv" for c in _columns(entry)[:-1]
            )
            + f", {entry.ordinal}"
            + "},\n"
            for entry in entries
        ),
        "include/rpr3/registry_children.inc": "".join(
            f"    {index},\n"
            for index in sorted(
                (i for i, entry in enumerate(entries) if entry.owner),
                key=lambda i: (entries[i].owner, entries[i].ordinal, entries[i].key),
            )
        ),
        "docs/registry-counts.csv": "kind,entries\n"
        + "".join(f"{kind},{count}\n" for kind, count in sorted(counts.items())),
    }


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--checkout", type=Path, default=Path("."))
    args = parser.parse_args()
    root = args.checkout.resolve()
    entries = load(load_locked(args.archive, args.checkout))
    for name, content in artifacts(entries).items():
        path = root / name
        data = content.encode("utf-8")
        if args.check:
            if path.read_bytes() != data:
                raise ValueError(f"generated registry differs: {name}")
        else:
            path.write_bytes(data)
    print(f"{len(entries)} registry entries; all symbolic references resolved")


if __name__ == "__main__":
    main()
