"""Project the pinned Annex A into a compact, ordered declaration tree."""

from __future__ import annotations

import json
from argparse import ArgumentParser
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Final, NamedTuple
from xml.etree import ElementTree as ET

from .annex_source import (
    Annex,
    check_staging_destinations,
    load_locked,
    require_staging_root,
)
from .generate_catalog import KINDS
from .generate_registry import load as registry_entries

# Preserve the location and presence of these elements, but don't redistribute
# prose, contact details, or embedded media in the generated package.
_OMIT_TEXT: Final = frozenset(
    {
        "applicationDomain",
        "description",
        "glyph",
        "other",
        "pocEmail",
        "pocName",
        "pocOrg",
        "purpose",
        "semantics",
    }
)

_ABSENT: Final = 0
_PRESENT: Final = 1
_WITHHELD: Final = 2


def local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


# The field order of these rows is shared by the TSV and C++ writers.
class NodeRow(NamedTuple):
    tag: int
    parent: int
    first_child: int
    child_count: int
    first_attribute: int
    attribute_count: int
    text: int
    state: int


class AttributeRow(NamedTuple):
    name: int
    value: int


class ModuleRow(NamedTuple):
    name: int
    root: int


class BindingRow(NamedTuple):
    key: int
    node: int


@dataclass(frozen=True, slots=True)
class PendingNode:
    element: ET.Element
    parent: int
    owner: str


@dataclass(frozen=True)
class Projection:
    strings: list[str]
    nodes: list[NodeRow]
    attributes: list[AttributeRow]
    modules: list[ModuleRow]
    withheld: Counter[str]
    bindings: list[BindingRow]


def declaration_key(element: ET.Element, parent_key: str) -> str:
    tag = local(element.tag)
    name = element.findtext("{*}name", "").strip()
    owner = parent_key.partition(":")[2]
    if tag in KINDS:
        return f"{KINDS[tag]}:{name}"
    if tag in {"objectClass", "interactionClass"}:
        kind = "object_class" if tag == "objectClass" else "interaction_class"
        return (
            f"{kind}:{owner}.{name}"
            if parent_key.startswith(kind + ":")
            else f"{kind}:{name}"
        )
    if tag in {"field", "attribute", "parameter", "alternative"} or (
        tag == "enumerator" and name
    ):
        kind = "variant_arm" if tag == "alternative" else tag
        return f"{kind}:{owner}.{name}"
    if tag == "discriminant":
        return f"discriminant:{owner}.{(element.text or '').strip()}"
    return ""


def project(source: Annex, *, include_source_values: bool = False) -> Projection:
    archive = source
    strings = [""]
    pool = {"": 0}
    withheld: Counter[str] = Counter()

    def intern(raw: str) -> int:
        if any(ord(ch) < 32 and ch not in "\t\r\n" for ch in raw):
            raise ValueError("unsupported control character in XML")
        if raw not in pool:
            pool[raw] = len(strings)
            strings.append(raw)
        return pool[raw]

    nodes: list[NodeRow] = []
    attrs: list[AttributeRow] = []
    modules: list[ModuleRow] = []
    bindings: dict[str, list[int]] = {}
    # IDs are one-based, with zero reserved for no parent/first child.
    nodes.append(NodeRow(0, 0, 0, 0, 0, 0, 0, 0))
    for filename in sorted(archive.namelist()):
        root = ET.fromstring(archive.read(filename))
        module = len(nodes)
        modules.append(ModuleRow(intern(Path(filename).stem), module))
        queue = [PendingNode(root, 0, "")]
        cursor = 0
        while cursor != len(queue):
            pending = queue[cursor]
            element, parent = pending.element, pending.parent
            cursor += 1
            node_id = len(nodes)
            first_child = module + len(queue) if len(element) else 0
            key = (
                declaration_key(element, pending.owner)
                if parent
                else f"module:{Path(filename).stem}"
            )
            if key:
                bindings.setdefault(key, []).append(node_id)
            queue.extend(PendingNode(child, node_id, key) for child in element)
            if element.tail and element.tail.strip():
                raise ValueError(
                    f"unexpected non-whitespace mixed content: {element.tag}"
                )
            value = element.text or ""
            state = _PRESENT if value.strip() else _ABSENT
            if (
                state == _PRESENT
                and not include_source_values
                and local(element.tag) in _OMIT_TEXT
            ):
                withheld[local(element.tag)] += 1
                state = _WITHHELD
            attr_start = len(attrs)
            attrs.extend(AttributeRow(intern(k), intern(v)) for k, v in element.attrib.items())
            nodes.append(
                NodeRow(
                    intern(element.tag),
                    parent,
                    first_child,
                    len(element),
                    attr_start,
                    len(element.attrib),
                    intern(value) if state == _PRESENT else 0,
                    state,
                )
            )
    wanted = {
        entry.key
        for entry in registry_entries(archive)
        if not entry.key.startswith("external_type:")
    }
    actual = bindings.keys()
    if wanted != actual:
        raise ValueError(
            f"binding mismatch: missing={sorted(wanted - actual)}, extra={sorted(actual - wanted)}"
        )
    references = [BindingRow(intern(key), node) for key in sorted(bindings) for node in bindings[key]]
    return Projection(strings, nodes, attrs, modules, withheld, references)


def artifacts(p: Projection) -> dict[str, str]:
    result = {
        "strings": enumerate(p.strings),
        "nodes": p.nodes,
        "attributes": p.attributes,
        "modules": p.modules,
        "bindings": p.bindings,
    }
    path = "src/rpr_fom/rpr3/_data"
    out = {
        f"{path}/projection_{key}.tsv": "".join(
            "\t".join(
                json.dumps(value, ensure_ascii=False)
                if isinstance(value, str)
                else str(value)
                for value in row
            )
            + "\n"
            for row in rows
        )
        for key, rows in result.items()
    }
    out["include/rpr3/projection_strings.inc"] = "".join(
        f"    {json.dumps(s, ensure_ascii=False)}sv,\n" for s in p.strings
    )
    for key in ("nodes", "attributes", "modules", "bindings"):
        states = ("TextState::absent", "TextState::present", "TextState::withheld")
        rows = (
            ((*row[:-1], states[row.state]) for row in p.nodes)
            if key == "nodes"
            else result[key]
        )
        out[f"include/rpr3/projection_{key}.inc"] = "".join(
            "    {" + ", ".join(map(str, row)) + "},\n" for row in rows
        )
    out["docs/projection-counts.csv"] = (
        "item,count\n"
        f"modules,{len(p.modules)}\nelements,{len(p.nodes) - 1}\n"
        f"attributes,{len(p.attributes)}\nbindings,{len(p.bindings)}\nwithheld_nonempty_values,{sum(p.withheld.values())}\n"
        + "".join(
            f"withheld:{tag},{count}\n" for tag, count in sorted(p.withheld.items())
        )
    )
    return out


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--check", action="store_true")
    parser.add_argument(
        "--output-root", type=Path
    )
    parser.add_argument(
        "--include-source-values",
        action="store_true",
        help="retain prose, contact fields, and media in an explicit local output directory",
    )
    parser.add_argument("--checkout", type=Path, default=Path("."))
    args = parser.parse_args()
    root = args.checkout.resolve()
    output_root = (args.output_root or root).resolve()
    if args.include_source_values:
        try:
            require_staging_root(output_root, root)
        except ValueError as exc:
            parser.error(str(exc))
    source = load_locked(args.archive, root)
    result = project(source, include_source_values=args.include_source_values)
    outputs = artifacts(result)
    if args.include_source_values:
        for reader in (
            "include/rpr3/projection.hpp",
            "src/rpr_fom/rpr3/projection.py",
            "src/rpr_fom/rpr3/_resources.py",
        ):
            outputs[reader] = (root / reader).read_text(encoding="utf-8")
        outputs["src/rpr_fom/rpr3/__init__.py"] = (
            '"""Private Annex A projection."""\n'
        )
    if args.include_source_values:
        try:
            check_staging_destinations(outputs, output_root, root)
        except ValueError as exc:
            parser.error(str(exc))
    for name, value in outputs.items():
        path = output_root / name
        data = value.encode("utf-8")
        if args.check:
            if path.read_bytes() != data:
                raise ValueError(f"projection differs: {name}")
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
    print(
        f"{len(result.modules)} modules, {len(result.nodes) - 1} elements, {len(result.attributes)} attributes"
    )


if __name__ == "__main__":
    main()
