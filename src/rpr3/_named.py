"""Convert named values at the boundary of the dynamic wire codec."""

from . import dynamic
from .registry import NamedValue, _arms, children


def unpack(key: str, value: dynamic.Value) -> NamedValue:
    if not isinstance(value, tuple):
        return value
    layout = dynamic._layouts()[key]
    if layout.kind == "record":
        return {
            field.name: unpack(field.datatype, item)
            for field, item in zip(children(key), value, strict=True)
        }
    if layout.kind in ("fixed", "counted"):
        return tuple(unpack(layout.edges[0][0], item) for item in value)

    tag = value[0]
    assert isinstance(tag, int)
    result: dict[str, NamedValue] = {children(key)[0].name: tag}
    arm = _arms(key).get(tag)
    if arm:
        result[arm.name] = unpack(arm.datatype, value[1])
    elif len(value) == 2:
        result["_payload"] = value[1]
    return result


def _check_fields(path: str, value: dict[str, NamedValue], names: set[str]) -> None:
    if names != value.keys():
        missing = sorted(names - value.keys())
        extra = sorted(value.keys() - names)
        raise ValueError(f"{path} missing fields {missing}, unexpected fields {extra}")


def pack(key: str, value: NamedValue, node_limit: int) -> dynamic.Value:
    """Bound the conversion itself as well as the subsequent wire encoding."""

    def visit(key: str, value: NamedValue, path: str) -> dynamic.Value:
        nonlocal node_limit
        if node_limit <= 0:
            raise ValueError("limit")
        node_limit -= 1
        layout = dynamic._layouts()[key]
        if layout.scalar:
            if not isinstance(value, (int, float)):
                raise TypeError(f"{path} expected a number")
            return value
        if layout.kind in ("fixed", "counted"):
            if not isinstance(value, tuple):
                raise TypeError(f"{path} expected a tuple of elements")
            if len(value) > node_limit:
                raise ValueError("limit")
            return tuple(
                visit(layout.edges[0][0], item, f"{path}[{i}]")
                for i, item in enumerate(value)
            )
        if not isinstance(value, dict):
            raise TypeError(f"{path} expected a dictionary")
        fields = children(key)
        if layout.kind == "record":
            _check_fields(path, value, {field.name for field in fields})
            return tuple(
                visit(f.datatype, value[f.name], f"{path}.{f.name}") for f in fields
            )
        name = fields[0].name
        tag = value.get(name)
        if not isinstance(tag, int):
            raise TypeError(f"{path}.{name} expected an integer discriminant")
        arm = _arms(key).get(tag)
        if arm:
            _check_fields(path, value, {name, arm.name})
            return tag, visit(arm.datatype, value[arm.name], f"{path}.{arm.name}")
        if layout.kind == "extended":
            _check_fields(path, value, {name, "_payload"})
            body = value["_payload"]
            if not isinstance(body, bytes):
                raise TypeError(f"{path} expected bytes for the unknown payload")
            return tag, body
        _check_fields(path, value, {name})
        return (tag,)

    return visit(key, value, key)
