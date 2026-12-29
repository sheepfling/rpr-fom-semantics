# Reproduce and verify the RPR3 build

Run these commands from a source checkout. The wheel check needs no Annex
archive. Regeneration requires the pinned Annex A input. The independent
framing checks describe their additional inputs below.

## Provenance

Verified the field order and primitive representations in the supplied
[RPR FOM 3.0 Annex A](https://www.sisostandards.org/page/DataFiles),
SISO-STD-001.1-2025: RPR-Base, RPR-Foundation and RPR-Enumerations
v3.0. The exact supplied archive had SHA-256
dd93536035e254d90e6838ae7084479dbeebb0488c52d3eee681a1c162b8fbc8.
Reprinted with permission from SISO Inc. The original XML and ZIP are
not distributed with this project.

## Verify the Python wheel

Build a wheel, then run the wheel check on the resulting file:

```sh
python -m pip wheel --no-deps --wheel-dir dist .
python -m tools.check_wheel "dist/REPLACE_WITH_THE_BUILT_WHEEL.whl"
```

Replace the last argument with the actual wheel path printed by the build.
Wheel builds use a fresh staging directory so old files in `build/lib`
cannot enter the package. The check enforces a 1 MiB download budget,
checks Python modules and generated resources, and rejects unexpected
packages or duplicate entries. It then installs the
wheel into a clean temporary environment outside the checkout. It imports
`rpr_fom.rpr3` in isolated mode and exercises the installed catalogs, codecs and Aircraft example.
The native C ABI is built and installed separately by CMake.

## Regenerate everything

Python reads one compressed, schema-only copy of the 15 Annex A modules
from `src/rpr_fom/rpr3/_data/annex.xml.xz`. Regeneration keeps the XML tree
and its order, removes formatting whitespace, and marks 2,996 withheld
values (prose, contacts and images). The original archive stays local.
The first structural lookup parses the bundled XML. The process reuses
that tree for the registry, catalog, wire layouts and ordered projection.
Standalone records remain usable without loading it.

Native consumers use generated C++ tables and require no XML parser.
The two native row digests in `CMakeLists.txt` pin the complete catalog
and registry, including field order. Review changes against the locked
source before updating either digest.

Run the maintainer commands as Python modules from the repository checkout.
Regeneration needs Python 3.12+ and the Annex A ZIP or a directory of its
extracted XML modules. No network or installed package is required for it.
The checkout supplies the content lock and the default output directory.
Use `--checkout /path/to/repo` to select that input explicitly if running
from another directory with the repository on your module search path.
Use `--output-root` to choose where generated files go.

```sh
python3 -m tools.regenerate /path/to/annex-a.zip
python3 -m tools.regenerate /path/to/extracted-xml --check
```

The content lock in `docs/annex-source.json` hashes each XML file by
name and bytes, not the ZIP container, so a repack or an extracted
copy produces identical results. `--check` never writes files and
lists missing or stale outputs. A changed source is not silently
accepted. Stage a candidate outside this checkout:

```sh
python3 -m tools.regenerate /path/to/new-annex-a.zip --candidate \
  --output-root /tmp/rpr-annex-candidate
```

This prints the changed XML files and candidate content digest, and
runs all supported generators before writing any output. Compare the
staged manifest, coverage, and generated files with the current
version. To adopt a reviewed candidate deliberately, copy its
`docs/annex-source.json` into this checkout, rerun regeneration without
`--candidate`, and requalify the wire profiles and tests. New declaration
metadata is not proof of a new wire codec. A changed or unsupported
layout can require generator or profile updates before adoption.

## Independent RPR framing qualification

Source qualification uses the official **2025** Annex B archive separately
from the normative Annex A generator. The audit pins both the archive and the
OMT member hashes, compares the prefix order and padding for all 13
definitions, checks the 1516-2010 monolithic declarations against the
normative registry, and builds narrow and nested-sibling examples from
the OMT. The 1516-2000 projection adds one Mode S no-data placeholder,
which is not imported into normative 1516-2010 semantics. Example values
are synthetic; no raw SISO files are included.

Use the same Python environment where you installed `rpr-fom-semantics` in the
[quickstart](../README.md#install-the-python-package):

```sh
python3 -m tools.check_annex_b_rpr3 /path/to/2025-annex-b.zip \
  --library /path/to/librpr3_cabi.dylib
```

The supplied Annex B is an informative layout, not an independently captured
runtime trace. Codec testing against a separate implementation remains a
different check, with an explicit input interface below.

With the Python package installed, supply a JSON bundle with `schema: "rpr-wire-witness-v1"` and a
`vectors` array. Each item has `id`, `key`, `source` (encoder name and
version or capture provenance), `expected` (ordered semantic inputs),
and `wire_hex`. Represent opaque semantic bytes as
`{"opaque_hex": "..."}`. For example, a **synthetic illustration** of
the input format (not independent evidence):

```json
{
  "schema": "rpr-wire-witness-v1",
  "vectors": [{
    "id": "synthetic-narrow",
    "key": "variant_record:AttachedOrArticulatedPartParameterTypeVariantStruct",
    "source": "handwritten test, not vendor verification",
    "expected": [0, [2309737967, 66]],
    "wire_hex": "000000000500000089abcdef42"
  }]
}
```

```sh
python3 -m tools.check_rpr_witnesses /path/to/vendor-witness.json \
  --library /path/to/librpr3_cabi.dylib
```

The check compares both semantics and exact bytes, and reports missing
cases separately from mismatches. The tool does not verify source
provenance or certify interoperation. Independent vendor-byte comparison
is not yet verified.

For source archives, CMake package version discovery, and release rehearsals, see
[Build Python and C++ from the same version](releasing.md).

## What the checks establish

The [per-module audit](coverage.md) and [machine-readable
datatype ledger](datatypes.csv) include all 15 Annex A modules and
all 710 datatype declarations, not just the implementation profile.
Distinguish inventory coverage from detailed semantics, cross-language
representation, and interoperability evidence.

1. **Annex A inputs:** pin provenance and verify the declaration inventory
   and member counts. Audit Annex A dispositions without inferring missing
   behavior or wire layout from a declaration name.
2. **Neutral value and member contracts:** confirm field ordering, types,
   cardinality, enum literals, unit/frame conventions and unknown values.
   Resolve references before expanding codecs. Do not mistake a nested
   record codec for a complete attribute codec.
3. **Wire and ABI qualification:** the catalog tests cover all 710 datatypes,
   including malformed inputs and alignment cases. Installed C and C++
   consumer checks cover Linux, macOS and Windows. Independent vendor byte evidence
   remains separate from these tests.
4. **Behavioral evidence:** separately read the applicable published
   [GRIM](https://www.sisostandards.org/page/StandardsProducts) and track
   reference implementation or RTI interoperability evidence only where
   actually available. Annex B examples are informative, not authority
   to fill in missing normative behavior.

Reproduce the audit with
`python3 -m tools.audit_coverage /path/to/annex-a.zip --check`.
