# Label RPR entity types with SISO-REF-010

Use RPR FOM Semantics to decode the bytes and
[siso-ref010](https://github.com/sheepfling/siso-ref010/blob/main/docs/api.md)
to look up the resulting numeric classification. The lookup is optional
and never changes the decoded record or the bytes it produces.

From this checkout, install the library and the optional example dependency.
The example requires at least `siso-ref010` 0.1.0a0; newer releases are not
excluded. The only published version tested so far is 0.1.0a0.

```sh
python -m pip install . "siso-ref010>=0.1.0a0"
python -m examples.ref010_entity_type
python -m unittest discover -s examples -p "test_ref010_*.py"
```

The [runnable example](../examples/ref010_entity_type.py) decodes an
eight-byte `EntityTypeStruct`, maps its seven numeric fields into a
typed REF-010 `EntityType`, and calls `resolve_entity` with that object. The
dotted string is only for display:

```text
1.2.225.40.1.0.0: Cessna 172 (unspecified)
```

Here, `unspecified` refers to the trailing zero components; the matched
classification still has a label. Unknown or ambiguous values stay numeric
without a guessed label. Applications can use `resolve_entity` directly if
they need the unresolved components or ambiguous candidates.

## Keep the authorities separate

[The RPR FOM 3.0 standard](https://cdn.ymaws.com/www.sisostandards.org/resource/resmgr/standards_products/siso-std-001.1-2025_rpr_fom.pdf#page=6)
identifies REF-010 edition 35 as the basis for its updated enumerated
datatypes. The example pins edition 35 instead of using REF-010's newest
default. The REF-010 edition is independent of the Python package version.

Use Annex A for the RPR datatype, its enum literals and wire layout. Use
REF-010 for descriptive context or to cross-check tables that Annex A maps
to an explicit REF-010 UID. The tests check one such mapping:
`EntityKindEnum8` → UID 7 → `Platform`. This is not a crosswalk of every RPR
enumeration; do not substitute a newer REF-010 edition or use documentation
labels to rewrite wire values.
