"""Opt-in, member-specific guidance from SISO-STD-001-2025.

Coverage is deliberately partial. An absent rule makes no assertion about
whether a member is required. No codec applies these rules implicitly.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final, Literal

from . import keys, registry
from .registry import NamedValue, effective_members, find_class_member

__all__ = ["Rule", "default", "lookup", "with_defaults"]

_SOURCE: Final = (
    "https://cdn.ymaws.com/www.sisostandards.org/resource/resmgr/"
    "standards_products/siso-std-001-2025_grim_rpr_f.pdf"
)


@dataclass(frozen=True, slots=True)
class Rule:
    """A reviewed declaring member, its requirement and source location."""

    member_key: str
    requirement: Literal["required", "optional", "conditional"]
    table: int
    page: int
    fallback: int | tuple[()] | None = None
    required_when: str | None = None

    @property
    def source(self) -> str:
        """Return a link to the page documenting this member requirement."""
        return f"{_SOURCE}#page={self.page}"


def _catalog() -> dict[str, Rule]:
    rules: dict[str, Rule] = {}

    def add_areal(owner: str, *, table: int, page: int) -> None:
        points = f"{owner}.PointsData"
        rules[points] = Rule(
            member_key=points, requirement="required", table=table, page=page
        )
        for name in (
            "PercentComplete",
            "Damage",
            "Predistributed",
            "State",
            "IsSmoking",
            "IsFlaming",
            "IEDPresent",
        ):
            key = f"{owner}.{name}"
            rules[key] = Rule(
                member_key=key,
                requirement="optional",
                table=table,
                page=page,
                fallback=100 if name == "PercentComplete" else 0,
            )

    add_areal(
        "attribute:HLAobjectRoot.EnvironmentObject.ArealObject", table=25, page=84
    )
    add_areal(
        "parameter:HLAinteractionRoot.EnvironmentObjectTransaction.ArealObjectTransaction",
        table=43,
        page=95,
    )
    key = "attribute:HLAobjectRoot.EmbeddedSystem.MinefieldData.WireVertices"
    rules[key] = Rule(
        member_key=key,
        requirement="conditional",
        table=59,
        page=107,
        fallback=(),
        required_when="sum(NumberWireVertices) > 0",
    )
    return rules


_RULES: Final = MappingProxyType(_catalog())


def lookup(class_key: str, member: str) -> Rule | None:
    """Resolve an effective member to its declaring rule, including inheritance."""
    entry = find_class_member(class_key, member)
    return _RULES.get(entry.key) if entry else None


def default(class_key: str, member: str) -> int | tuple[()]:
    """Return only an unconditional, documented optional fallback."""
    rule = lookup(class_key, member)
    if rule is None:
        raise KeyError(f"No reviewed rule for {class_key}.{member}")
    if rule.requirement != "optional" or rule.fallback is None:
        raise ValueError(f"{rule.member_key} is {rule.requirement}")
    return rule.fallback


def with_defaults(
    class_key: str,
    supplied: Mapping[str, NamedValue],
    *,
    previous: Mapping[str, NamedValue] | None = None,
) -> dict[str, NamedValue]:
    """Fill reviewed optional members on initial receipt only.

    Supply previous object state for a later update. An omitted member then
    retains its prior state, even when the explicit value is zero or empty.
    The returned mapping is new. Nested values are shared with the inputs.
    Interactions have no prior state. This helper does not validate completeness.
    """
    if isinstance(class_key, (keys.ObjectClass, keys.InteractionClass)):
        class_key = class_key.registry_key
    scope = registry.lookup(class_key)
    if scope is None or scope.kind not in ("object_class", "interaction_class"):
        raise KeyError(class_key)
    if previous is not None:
        if scope.kind == "interaction_class":
            raise ValueError("Interactions cannot have previous object state")
        return {**previous, **supplied}
    result = dict(supplied)
    for entry in effective_members(class_key):
        rule = _RULES.get(entry.key)
        if rule and rule.requirement == "optional" and rule.fallback is not None:
            result.setdefault(entry.name, rule.fallback)
    return result
