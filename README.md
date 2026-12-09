# RPR FOM 3.0 Semantics

An independent C++23 and typed Python toolkit for RPR FOM 3.0
(SISO-STD-001.1-2025). It does not depend on an RTI. A C++ object and a Python object have the same
fields and encode to the same standalone record bytes. They do not share
a compiler ABI or expose C++ memory layouts as a protocol.

| Value | Meaning | Scope of this alpha |
| --- | --- | --- |
| EntityIdentifier | Nested federate identifier (site and application) plus entity number | Preserve all three unsigned 16-bit values, including symbolic values. An exercise/federation scope belongs outside the record; do not use the triple as a globally unique key. |
| EntityType | The seven numeric classification fields | Preserve the country and classification codes exactly, including unrecognized values. Resolving them into names needs a separate, versioned vocabulary. |
| Orientation | Z/Y/X Euler-angle fields Psi, Theta, Phi in radians, encoded as binary32 | No axis wrapping, quaternion conversion, or reference-frame inference. Python rounds once to binary32. |
| Location | Three Cartesian coordinates in meters | Preserve the axes and numeric values. The containing field/use determines the reference system. Encoding does not silently convert world and relative frames. No finite-only policy is imposed by the wire codec. |

These codecs accept exactly one standalone record at offset zero. They
do not parse an RTI callback, publish an object, implement Spatial or dead
reckoning, or infer entity identity from an RTI handle. In particular,
Location is a record used within Spatial, not a substitute for a complete
Spatial attribute. No RTI, DIS transport, PHOS, or Petrova dependency.
This is not a claim of whole-FOM coverage or RTI conformance.

Start with the [catalog and codec guide](docs/using-the-catalog.md) to find a
record or enum, choose the right API, and round-trip its bytes.

## Try it

The Python distribution is named `siso-rpr3`; the import is still `rpr3`.
The CMake package remains `rpr3_semantics`.

~~~python
from rpr3 import EntityIdentifier

observed = EntityIdentifier.decode(bytes.fromhex("000100020003"))
assert observed.federate.site_id == 1
assert observed.federate.application_id == 2
assert observed.entity_number == 3
assert observed.encode().hex() == "000100020003"
~~~

~~~cpp
#include <rpr3/semantics.hpp>

int main() {
    const auto bytes = rpr3::encode(rpr3::EntityIdentifier{
        .federate = {.site_id = 1, .application_id = 2},
        .entity_number = 3,
    });
    const auto observed = rpr3::decode_entity_identifier(bytes);
    return observed && observed->federate.site_id == 1 ? 0 : 1;
}
~~~

~~~sh
cmake -S . -B build/native
cmake --build build/native
ctest --test-dir build/native --output-on-failure
cmake --install build/native --prefix build/installed

python3 -m pip install .
python3 -m unittest discover -s tests -v

# Optional evidence check; use the caller-supplied original ZIP.
python3 tools/check_annex.py /path/to/annex-a.zip
~~~

C++ consumers use find_package(rpr3_semantics CONFIG REQUIRED) and
link rpr3::semantics. Python has no runtime dependencies. Both suites
consume the same independently specified hex vectors, including the
unsigned high-bit cases and a signed-zero coordinate. C++ encoders
return fixed-size byte arrays directly and are `noexcept`. Decoding a
variable-size buffer still reports a wrong length; the C ABI also checks
for null arguments.

Use `rpr3::Location::wire_size` (C++), `Location.wire_size` (Python),
or `RPR3_LOCATION_BYTES` from `<rpr3/wire_sizes.h>` (C) to size a buffer
without constructing a record. All implemented records and the nested
federate identifier expose their standalone wire width. These widths are
not native `sizeof` values and exclude enclosing HLA alignment padding.
Catalog-only types have no size API yet; variable-sized records will need
a value-dependent encoded size rather than a constant.

C++ integer-only records use defaulted `<=>`: declaration-order
lexicographic comparison and generated equality operators. This is field
ordering, not a cross-clock time comparison. Records with floats
(including nested floats) only expose fieldwise equality. NaNs compare
unequal, and signed zeros compare equal; this is not wire-byte identity.
Sorting floating records requires a caller-chosen key and NaN policy.

Location and orientation wire codecs do not impose a finite-only policy.
Applications can check finite geometry separately. Python orientation
construction and the generated Python C ABI wrappers use the same binary32
narrowing as the wire codec. A value too large for binary32 can still raise
`OverflowError`; NaN and infinity are accepted. The tested NaN examples
are quiet NaNs; use the original bytes for exact opaque forwarding,
especially for signaling NaNs that Python float conversion may quiet.

Python decoders take a `collections.abc.Buffer`: `bytes`, `bytearray`,
and contiguous `memoryview` slices all work. Lengths and offsets count bytes
even for views with wider elements. Pure-Python decoding reads the buffer
without copying the input; the ctypes adapter copies input into native
storage. Non-C-contiguous views raise
`DecodeError("non_contiguous_buffer")`. Standalone decoders still require
the exact encoded length; slice an enclosing packet before decoding.

## Generated record profile

`tools/generate_records.py` reads the pinned Annex A archive and emits
C++ record structs and codecs (`<rpr3/records.hpp>`), C ABI declarations
(`<rpr3/cabi_records.h>`) and implementation, and typed Python records
and `RecordsCAbi` (`rpr3.records`). It also emits eleven
nested geometric records and two count-prefixed arrays. The nested
types are in `<rpr3/composite_records.hpp>`,
`<rpr3/cabi_composite_records.h>`, and `rpr3.composite_records`.
The array APIs are in `<rpr3/array_records.hpp>`,
`<rpr3/cabi_array_records.h>`, and `rpr3.array_records`.

The native array APIs use caller-owned buffers: encoding accepts extra
capacity and leaves the unused tail intact; decoding requires one
complete array with no trailing data and checks output capacity before
writing. Counts are checked against bytes present before iterating.
The array builder is limited to fixed-width leaves aligned to at most
four octets. Other variable layouts and variants are not implemented.
The coverage CSV distinguishes actual codecs from declarations. The
generator fails rather than guessing an unsupported selected layout.

```sh
python3 tools/generate_records.py /path/to/annex-a.zip --check
python3 tools/generate_catalog.py /path/to/annex-a.zip --check
python3 tools/audit_coverage.py /path/to/annex-a.zip --check
```

## Provenance

Verified the field order and primitive representations in the supplied
[RPR FOM 3.0 Annex A](https://www.sisostandards.org/page/DataFiles),
SISO-STD-001.1-2025: RPR-Base, RPR-Foundation and RPR-Enumerations
v3.0. The exact supplied archive had SHA-256
dd93536035e254d90e6838ae7084479dbeebb0488c52d3eee681a1c162b8fbc8.
Reprinted with permission from SISO Inc. The original XML and ZIP are
not distributed with this project.

The next useful layer is a noncombat object snapshot facade: scoped
identity and typed optional attributes, with explicit reference frames and
per-attribute validity. It should preserve omission rather than filling
a zero, and keep any future gateway or RTI adapter separate.

## Full declaration registry

The pinned Annex A metadata is available in C++ as
`<rpr3/registry.hpp>` and in Python as `rpr3.registry`.
It adds exact keys for every declared field, variant discriminant and
arm, enumerator, attribute, and parameter. Datatype, inheritance, and
variant-selector references point back into the same index. References
outside Annex A are marked `external_type`, not presented as imported
HLA definitions. See `docs/registry-counts.csv` for exact counts.

```python
from rpr3.registry import children, find_class_member, lookup

location = lookup("fixed_record:LocationStruct")
fields = children(location.key) if location else ()
aircraft = "object_class:HLAobjectRoot.BaseEntity.PhysicalEntity.Platform.Aircraft"
identity = find_class_member(aircraft, "EntityIdentifier")
```

The C++ functions `lookup`, `children`, and `find_class_member` have
the same exact-key behavior. Direct children preserve source order
for fields and other members; nested classes sort by key. An inherited
lookup returns the original declaring entry. The registry does not
resolve RTI handles or generate behavior. The codec label identifies a
named API, not whether a datatype has a registry-keyed codec.

```sh
python3 tools/generate_registry.py /path/to/annex-a.zip --check
```

## Generated constant-width records

For fixed records whose fields resolve to scalars, fixed scalar arrays,
or other constant-width records, the XML generator adds typed values
in `<rpr3/static_records.hpp>` and `rpr3.static_records`. The
Python `CODECS` mapping accepts exact registry keys. Generated record
fields use `f_` followed by the normalized XML name to avoid identifier
collisions. That does not change wire order. Both languages expose the
wire size and alignment. An enclosing record aligns each component before
writing it; the codec does not emit trailing C/C++ struct padding.
This follows the [IEEE HLA OMT wire model](https://standards.ieee.org/ieee/1516.2/3746/).
Arrays of those constant-width records are generated in
`<rpr3/static_record_arrays.hpp>` and `rpr3.static_record_arrays`.
An empty counted array contains only its count. Nonempty arrays align
the first element and pad between elements, without padding the last.
The C++ API reads and writes caller-owned buffers.
These codecs do not add C ABI entry points or RTI behavior.

## Registry-keyed recursive wire codecs

For variable-width fields, nested arrays and standard HLA variant records,
use `rpr3::dynamic` in `<rpr3/dynamic.hpp>` or `rpr3.dynamic`
in Python. Values are scalar or sequences: record fields are in XML
declaration order, arrays are element sequences, and a variant is
`(discriminant, payload)` or `(discriminant,)` if no alternative applies.
Use the symbolic registry to resolve member names and their order.
This is a separate API from the generated named structs and C ABI.

```python
from rpr3 import dynamic
key = "variant_record:StationNameLocationVariantStruct"
wire = dynamic.encode(key, (15, (1.0, -2.0)))
assert dynamic.decode(key, memoryview(wire)) == (15, (1.0, -2.0))
```

The recursive profile uses the [IEEE 1516.2-2010 OMT](https://standards.ieee.org/ieee/1516.2/3746/)
§4.13.9 layouts and the signed integer time representation specified in the
[RPR 3.0 GRIM](https://cdn.ymaws.com/www.sisostandards.org/resource/resmgr/standards_products/siso-std-001-2025_grim_rpr_f.pdf)
§6.8. Decoders check count bounds, exact byte length, and a configurable
value-tree budget. Encoders write zero padding; decoders ignore padding
bytes. Byte-for-byte tests use canonical zero padding.

### RPR FOM 3.0 extended-variant profile

The default in Python and C++ follows Annex A for all 710 datatypes:
standard HLA encodings where declared, and RPR 3.0 extensions where
declared. The 674 standard types have identical wire bytes under both
profiles. Opt out with `Profile.STRICT_HLA` (Python) or
`Profile::strict_hla` (C++); this rejects the 36 declarations listed in
`docs/dynamic-profile-required.csv`, including types that nest an extension.

C calls always take an explicit selector: pass `RPR3_PROFILE_DEFAULT`
(an alias for `RPR3_PROFILE_RPR_3_0`, value 1), or
`RPR3_PROFILE_STRICT_HLA` (value 0) to opt out. Only 0 and 1 are accepted.
The selector is an API argument, not part of the wire format.

| Wire decision | Evidence |
| --- | --- |
| Read the big-endian unsigned 32-bit length immediately after the discriminator. | GRIM §6.9.5.1 and all 13 extended-variant definitions in the RPR 3.0 Annex B HLA 1.3 OMT. |
| Place padding **after** the length, with a record-specific count. | Annex B shows 0, 1, 2 or 3 octets. Narrow tags do not acquire padding ahead of the length. |
| Keep the alternative strictly inside the declared length. | GRIM §6.9.5.1 counts the alternative bytes. Unknown selectors preserve those bytes without interpreting them. |
| Align enclosing records and array siblings separately from the prefix. | HLA 2010 record and array rules; the profile's variant alignment is informed by Annex B's enclosing fields and explicit padding. A Grid Data array provides a source-derived sibling check. |

```python
from rpr3 import dynamic

key = "variant_record:EnvironmentRecVariantStruct"
wire = dynamic.encode(key, (655360, (1.0, 2.0, 3.0)))
value = dynamic.decode(key, wire)
```

Known alternatives must consume their entire declared payload; malformed
lengths cannot consume bytes from a following sibling. Unknown payloads
use `bytes` in Python and `Value::Opaque` in C++. This is an HLA 2010
structured codec with an RPR-specific framing profile, not a general
HLA 1.3 OMT encoder or the IEEE 1516.2-2025 extendable variant encoding.

## Full catalog C ABI

Include `<rpr3/catalog_cabi.h>` and link `rpr3::cabi`. The XML generator
exports a named C descriptor such as `rpr3_type_fixed_record_LocationStruct`
for each Annex A datatype and member-ordinal constants such as
`rpr3_field_LocationStruct_X`. All 710 use `rpr3_catalog_encode` and
`rpr3_catalog_decode`. They share a plain, caller-owned semantic value tree:
typed scalar nodes, preorder sequence nodes, and an opaque byte arena. It
is not the wire layout. Use zero capacities to obtain required sizes, then
pass buffers. Capacity failures never partly fill the buffers.

The existing field-specific C ABI structs and fast paths are unchanged.
The catalog C ABI does not duplicate all record structures as separate
field-specific C layouts. Python callers can pass semantic values through
the same ABI, for example:

```python
from pathlib import Path
from rpr3.catalog_cabi import CatalogCAbi

native = CatalogCAbi(Path("/path/to/librpr3_cabi.dylib"))
key = "fixed_record:LocationStruct"
wire = native.encode(key, (1.0, 2.0, 3.0))
assert native.decode(key, wire) == (1.0, 2.0, 3.0)
```

## Independent RPR framing qualification

Source qualification uses the official **2025** Annex B archive separately
from the normative Annex A generator. The audit pins both the archive and the
OMT member hashes, compares the prefix order and padding for all 13
definitions, checks the 1516-2010 monolithic declarations against the
normative registry, and builds narrow and nested-sibling examples from
the OMT. The 1516-2000 projection adds one Mode S no-data placeholder,
which is not imported into normative 1516-2010 semantics. Example values
are synthetic; no raw SISO files are included.

```sh
PYTHONPATH=src python3 tools/check_annex_b_rpr3.py /path/to/2025-annex-b.zip \
  --library /path/to/librpr3_cabi.dylib
```

The supplied Annex B is an informative layout, not an independently captured
runtime trace. Codec testing against a separate implementation remains a
different check, with an explicit input interface below.

Supply a JSON bundle with `schema: "rpr-wire-witness-v1"` and a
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
PYTHONPATH=src python3 tools/check_rpr_witnesses.py /path/to/vendor-witness.json \
  --library /path/to/librpr3_cabi.dylib
```

The check compares both semantics and exact bytes, and reports missing
cases separately from mismatches. The tool does not verify source
provenance or certify interoperation. Independent vendor-byte comparison
is not yet verified.

For source archives, CMake package version discovery, and release rehearsals, see
[Build Python and C++ from the same version](docs/releasing.md).

## Verify the Python wheel

Build a wheel, then run the wheel check on the resulting file:

```sh
python -m pip wheel --no-deps --wheel-dir dist .
python tools/check_wheel.py dist/siso_rpr3-0.1.0a1-py3-none-any.whl
```

The check verifies the generated resources in the archive and installs the
wheel into a clean temporary environment outside the checkout. It imports
`rpr3` in isolated mode and exercises the installed catalogs and codecs.
The native C ABI is built and installed separately by CMake.

## Regenerate everything

The XML generator also emits standalone scalar wire codecs for all Annex A
basic, simple and enumerated datatypes (481), plus tests for every enum
literal. In C++, include `<rpr3/scalars.hpp>` and use, for example,
`rpr3::scalars::Float32{.value = 1.0f}.encode()`. In Python,
`scalars.codecs()["simple:Float32"].encode(1.0)` uses the same wire layout.
These APIs preserve values that fit the wire representation without validating
enum membership or adding a finite-only policy. This is separate from the C ABI
record/array profile; no RTI behavior is provided.

For arrays whose elements are Annex A scalars or the HLA ASCII, byte, or
UTF-16 code-unit primitives, C++ provides
`<rpr3/scalar_arrays.hpp>` and Python provides `scalar_arrays.codecs()`.
The generated declarations enforce fixed counts or declared count ranges.
Counted arrays use a four-byte big-endian count; fixed arrays omit it.
C++ uses caller-owned, nonoverlapping buffers and provides `encoded_size`
and `decoded_count` before a write. Standalone decoding rejects truncated
or trailing bytes. Arrays of nested types use their separate record-array profile.

Use Python 3.12+ and a copy of the Annex A ZIP or a directory of its
extracted XML modules. No network or external package is required:

```sh
python3 tools/regenerate.py /path/to/annex-a.zip
python3 tools/regenerate.py /path/to/extracted-xml --check
```

The content lock in `docs/annex-source.json` hashes each XML file by
name and bytes, not the ZIP container, so a repack or an extracted
copy produces identical results. `--check` never writes files and
lists missing or stale outputs. A changed source is not silently
accepted. Stage a candidate outside this checkout:

```sh
python3 tools/regenerate.py /path/to/new-annex-a.zip --candidate \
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

## Ordered XML projection

The structural projection preserves **all 49,982 element occurrences and
2,091 XML attributes** of the 15 pinned modules, in source order within
each parent. Each local registry declaration links back to its XML
occurrences, including repeated class declarations in different modules.
Use `rpr3::projection::occurrences(key)` in C++ or
`rpr3.projection.occurrences(key)` in Python. For example,
the node for `attribute:HLAobjectRoot.BaseEntity.EntityIdentifier` has
children for `dataType`, `transportation`, `order`, and other
declared properties. `lookup_module` also exposes non-registry
sections such as module identification, switches, notes, and time/tag
representations.

The checked-in projection omits prose, point-of-contact values, and
embedded image payloads; those nodes explicitly report `withheld`
instead of masquerading as empty. The original archive is not bundled.
To generate a private copy that retains all non-whitespace element
text from your own input, place it **outside the checkout**:

```sh
python3 tools/generate_projection.py /path/to/annex-a.zip --check
python3 tools/generate_projection.py /path/to/annex-a.zip \
  --include-source-values --output-root /path/to/local/projection
```

Add that directory's `include` to your C++ include path or its `src`
to Python's import path. The local output includes both reader APIs.
This represents the XML data tree, not its original serialization:
comments, namespace-prefix spellings, and formatting whitespace are
not preserved. Neither mode does RTI work or adds wire codecs.

## Declaration catalog and symbolic names

The generated symbol catalog has **1,238 exact keys** from the pinned Annex A.
It indexes all 15 modules and **710 datatype declarations**, including
141 fixed and 19 variant records, plus 95 object class names and
100 interaction class names. Repeated class paths retain all contributing
modules; that is not a claim that a module owns the class.

The catalog is an inventory, not a compiler for the FOM. It includes
member-to-type lookups for a selected neutral record and attribute
profile and numeric literals for the country and dead-reckoning
enumerations. Other declarations are name-only: no interaction parameter
bindings, schemas for sensitive behaviors, or motion algorithms are
generated. Only the four existing standalone codecs are marked
`standalone`; a catalog hit does not mean it can be decoded or published.

~~~python
from rpr3.catalog import lookup

record = lookup("fixed_record:LocationStruct")
assert record is not None and record.codec == "standalone"
member = lookup("field:LocationStruct.X")
assert member is not None and member.detail == "MeterFloat64"
assert lookup("fixed_record:locationstruct") is None
~~~

~~~cpp
#include <rpr3/catalog.hpp>

static_assert(rpr3::catalog::lookup("fixed_record:LocationStruct")->codec == "standalone");
~~~

Use fully qualified, case-sensitive keys. The prefix distinguishes module,
object class, interaction class, datatype kind, field, attribute, and
enumerator. Runtime lookup does not load XML and does not accept a bare
name by guessing its kind. The catalogue stores the exact enum value
spelling where included, not an assumed ordinal.

Verify canonical generation against the supplied original archive:

~~~sh
python3 tools/generate_catalog.py /path/to/annex-a.zip --check
~~~

Both packaged languages consume the same generated rows. The suite
checks all keys, requires sorted uniqueness, compares the C++ rows
with the packaged Python data, and rejects spelling mismatches.

## Passing actual records across the C ABI

The installed shared library exports the C interface in
[include/rpr3/cabi.h](include/rpr3/cabi.h). Consumers see ordinary C
structs and fixed-width status codes, not C++ classes, templates,
exceptions or pointers to library-owned memory. Each function uses
caller-owned record and byte buffers; output is unchanged on failure.
Do not write the native struct memory onto a network transport. The
separate big-endian codec defines bytes and deliberately does not depend
on host layout.

C gets its own compilation and linking test. Python's optional ctypes
bridge mirrors the C records (CFederateIdentifier, CEntityIdentifier,
CEntityType, CLocation, COrientation), passes pointers, and returns the typed Python
domain objects. No native library is loaded merely by importing the
package. Build/install the shared library for the target OS and supply
its path explicitly:

~~~python
from pathlib import Path
from rpr3 import EntityIdentifier, FederateIdentifier
from rpr3.cabi import CAbi

abi = CAbi(Path("build/native/librpr3_cabi.dylib"))  # macOS example
value = EntityIdentifier(FederateIdentifier(1, 2), 3)
encoded = abi.encode(value)
assert abi.decode_entity_identifier(encoded) == value
assert encoded == value.encode()
~~~

Installed CMake clients link rpr3::cabi. A pure Python installation can
use the semantic records and byte codecs with no dependency on the
shared library; the wheel does not bundle native binaries. The ABI
covers the four records above, not every catalog entry.

~~~sh
RPR3_CABI_LIBRARY="$PWD/build/native/librpr3_cabi.dylib" \
  python3 -m unittest discover -s tests -v
~~~

The C ABI and Python bridge have been tested on macOS arm64. Linux and
Windows native compilation, DLL loading, and RTI interoperability remain
unverified. Only pass correctly aligned C record pointers; the functions
are not a way to validate arbitrary pointers.


## Closure ledger

The [per-module audit](docs/coverage.md) and [machine-readable
datatype ledger](docs/datatypes.csv) include all 15 Annex A modules and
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
3. **Wire and ABI qualification:** require independent vectors, malformed
   input cases, alignment/padding checks, and installed C/C++/Python
   agreement. Extend the current macOS evidence to Linux and Windows.
4. **Behavioral evidence:** separately read the applicable published
   [GRIM](https://www.sisostandards.org/page/StandardsProducts) and track
   reference implementation or RTI interoperability evidence only where
   actually available. Annex B examples are informative, not authority
   to fill in missing normative behavior.

Reproduce the audit with
`python3 tools/audit_coverage.py /path/to/annex-a.zip --check`.


## Named keys in application code

The generated C++ header rpr3/keys.hpp and Python module
rpr3.keys expose the exact qualified object and interaction
class names. Python's values are string enums; C++ values are constexpr
string views. They hold names, not handles. The same interface exposes
named keys for the currently detailed attribute profile.

~~~cpp
#include <rpr3/keys.hpp>
constexpr auto entity_class = rpr3::keys::object_class::BaseEntity_PhysicalEntity;
~~~

~~~python
from rpr3.catalog import lookup
from rpr3.keys import Attribute, ObjectClass

entity_class = ObjectClass.BaseEntity_PhysicalEntity
assert entity_class.value == "HLAobjectRoot.BaseEntity.PhysicalEntity"
assert lookup(Attribute.BaseEntity_EntityIdentifier.registry_key) is not None
~~~

Each generated identifier preserves the path below the HLA root and
uses underscores between hierarchy levels. The underlying value
preserves the exact qualified FOM spelling. Generation fails on a
collision rather than inventing an alias.
