"""Draft 2020-12 schemas for the named JSON representation."""

from ._declarations import children, effective_members, variant_arms
from ._layouts import wire_layouts

type _Schema = dict[str, object]


def _record(properties: dict[str, _Schema], *, partial: bool = False) -> _Schema:
    result: _Schema = {
        "type": "object",
        "properties": properties,
        "additionalProperties": False,
    }
    if not partial:
        result["required"] = list(properties)
    return result


def _tag(numbers: list[int]) -> _Schema:
    # The discriminator schema independently checks the label/value pairing.
    return {
        "anyOf": [
            {"enum": numbers},
            {
                "type": "object",
                "properties": {"value": {"enum": numbers}},
                "required": ["value"],
            },
        ]
    }


def schema(key: str) -> _Schema:
    definitions: dict[str, _Schema] = {}

    def ref(name: str) -> _Schema:
        if name not in definitions:
            definitions[name] = {}
            definitions[name] = describe(name)
        return {"$ref": f"#/$defs/{name}"}

    def describe(name: str) -> _Schema:
        shape = wire_layouts()[name]
        if shape.scalar:
            bounds = shape.integer_bounds
            if bounds is None:
                number: _Schema = {"type": "number"}
                if shape.scalar.size == 4:
                    limit = float.fromhex("0x1.ffffffp+127")
                    number.update(exclusiveMinimum=-limit, exclusiveMaximum=limit)
                return {"anyOf": [number, {"enum": ["inf", "-inf", "nan"]}]}
            integer: _Schema = {
                "type": "integer",
                "minimum": bounds.minimum,
                "maximum": bounds.maximum,
            }
            if name.startswith("enum:"):
                pairs = [
                    {"value": int(e.literal), "label": e.name} for e in children(name)
                ]
                return {"anyOf": [integer, {"enum": pairs}]}
            return integer
        if shape.kind in ("fixed", "counted"):
            return {
                "type": "array",
                "items": ref(shape.edges[0].datatype),
                "minItems": shape.low,
                "maxItems": shape.high,
            }
        fields = children(name)
        if shape.kind == "record":
            return _record({field.name: ref(field.datatype) for field in fields})

        tag = fields[0]
        selector = ref(tag.datatype)
        arms = variant_arms(name)
        choices: list[_Schema] = []
        for discriminator, arm in arms.items():
            choices.append(
                _record(
                    {
                        tag.name: {"allOf": [selector, _tag([discriminator])]},
                        arm.name: ref(arm.datatype),
                    }
                )
            )
        # Unknown selectors have either no arm or a length-delimited opaque body.
        fallback: dict[str, _Schema] = {
            tag.name: {"allOf": [selector, {"not": _tag(list(arms))}]}
            if arms
            else selector
        }
        if shape.kind == "extended":
            fallback["_payload"] = {
                "type": "string",
                "pattern": r"^(?:\s*[0-9A-Fa-f]{2})*\s*$",
            }
        choices.append(_record(fallback))
        return {"oneOf": choices}

    if key.startswith(("object_class:", "interaction_class:")):
        root = _record(
            {member.name: ref(member.datatype) for member in effective_members(key)},
            partial=True,
        )
    else:
        root = ref(key)
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": key,
        **root,
        "$defs": definitions,
    }
