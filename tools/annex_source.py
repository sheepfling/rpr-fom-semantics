"""Shared Annex A input and content lock; no extraction or publishing."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from types import MappingProxyType
from typing import TypedDict
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
LOCK = ROOT / "docs" / "annex-source.json"
MAX_MODULE_BYTES = 16 * 1024 * 1024
MAX_TOTAL_BYTES = 64 * 1024 * 1024
NAME = re.compile(r"[A-Za-z0-9_.-]+\.xml\Z")


class Manifest(TypedDict):
    format: int
    modules_sha256: str
    modules: dict[str, str]


@dataclass(frozen=True)
class Annex:
    payloads: Mapping[str, bytes]

    def namelist(self) -> list[str]:
        return sorted(self.payloads)

    def read(self, name: str) -> bytes:
        return self.payloads[name]

    def family(self, name: str) -> bytes:
        candidates = [
            item for item in self.namelist() if item.startswith(f"RPR-{name}_")
        ]
        if len(candidates) != 1:
            raise ValueError(
                f"expected exactly one RPR-{name} edition, got {candidates}"
            )
        return self.read(candidates[0])

    def manifest(self) -> Manifest:
        modules = {
            name: hashlib.sha256(self.read(name)).hexdigest()
            for name in self.namelist()
        }
        canonical = json.dumps(modules, sort_keys=True, separators=(",", ":"))
        return {
            "format": 1,
            "modules_sha256": hashlib.sha256(canonical.encode("ascii")).hexdigest(),
            "modules": modules,
        }


def load(source: Path) -> Annex:
    data: dict[str, bytes] = {}
    total = 0

    def add(name: str, size: int, read: Callable[[], bytes]) -> None:
        nonlocal total
        if not NAME.fullmatch(name) or name in data:
            raise ValueError(f"invalid or duplicate XML module filename: {name}")
        if not 0 < size <= MAX_MODULE_BYTES or total + size > MAX_TOTAL_BYTES:
            raise ValueError(f"XML source exceeds size limits: {name}")
        raw = read()
        if len(raw) != size:
            raise ValueError(f"XML size changed while reading: {name}")
        content = raw.decode("utf-8-sig")
        if re.search(r"<!\s*(?:doctype|entity)\b", content, re.IGNORECASE):
            raise ValueError(
                f"DOCTYPE and entity declarations are not supported: {name}"
            )
        data[name] = raw
        total += size

    if source.is_dir():
        for item in sorted(source.glob("*.xml")):
            if item.is_symlink() or not item.is_file():
                raise ValueError(f"expected regular XML file: {item.name}")
            add(item.name, item.stat().st_size, item.read_bytes)
    else:
        with ZipFile(source) as archive:
            for member in archive.infolist():
                if member.is_dir() or not member.filename.endswith(".xml"):
                    continue
                path = PurePosixPath(member.filename)
                if path.is_absolute() or ".." in path.parts or "\\" in member.filename:
                    raise ValueError(f"unsafe XML path: {member.filename}")
                add(
                    path.name,
                    member.file_size,
                    lambda member=member: archive.read(member),
                )
    if not data:
        raise ValueError("no XML modules found (directory input must be flat)")
    return Annex(MappingProxyType(data))


def opened(source: Annex | Path) -> Annex:
    if isinstance(source, Annex):
        return source
    annex = load(source)
    if annex.manifest() != pinned_manifest():
        raise ValueError(
            "input XML differs from the content lock; use regenerate.py --candidate "
            "--output-root /path/to/staging to inspect an update"
        )
    return annex


def pinned_manifest() -> Manifest:
    return json.loads(LOCK.read_text(encoding="utf-8"))
