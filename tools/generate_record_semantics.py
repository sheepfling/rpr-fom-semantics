"""Extract local-only record semantics from the pinned Annex A modules."""

from __future__ import annotations

import json
import textwrap
from dataclasses import dataclass
from typing import Final
from xml.etree import ElementTree as ET

from .annex_source import Annex

# Only correct the known bad prose, not the source declaration or wire type.
_ANGULAR_KEY: Final = "fixed_record:AngularVelocityVectorStruct"
_ANGULAR_TYPE: Final = "AngularVelocityRadianPerSecondFloat32"


@dataclass(frozen=True)
class Note:
    key: str
    text: str
    corrected: bool = False


def _text(node: ET.Element, name: str) -> str:
    return " ".join((node.findtext(f"{{*}}{name}") or "").split())


@dataclass(frozen=True, slots=True)
class RecordTags:
    tag: str
    kind: str
    member_tag: str
    member_kind: str


def read(source: Annex) -> dict[str, tuple[Note, ...]]:
    result: dict[str, tuple[Note, ...]] = {}
    for filename in sorted(source.namelist()):
        root = ET.fromstring(source.read(filename))
        for tags in (
            RecordTags("fixedRecordData", "fixed_record", "field", "field"),
            RecordTags("variantRecordData", "variant_record", "alternative", "variant_arm"),
        ):
            for record in root.findall(f"./{{*}}dataTypes/*/{{*}}{tags.tag}"):
                name = _text(record, "name")
                key = f"{tags.kind}:{name}"
                if not name or key in result:
                    raise ValueError(f"missing or duplicate record name: {key}")
                notes = [Note(key, _text(record, "semantics"))]
                for member in record.findall(f"{{*}}{tags.member_tag}"):
                    field = _text(member, "name")
                    if not field:
                        raise ValueError(f"unnamed record member: {key}")
                    prose = _text(member, "semantics")
                    corrected = (
                        key == _ANGULAR_KEY
                        and field
                        in {"XAngularVelocity", "YAngularVelocity", "ZAngularVelocity"}
                        and _text(member, "dataType") == _ANGULAR_TYPE
                        and prose
                        == f"Acceleration component about the {field[0]} axis."
                    )
                    if corrected:
                        prose = f"Angular velocity component about the body {field[0]} axis, in radians per second."
                    notes.append(
                        Note(f"{tags.member_kind}:{name}.{field}", prose, corrected)
                    )
                result[key] = tuple(notes)
    return dict(sorted(result.items()))


def _lines(notes: tuple[Note, ...]) -> list[str]:
    lines = [notes[0].text] if notes[0].text else []
    for note in notes[1:]:
        if note.text:
            suffix = " [editorial override]" if note.corrected else ""
            name = note.key.rsplit(".", 1)[-1]
            lines.append(f"{name}: {note.text}{suffix}")
    return lines


def cpp_comments(notes: tuple[Note, ...]) -> list[str]:
    lines = _lines(notes)
    if not lines:
        return []
    # Delimiters supplied by XML prose cannot terminate this block.
    return [
        "/**",
        *(
            " * " + line
            for paragraph in lines
            for line in textwrap.wrap(
                paragraph.replace("/*", "/ *").replace("*/", "* /"),
                width=93,
                break_long_words=False,
                break_on_hyphens=False,
            )
        ),
        " */",
    ]


def python_docstring(notes: tuple[Note, ...]) -> list[str]:
    lines = _lines(notes)
    return ["    " + repr("\n\n".join(lines))] if lines else []


def artifacts(records: dict[str, tuple[Note, ...]]) -> dict[str, str]:
    # The lookup module serves records without their own generated classes too.
    py = [
        '"""Local Annex A record semantics keyed by exact registry identifier."""',
        "",
    ]
    py.append("SEMANTICS: dict[str, str] = {")
    cpp = [
        "// Local Annex A record semantics keyed by exact registry identifier.",
        "#pragma once",
        "#include <string_view>",
        "",
        "namespace rpr3::record_semantics {",
        "struct Entry { std::string_view key; std::string_view text; };",
        "inline constexpr Entry entries[] = {",
    ]
    for notes in records.values():
        for note in notes:
            py.append(f"    {note.key!r}: {note.text!r},")
            # C++ string literals accept literal UTF-8 source. JSON escaping supplies
            # the quotes and backslashes; normalized prose has no control characters.
            key, value = (
                json.dumps(item, ensure_ascii=False) for item in (note.key, note.text)
            )
            cpp.append(f"    {{{key}, {value}}},")
    py += ["}", "", '__all__ = ["SEMANTICS"]', ""]
    cpp += ["};", "} // namespace rpr3::record_semantics", ""]
    return {
        "include/rpr3/record_semantics.hpp": "\n".join(cpp),
        "src/rpr_fom/rpr3/record_semantics.py": "\n".join(py),
    }
