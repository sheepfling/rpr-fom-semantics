"""Inspect the installed RPR FOM catalog without an Annex A archive."""

import argparse
import json
import sys
from collections.abc import Iterator
from html import escape
from pathlib import Path

from . import dynamic, registry


def _describe(t: registry.Datatype) -> Iterator[str]:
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
    if t.element and t.count_bounds:
        low, high = t.count_bounds
        yield f"Element: {t.element.key} ({low} to {high} elements)"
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


def _class_details(entry: registry.Entry) -> Iterator[str]:
    yield entry.key
    for member in registry.effective_members(entry.key):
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
<pre>from rpr3 import registry
aircraft = registry.object_class("Aircraft")
identifier = aircraft.attribute("EntityIdentifier")
value = identifier.decode_named(bytes.fromhex("000100020003"))</pre>
<header><label>Filter by name, field, enum label or module
<input type="search" id="query"></label><output id="count"></output></header>""")
    classes = [
        e for e in registry.entries() if e.kind in ("object_class", "interaction_class")
    ]
    for entry in (*registry.search(""), *classes):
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
    pairs: list[tuple[str, registry.NamedValue]],
) -> dict[str, registry.NamedValue]:
    result = {}
    for name, value in pairs:
        if name in result:
            raise ValueError(f"Duplicate JSON field {name!r}")
        result[name] = value
    return result


def _invalid_constant(token: str) -> None:
    raise ValueError(f"Invalid JSON number {token!r}")


def _target(entry: registry.Entry) -> registry.Datatype:
    if entry.kind in ("object_class", "interaction_class"):
        raise ValueError(f"Choose a member of {entry.name}, e.g. use show {entry.key}")
    if entry.kind in ("attribute", "parameter"):
        target = registry.lookup(entry.datatype)
        assert target is not None
        return registry.Datatype(target)
    return registry.Datatype(entry)


def _show(name: str) -> None:
    entry = registry.resolve(name)
    if entry.kind in ("object_class", "interaction_class"):
        print(*_class_details(entry), sep="\n")
        return
    if entry.kind in ("attribute", "parameter"):
        from . import grim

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


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m rpr3", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    search = commands.add_parser("search", help="Find types, classes and members")
    search.add_argument("query", nargs="?", default="")
    search.add_argument(
        "--kind", choices=sorted({e.kind for e in registry.search_catalog("")})
    )
    show = commands.add_parser("show", help="Inspect a type, class or member")
    show.add_argument("name")
    members = commands.add_parser("members", help="List effective class members")
    members.add_argument("kind", choices=("object", "interaction"))
    members.add_argument("name")
    decode = commands.add_parser(
        "decode", help="Decode one hex value with named fields"
    )
    decode.add_argument("datatype")
    decode.add_argument("hex")
    decode.add_argument(
        "--labels", action="store_true", help="Include declared enum labels"
    )
    template = commands.add_parser("template", help="Print an editable JSON example")
    template.add_argument("datatype")
    template.add_argument("--selector", type=int, help="Variant discriminant")
    for command in (decode, template):
        command.add_argument("--strict-hla", action="store_true")
    for name, description in (
        ("encode", "Encode named JSON to hexadecimal"),
        ("validate", "Check named JSON without emitting wire bytes"),
    ):
        command = commands.add_parser(name, help=description)
        command.add_argument("datatype")
        command.add_argument(
            "--file", default="-", help="UTF-8 JSON path (default: stdin)"
        )
        command.add_argument("--strict-hla", action="store_true")
    commands.add_parser("reference", help="Write searchable HTML to standard output")
    args = parser.parse_args()
    try:
        if args.command == "search":
            for entry in registry.search_catalog(args.query, kind=args.kind):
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
            profile = (
                dynamic.Profile.STRICT_HLA
                if args.strict_hla
                else dynamic.Profile.RPR_3_0
            )
            target = _target(registry.resolve(args.datatype))
            if args.command == "decode":
                value = target.decode_named(
                    bytes.fromhex(args.hex),
                    profile=profile,
                    labels=args.labels,
                    json_safe=True,
                )
                print(json.dumps(value, indent=2, allow_nan=False))
            elif args.command == "template":
                value = target.new(selector=args.selector)
                target.validate(value, profile=profile)
                print(json.dumps(value, indent=2))
            else:
                text = (
                    sys.stdin.read()
                    if args.file == "-"
                    else Path(args.file).read_text(encoding="utf-8")
                )
                value = json.loads(
                    text,
                    object_pairs_hook=_unique_fields,
                    parse_constant=_invalid_constant,
                )
                if args.command == "validate":
                    target.validate(value, profile=profile)
                    print(f"Valid for {target.key}")
                else:
                    print(target.encode_named(value, profile=profile).hex())
    except (KeyError, ValueError, TypeError, OSError) as exc:
        parser.error("\n".join([str(exc), *getattr(exc, "__notes__", ())]))


if __name__ == "__main__":
    main()
