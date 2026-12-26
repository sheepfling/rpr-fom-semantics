"""Inspect the installed RPR FOM catalog without an Annex A archive."""

import json
import sys
from argparse import ArgumentParser, Namespace, RawDescriptionHelpFormatter
from collections.abc import Iterable, Iterator
from html import escape
from itertools import chain
from pathlib import Path
from typing import NamedTuple

from . import grim, registry
from .dynamic import Profile, WireSpan
from .registry import (
    Datatype,
    Entry,
    InteractionClass,
    NamedValue,
    ObjectClass,
    effective_members,
    search_catalog,
)


def _describe(t: Datatype) -> Iterator[str]:
    yield t.key
    yield f"Source: {', '.join(t.entry.modules)}"
    yield f"Size: {t.wire_size if t.wire_size is not None else 'variable'} bytes"
    yield f"Alignment: {t.wire_alignment} bytes"
    yield (
        "Profile: RPR 3.0 required"
        if t.requires_rpr
        else "Profile: RPR 3.0 or strict HLA"
    )
    if cls := t.python_type:
        yield f"Python: from {cls.__module__} import {cls.__name__}"
    yield f"Codec: {t.entry.codec or 'dynamic only'}"
    if (element := t.element) and (bounds := t.count_bounds):
        yield f"Element: {element.key} ({bounds.minimum} to {bounds.maximum} elements)"
    elif t.discriminant:
        yield f"Discriminant: {t.discriminant.name} ({t.discriminant.datatype})"
        for tag, arm in sorted(t.alternatives.items()):
            yield f"  {tag}  {arm.name}  {arm.datatype}"
    elif t.entry.datatype:
        yield f"Representation: {t.entry.datatype}"
    for field in t.fields:
        yield f"  {field.ordinal}  {field.name}  {field.datatype}"
    for name, number in t.enum_values.items():
        yield f"  {number}  {name}"


def _class_details(entry: Entry) -> Iterator[str]:
    yield entry.key
    for member in effective_members(entry.key):
        origin = (
            ""
            if member.owner == entry.key
            else f" (from {member.owner.rsplit('.', 1)[-1]})"
        )
        yield f"  {member.name}  {member.datatype}{origin}"


def _reference() -> None:
    """Render a self-contained reference to stdout for local use."""
    print("""<!doctype html>
<html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>RPR FOM 3.0 · Catalog reference</title>
<style>
body{font:1rem/1.55 system-ui;margin:auto;padding:1.5rem;max-width:65rem;color:#163443}
header{background:white;position:sticky;top:0;padding:1rem 0}
input{padding:.65rem;width:100%;font:inherit;box-sizing:border-box}
details{border-top:1px solid #c9d8df;padding:.65rem 0;overflow-wrap:anywhere}
summary{cursor:pointer;color:#076359;font-weight:600}
pre{background:#eff6f7;padding:1em;white-space:pre-wrap}
</style>
<h1>RPR FOM 3.0 · Catalog reference</h1>
<p>Open a datatype for its wire layout or a class for its members.
Inherited members identify the declaring class.</p>
<pre>from rpr_fom.rpr3 import registry
aircraft = registry.object_class("Aircraft")
identifier = aircraft.attribute("EntityIdentifier")
value = identifier.decode_named(bytes.fromhex("000100020003"))</pre>
<header><label>Filter by name, field, enum label or module
<input type="search" id="query"></label><output id="count"></output></header>""")
    classes = (
        e for e in registry.entries() if e.kind in ("object_class", "interaction_class")
    )
    for entry in chain(registry.search(""), classes):
        if entry.kind in ("object_class", "interaction_class"):
            text = "\n".join(_class_details(entry))
        else:
            text = "\n".join(_describe(registry.datatype(entry.key)))
            text += f'\n\nPython   registry.datatype("{entry.name}").decode_named(wire)'
            text += f'\nC++23    rpr3::dynamic::decode("{entry.key}", wire)'
        print(
            f"<details><summary>{escape(entry.key)}</summary><pre>{escape(text)}</pre></details>"
        )
    print("""<script>
const query = document.getElementById('query');
const rows = Array.from(document.querySelectorAll('details'), el => [el, el.textContent.toLowerCase()]);
function filter() {
  const term = query.value.trim().toLowerCase();
  let count = 0;
  for (const [el, text] of rows) {
    el.hidden = !text.includes(term);
    if (!el.hidden) count++;
  }
  document.getElementById('count').textContent = count + ' of ' + rows.length + ' declarations';
}
query.addEventListener('input', filter);
filter();
</script></html>""")


def _unique_fields(
    pairs: Iterable[tuple[str, NamedValue]],
) -> dict[str, NamedValue]:
    result: dict[str, NamedValue] = {}
    for name, value in pairs:
        if name in result:
            raise ValueError(f"Duplicate JSON field {name!r}")
        result[name] = value
    return result


def _invalid_constant(token: str) -> None:
    raise ValueError(f"Invalid JSON number {token!r}")


def _target(entry: Entry) -> Datatype:
    if entry.kind in ("object_class", "interaction_class"):
        raise ValueError(f"Choose a member of {entry.name}, e.g. use show {entry.key}")
    if entry.kind in ("attribute", "parameter"):
        target = registry.lookup(entry.datatype)
        assert target is not None
        return Datatype(target)
    return Datatype(entry)


def _show(name: str) -> None:
    entry = registry.resolve(name)
    if entry.kind in ("object_class", "interaction_class"):
        print(*_class_details(entry), sep="\n")
        return
    if entry.kind in ("attribute", "parameter"):
        print(entry.key)
        rule = grim.lookup(entry.owner, entry.name)
        if rule:
            print(f"GRIM: {rule.requirement} (table {rule.table}, p. {rule.page})")
            if rule.required_when:
                print(f"Required when: {rule.required_when}")
            if rule.fallback is not None:
                print(f"Fallback: {rule.fallback}")
            print(rule.source)
    print(*_describe(_target(entry)), sep="\n")


class _SpanRow(NamedTuple):
    offset: str
    size: str
    data: str
    field: str
    value: str


def _explain(spans: tuple[WireSpan, ...]) -> None:
    rows = [
        _SpanRow(
            offset="Offset", size="Size", data="Bytes", field="Field", value="Value"
        )
    ]
    rows.extend(
        _SpanRow(
            offset=f"0x{s.offset:04x}",
            size=str(len(s.data)),
            data=s.data.hex(),
            field=s.path,
            value="" if s.value is None else str(s.value),
        )
        for s in spans
    )
    # Long opaque bodies should not force every scalar row to the same width.
    widths = [min(40, max(map(len, column))) for column in zip(*rows, strict=True)]
    for row in rows:
        print(
            "  ".join(
                cell.ljust(width) for cell, width in zip(row, widths, strict=True)
            ).rstrip()
        )


def _command(args: Namespace) -> None:
    entry = registry.resolve(args.datatype)
    profile = Profile.STRICT_HLA if args.strict_hla else Profile.RPR_3_0
    if entry.kind == "object_class":
        target = ObjectClass(entry)
    elif entry.kind == "interaction_class":
        target = InteractionClass(entry)
    else:
        target = _target(entry)
    if args.command == "schema":
        print(json.dumps(target.json_schema(), indent=2))
        return
    if args.command in ("decode", "explain"):
        if not isinstance(target, Datatype):
            raise ValueError(
                f"Choose a single attribute or parameter to {args.command} using "
                f"Class.Member. Run python -m rpr_fom.rpr3 show {args.datatype} "
                "to list member names."
            )
        try:
            data = bytes.fromhex(args.hex)
        except ValueError as exc:
            exc.add_note(
                "Expected hex byte pairs without a 0x prefix, for example 000100020003"
            )
            raise
        if args.command == "explain":
            _explain(target.explain(data, profile=profile))
        else:
            value = target.decode_named(
                data, profile=profile, labels=args.labels, json_safe=True
            )
            print(json.dumps(value, indent=2, allow_nan=False))
        return
    if args.command == "template":
        if isinstance(target, Datatype):
            if args.member:
                raise ValueError("--member requires a class")
            value = target.new(selector=args.selector)
            target.validate(value, profile=profile)
        else:
            if args.selector is not None:
                raise ValueError("--selector requires a variant")
            value = target.new(args.member)
            target.validate(value, profile=profile)
        print(json.dumps(value, indent=2))
        return

    text = (
        sys.stdin.read()
        if args.file == "-"
        else Path(args.file).read_text(encoding="utf-8")
    )
    values = json.loads(
        text, object_pairs_hook=_unique_fields, parse_constant=_invalid_constant
    )
    if args.command == "validate":
        target.validate(values, profile=profile)
        print(f"Valid for {entry.key} (wire checks only)")
    elif isinstance(target, Datatype):
        print(target.encode_named(values, profile=profile).hex())
    else:
        parts = (
            target.encode_attributes(values, profile=profile)
            if isinstance(target, ObjectClass)
            else target.encode_parameters(values, profile=profile)
        )
        print(json.dumps({name: wire.hex() for name, wire in parts.items()}, indent=2))


def main() -> None:
    """Parse command-line arguments and run the selected FOM inspection command."""
    parser = ArgumentParser(
        prog="python -m rpr_fom.rpr3",
        description=__doc__,
        formatter_class=RawDescriptionHelpFormatter,
        epilog="""Try one aircraft attribute
  python -m rpr_fom.rpr3 show Aircraft.EntityIdentifier
  python -m rpr_fom.rpr3 decode Aircraft.EntityIdentifier 000100020003
  python -m rpr_fom.rpr3 explain Aircraft.EntityIdentifier 000100020003""",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    search = commands.add_parser("search", help="Find types, classes and members")
    search.add_argument("query", nargs="?", default="")
    search.add_argument("--kind", choices=sorted({e.kind for e in search_catalog("")}))
    show = commands.add_parser("show", help="Inspect a type, class or member")
    show.add_argument("name")
    members = commands.add_parser("members", help="List effective class members")
    members.add_argument("kind", choices=("object", "interaction"))
    members.add_argument("name")
    decode = commands.add_parser(
        "decode", help="Decode one hex value with named fields"
    )
    decode.add_argument(
        "--labels", action="store_true", help="Include declared enum labels"
    )
    template = commands.add_parser("template", help="Print an editable JSON example")
    template.add_argument(
        "datatype", metavar="TARGET", help="Class, datatype or Class.Member"
    )
    template.add_argument("--selector", type=int, help="Variant discriminant")
    template.add_argument(
        "--member", action="append", help="Select a class member (repeatable)"
    )
    explain = commands.add_parser(
        "explain", help="Trace offsets, padding and field values"
    )
    for command in (decode, explain):
        command.add_argument(
            "datatype", metavar="TARGET", help="Datatype or Class.Member"
        )
        command.add_argument(
            "hex", metavar="HEX", help="One complete value in hex, e.g. 000100020003"
        )
    schema = commands.add_parser(
        "schema", help="Write JSON Schema for a datatype or class"
    )
    schema.add_argument(
        "datatype", metavar="TARGET", help="Class, datatype or Class.Member"
    )
    schema.set_defaults(strict_hla=False)
    profile_commands = [decode, template, explain]
    for name, description in {
        "encode": "Encode named JSON to hexadecimal",
        "validate": "Check named JSON without emitting wire bytes",
    }.items():
        command = commands.add_parser(name, help=description)
        command.add_argument(
            "datatype", metavar="TARGET", help="Class, datatype or Class.Member"
        )
        command.add_argument(
            "--file", default="-", help="UTF-8 JSON path (default: stdin)"
        )
        profile_commands.append(command)
    for command in profile_commands:
        command.add_argument(
            "--strict-hla", action="store_true", help="Reject RPR extension layouts"
        )
    commands.add_parser("reference", help="Write searchable HTML to standard output")
    args = parser.parse_args()
    try:
        if args.command == "search":
            for entry in search_catalog(args.query, kind=args.kind):
                print(entry.key)
        elif args.command == "reference":
            _reference()
        elif args.command == "members":
            resolve = (
                registry.object_class
                if args.kind == "object"
                else registry.interaction_class
            )
            print(*_class_details(resolve(args.name).entry), sep="\n")
        elif args.command == "show":
            _show(args.name)
        else:
            _command(args)
    except (KeyError, ValueError, TypeError, OSError) as exc:
        message = str(exc.args[0]) if isinstance(exc, KeyError) else str(exc)
        parser.error("\n".join([message, *getattr(exc, "__notes__", ())]))


if __name__ == "__main__":
    main()
