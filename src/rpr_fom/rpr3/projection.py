"""Read the ordered structural projection of the pinned Annex A XML."""

from __future__ import annotations

from collections import deque
from collections.abc import Mapping
from dataclasses import dataclass
from enum import IntEnum
from functools import cache
from types import MappingProxyType
from xml.etree.ElementTree import Element

from ._xml import declaration_key, roots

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


@dataclass(frozen=True, slots=True)
class _Pending:
    element: Element
    parent: int | None
    owner: str


@cache
def _load() -> _Projection:
    # IDs match the native breadth-first projection. Zero represents no node.
    nodes = [Node(0, "", None, 0, 0, 0, 0, "", TextState.ABSENT)]
    attributes: list[Attribute] = []
    modules: list[Module] = []
    bindings: dict[str, list[Node]] = {}
    for name, root in roots().items():
        start = len(nodes)
        pending = deque([_Pending(root, None, "")])
        while pending:
            current = pending.popleft()
            element = current.element
            key = (
                declaration_key(element, current.owner)
                if current.parent
                else f"module:{name}"
            )
            text = element.text or ""
            state = TextState.PRESENT if text.strip() else TextState.ABSENT
            if element.get("_withheld"):
                state = TextState.WITHHELD
            node = Node(
                id=len(nodes),
                tag=element.tag,
                parent=current.parent,
                first_child=len(nodes) + 1 + len(pending) if len(element) else 0,
                child_count=len(element),
                first_attribute=len(attributes),
                attribute_count=len(element.attrib) - int(state is TextState.WITHHELD),
                text=text if state is TextState.PRESENT else "",
                text_state=state,
            )
            nodes.append(node)
            attributes.extend(
                Attribute(k, v) for k, v in element.items() if k != "_withheld"
            )
            if key:
                bindings.setdefault(key, []).append(node)
            pending.extend(_Pending(child, node.id, key) for child in element)
        modules.append(Module(name, nodes[start]))
    return _Projection(
        tuple(nodes),
        tuple(attributes),
        tuple(modules),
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
