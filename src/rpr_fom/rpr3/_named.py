"""Convert named values at the boundary of the dynamic wire codec."""

from collections.abc import Iterable, Mapping
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from functools import cache
from math import isfinite
from struct import error as StructError
from types import MappingProxyType
from typing import Final, Literal

from ._declarations import children, variant_arms
from ._layouts import wire_layouts
from .dynamic import Profile, Value, _supported, _unsupported

type NamedValue = (
    int
    | float
    | bytes
    | str
    | tuple[NamedValue, ...]
    | list[NamedValue]
    | dict[str, NamedValue]
)


@dataclass(frozen=True, slots=True, kw_only=True)
class ValidationIssue:
    """One diagnostic with a datatype path and optional enclosing member.

    The path starts at the registry key and uses XML field names and array
    indices. It is empty for failures outside a datatype. The message matches
    the corresponding entry in ValidationError.errors.
    """

    code: Literal[
        "missing_field",
        "unexpected_field",
        "count_out_of_range",
        "invalid_type",
        "invalid_value",
        "unknown_member",
        "limit",
        "unsupported",
    ]
    message: str
    path: str = ""
    member: str | None = None


class ValidationError(ValueError):
    """Independent problems found while validating a named value or member set."""

    errors: Final[tuple[str, ...]]
    issues: Final[tuple[ValidationIssue, ...]]

    def __init__(self, errors: Iterable[str | ValidationIssue]) -> None:
        """Keep ordered issues and their text in errors, including plain strings."""
        self.issues = tuple(
            item
            if isinstance(item, ValidationIssue)
            else ValidationIssue(code="invalid_value", message=item)
            for item in errors
        )
        self.errors = tuple(issue.message for issue in self.issues)
        noun = "error" if len(self.errors) == 1 else "errors"
        super().__init__(
            f"{len(self.errors)} validation {noun}\n" + "\n".join(self.errors)
        )


class _NodeLimit(ValueError):
    pass


class _UnsupportedProfile(ValueError):
    pass


@cache
def _labels(key: str) -> Mapping[int, str]:
    return MappingProxyType({int(item.literal): item.name for item in children(key)})


def unpack(key: str, value: Value, *, labels: bool, json_safe: bool) -> NamedValue:
    def visit(key: str, value: Value) -> NamedValue:
        if not isinstance(value, tuple):
            if labels and key.startswith("enum:") and isinstance(value, int):
                label = _labels(key).get(value)
                if label is not None:
                    return {"value": value, "label": label}
            if json_safe and isinstance(value, float) and not isfinite(value):
                return str(value)
            return value
        layout = wire_layouts()[key]
        if layout.kind == "record":
            return {
                field.name: visit(field.datatype, item)
                for field, item in zip(children(key), value, strict=True)
            }
        if layout.kind in ("fixed", "counted"):
            items = (visit(layout.edges[0].datatype, item) for item in value)
            return list(items) if json_safe else tuple(items)
        tag = value[0]
        assert isinstance(tag, int)
        field = children(key)[0]
        result = {field.name: visit(field.datatype, tag)}
        arm = variant_arms(key).get(tag)
        if arm:
            result[arm.name] = visit(arm.datatype, value[1])
        elif len(value) == 2:
            payload = value[1]
            assert isinstance(payload, bytes)
            result["_payload"] = payload.hex() if json_safe else payload
        return result

    return visit(key, value)


def _check_fields(
    path: str, value: Mapping[str, NamedValue], names: AbstractSet[str]
) -> None:
    if names != value.keys():
        missing = sorted(names - value.keys())
        extra = sorted(value.keys() - names)
        raise ValueError(f"{path} missing fields {missing}, unexpected fields {extra}")


def pack(
    key: str,
    value: NamedValue,
    node_limit: int,
    profile: Profile,
    *,
    validate: bool = False,
) -> Value:
    """Bound conversion and use the wire codec's scalar checks for validation."""
    if not _supported(key, profile):
        error = _UnsupportedProfile("unsupported")
        error.add_note(_unsupported(key))
        raise error
    # Reuse a single scalar slot for range checks, regardless of message size.
    scratch = bytearray(8) if validate else None

    errors: list[ValidationIssue] = []

    def consume() -> None:
        nonlocal node_limit
        if node_limit <= 0:
            raise _NodeLimit("limit")
        node_limit -= 1

    def visit(key: str, value: NamedValue, path: str) -> Value:
        if not validate:
            return convert(key, value, path)
        try:
            return convert(key, value, path)
        except _NodeLimit:
            raise
        except (TypeError, ValueError) as exc:
            errors.append(
                ValidationIssue(
                    path=path,
                    code="invalid_type"
                    if isinstance(exc, TypeError)
                    else "invalid_value",
                    message=" ".join([str(exc), *getattr(exc, "__notes__", ())]),
                )
            )
            # Salvage sibling checks. Invalid trees are never returned to a caller.
            return 0

    def convert(key: str, value: NamedValue, path: str) -> Value:
        consume()
        layout = wire_layouts()[key]
        if layout.scalar:
            if key.startswith("enum:") and isinstance(value, dict):
                _check_fields(path, value, {"value", "label"})
                number = value["value"]
                if (
                    not isinstance(number, int)
                    or not isinstance(value["label"], str)
                    or _labels(key).get(number) != value["label"]
                ):
                    raise ValueError(f"{path} enum label does not match {number!r}")
                value = number
            if (
                layout.scalar.format[-1] in "fd"
                and isinstance(value, str)
                and value in ("nan", "inf", "-inf")
            ):
                value = float(value)
            if not isinstance(value, (int, float)):
                raise TypeError(f"{path} expected a number")
            if scratch is not None:
                try:
                    layout.scalar.pack_into(scratch, 0, value)
                except (StructError, OverflowError) as exc:
                    bounds = layout.integer_bounds
                    expected = (
                        f"an integer in {bounds.minimum}..{bounds.maximum}"
                        if bounds
                        else key
                    )
                    raise ValueError(
                        f"{path} received {value!r}, expected {expected}"
                    ) from exc
            return value
        if layout.kind in ("fixed", "counted"):
            if not isinstance(value, (tuple, list)):
                raise TypeError(f"{path} expected an array of elements")
            if not layout.low <= len(value) <= layout.high:
                error = ValueError("count_out_of_range")
                error.add_note(
                    f"{path} expected {layout.low} to {layout.high} elements, received {len(value)}"
                )
                if not validate:
                    raise error
                errors.append(
                    ValidationIssue(
                        path=path,
                        code="count_out_of_range",
                        message=f"count_out_of_range {error.__notes__[0]}",
                    )
                )
            if len(value) > node_limit:
                raise _NodeLimit("limit")
            return tuple(
                visit(layout.edges[0].datatype, item, f"{path}[{i}]")
                for i, item in enumerate(value)
            )
        if not isinstance(value, dict):
            raise TypeError(f"{path} expected a dictionary")
        fields = children(key)
        if layout.kind == "record":
            names = {field.name for field in fields}
            if validate:
                errors.extend(
                    ValidationIssue(
                        path=f"{path}.{name}",
                        code="missing_field",
                        message=f"{path}.{name} missing field",
                    )
                    for name in sorted(names - value.keys())
                )
                errors.extend(
                    ValidationIssue(
                        path=f"{path}.{name}",
                        code="unexpected_field",
                        message=f"{path}.{name} unexpected field",
                    )
                    for name in sorted(value.keys() - names)
                )
            else:
                _check_fields(path, value, names)
            return tuple(
                visit(f.datatype, value[f.name], f"{path}.{f.name}")
                for f in fields
                if f.name in value
            )
        field = fields[0]
        name = field.name
        if name not in value:
            raise ValueError(f"{path} missing discriminant {name}")
        tag = convert(field.datatype, value[name], f"{path}.{name}")
        if not isinstance(tag, int):
            raise TypeError(f"{path}.{name} expected an integer discriminant")
        arm = variant_arms(key).get(tag)
        if arm:
            _check_fields(path, value, {name, arm.name})
            return tag, visit(arm.datatype, value[arm.name], f"{path}.{arm.name}")
        if layout.kind == "extended":
            consume()
            _check_fields(path, value, {name, "_payload"})
            body = value["_payload"]
            if isinstance(body, str):
                try:
                    body = bytes.fromhex(body)
                except ValueError as exc:
                    raise ValueError(f"{path} expected hexadecimal _payload") from exc
            if not isinstance(body, bytes):
                raise TypeError(f"{path} expected bytes or hexadecimal _payload")
            if len(body) > 0xFFFFFFFF:
                raise ValueError("count_out_of_range")
            return tag, body
        _check_fields(path, value, {name})
        return (tag,)

    result = visit(key, value, key)
    if errors:
        raise ValidationError(errors)
    return result


def template(key: str, selector: int | None = None) -> NamedValue:
    """Make independent JSON-ready placeholders at minimum cardinality."""
    layout = wire_layouts()[key]
    if selector is not None and layout.kind not in ("variant", "extended"):
        raise ValueError("A selector requires a variant record")
    if layout.scalar:
        if key.startswith("enum:"):
            labels = _labels(key)
            return 0 if 0 in labels else next(iter(labels))
        return 0.0 if layout.scalar.format[-1] in "fd" else 0
    if layout.kind in ("fixed", "counted"):
        return [template(layout.edges[0].datatype) for _ in range(layout.low)]
    if layout.kind == "record":
        return {field.name: template(field.datatype) for field in children(key)}
    arms = variant_arms(key)
    tag = next(iter(arms), 0) if selector is None else selector
    result: dict[str, NamedValue] = {children(key)[0].name: tag}
    if arm := arms.get(tag):
        result[arm.name] = template(arm.datatype)
    elif layout.kind == "extended":
        result["_payload"] = ""
    return result
