"""Read the ordered structural projection of the pinned Annex A XML."""

from __future__ import annotations

import json
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from enum import IntEnum
from functools import cache
from types import MappingProxyType

from ._resources import open_table

__all__ = [
    "Attribute",
    "Module",
    "Node",
    "TextState",
    "get",
    "lookup_module",
    "modules",
    "occurrences",
]


class TextState(IntEnum):
    """Distinguish absent XML text from included or withheld content."""
    ABSENT = 0
    PRESENT = 1
    WITHHELD = 2


@dataclass(frozen=True, slots=True)
class Attribute:
    """An XML attribute name and its original string value."""
    name: str
    value: str


@dataclass(frozen=True, slots=True)
class Node:
    """An XML element with ordered child and attribute ranges in the projection."""
    id: int
    tag: str
    parent: int | None
    first_child: int
    child_count: int
    first_attribute: int
    attribute_count: int
    text: str
    text_state: TextState

    @property
    def local_name(self) -> str:
        """Return the element tag without its namespace."""
        return self.tag.rsplit("}", 1)[-1]

    def children(self) -> tuple[Node, ...]:
        """Return direct child elements in document order."""
        return _load().nodes[self.first_child : self.first_child + self.child_count]

    def attributes(self) -> tuple[Attribute, ...]:
        """Return the attributes attached to this element."""
        return _load().attributes[
            self.first_attribute : self.first_attribute + self.attribute_count
        ]

    def child(self, local_name: str) -> Node | None:
        """Return the first direct child with this local name, or None."""
        return next((n for n in self.children() if n.local_name == local_name), None)


@dataclass(frozen=True, slots=True)
class Module:
    """A named Annex A XML document and its root element."""
    name: str
    root: Node


@dataclass(frozen=True, slots=True)
class _Projection:
    nodes: tuple[Node, ...]
    attributes: tuple[Attribute, ...]
    modules: tuple[Module, ...]
    bindings: Mapping[str, tuple[Node, ...]]


def _rows(name: str) -> Iterator[list[str]]:
    with open_table(f"projection_{name}.tsv") as stream:
        for line in stream:
            yield line.rstrip("\n").split("\t")


@cache
def _load() -> _Projection:
    strings = tuple(json.loads(value) for _, value in _rows("strings"))
    nodes: list[Node] = []
    for i, row in enumerate(_rows("nodes")):
        tag, parent, child, count, attr, n_attr, value, state = map(int, row)
        nodes.append(
            Node(
                i,
                strings[tag],
                parent or None,
                child,
                count,
                attr,
                n_attr,
                strings[value],
                TextState(state),
            )
        )
    attributes = tuple(
        Attribute(strings[int(name)], strings[int(value)])
        for name, value in _rows("attributes")
    )
    modules = tuple(
        Module(strings[int(name)], nodes[int(root)]) for name, root in _rows("modules")
    )
    bindings: dict[str, list[Node]] = {}
    for name, node_id in _rows("bindings"):
        bindings.setdefault(strings[int(name)], []).append(nodes[int(node_id)])
    return _Projection(
        tuple(nodes),
        attributes,
        modules,
        MappingProxyType({key: tuple(items) for key, items in bindings.items()}),
    )


def modules() -> tuple[Module, ...]:
    """Return the projected documents in source order."""
    return _load().modules


def get(node_id: int) -> Node | None:
    """Return the element with this one-based ID, or None for an invalid ID."""
    data = _load().nodes
    return data[node_id] if 0 < node_id < len(data) else None


def lookup_module(name: str) -> Module | None:
    """Find a document by exact module name, or return None."""
    return next((module for module in modules() if module.name == name), None)


def occurrences(registry_key: str) -> tuple[Node, ...]:
    """Resolve a registry declaration to its original XML occurrences."""
    return _load().bindings.get(registry_key, ())
