# RPR3 codec reference

Use the [catalog guide](using-the-catalog.md) to find a class or datatype.
For a known type, start with its named record. When the type comes from a
configuration file or a user, resolve it through the registry.

- [Find a Python codec](#resolve-a-datatype) or [inspect the catalog from a terminal](#find-a-class-or-start-from-a-template)
- [Reuse a Python buffer](#encode-into-an-existing-python-buffer)
- [Check wire sizes and numeric behavior](#typed-codec-details)
- [Use scalar and array codecs](#scalars-and-arrays) or [dynamic codecs](#registry-keyed-recursive-wire-codecs)
- [Build a C or C++ application](native.md)
- [Trace a declaration to XML](#ordered-xml-projection)

Run tool commands from the checkout. Generator checks require the
[pinned source archive](verification.md#regenerate-everything).

## Resolve a datatype

In Python, search by part of a name, then resolve an exact datatype name
or registry key. The result tells you which named API is available and can
also encode and decode ordered tuples directly.

```python
from rpr_fom.rpr3 import Location, registry

matches = registry.search("location", kind="fixed_record")
datatype = registry.datatype("LocationStruct")
assert datatype.entry in matches
assert datatype.key == "fixed_record:LocationStruct"
assert datatype.python_type is Location
assert datatype.wire_size == 24
assert [field.name for field in datatype.fields] == ["X", "Y", "Z"]

wire = datatype.encode((1.0, -2.0, 3.0))
assert datatype.decode(wire) == (1.0, -2.0, 3.0)
point = Location(1.0, -2.0, 3.0)
assert datatype.encode(point) == wire
assert datatype.decode_typed(wire) == point
```

See [datatype discovery and diagnostics](using-the-catalog.md#discover-a-python-codec)
for arrays, enums and types without a dedicated codec.

If you start with a class and member name, resolve the member directly.
This example finds an attribute inherited by Aircraft. The named API uses
the original XML field names, including inside nested records.

```python
from rpr_fom.rpr3 import registry

aircraft = registry.object_class("Aircraft")
identity = aircraft.attribute("EntityIdentifier")
wire = bytes.fromhex("000100020003")
value = identity.decode_named(wire)
assert value == {
    "FederateIdentifier": {"SiteID": 1, "ApplicationID": 2},
    "EntityNumber": 3,
}
assert identity.encode_named(value) == wire
assert identity.decode(wire) == ((1, 2), 3)
```

For member metadata including the declaring class, use
`registry.find_class_member` in Python or `rpr3::registry::find_class_member`
from `<rpr3/registry.hpp>` in C++.

To construct a record from scratch, use its XML field names. Validation
checks the shape and wire representation. Your application still chooses a
meaningful combination of classification codes.

```python
from rpr_fom.rpr3 import registry

entity = registry.object_class("Aircraft").attribute("EntityType")
value = entity.new()
assert isinstance(value, dict)
value.update(EntityKind=1, Domain=2, CountryCode=225)
entity.validate(value)
wire = entity.encode_named(value)
assert wire.hex() == "010200e100000000"
```

## Decode and re-encode a location

Use a named record when it suits your code. Use `dynamic` when the type is
chosen at runtime or has no dedicated record API. Both routes produce the
same bytes for the same value. Here is one `LocationStruct` round trip:

```python
from rpr_fom.rpr3 import Location, dynamic, registry

key = "fixed_record:LocationStruct"
assert [field.name for field in registry.children(key)] == ["X", "Y", "Z"]

wire = bytes.fromhex("3ff0000000000000 c000000000000000 4008000000000000")
location = Location.decode(wire)
assert location == Location(x_m=1.0, y_m=-2.0, z_m=3.0)
assert location.encode() == wire

# The registry-keyed API uses fields in declaration order.
assert dynamic.decode(key, memoryview(wire)) == (1.0, -2.0, 3.0)
assert dynamic.encode(key, (1.0, -2.0, 3.0)) == wire
```

## Find a class or start from a template

```sh
python -m rpr_fom.rpr3 search Aircraft --kind object_class
python -m rpr_fom.rpr3 show Aircraft
python -m rpr_fom.rpr3 template Aircraft.EntityType > entity.json
python -m rpr_fom.rpr3 decode Aircraft.EntityType 010200e103040506 --labels
python -m rpr_fom.rpr3 reference > rpr3-reference.html
```

Open `rpr3-reference.html` in a browser to search the catalog offline.
Edit the JSON template to supply your own values. Templates are structural
examples. You can [request reviewed GRIM defaults](using-the-catalog.md#opt-in-grim-defaults)
separately for specific attributes and parameters.

To prepare several attributes together, select them by name. The class
encoder returns one hexadecimal value per attribute. Each value can be
decoded or inspected independently.

```sh
python -m rpr_fom.rpr3 template Aircraft --member EntityIdentifier --member EntityType > aircraft.json
python -m rpr_fom.rpr3 schema Aircraft > aircraft.schema.json
python -m rpr_fom.rpr3 validate Aircraft --file aircraft.json
python -m rpr_fom.rpr3 encode Aircraft --file aircraft.json
```

See the [catalog guide](using-the-catalog.md#work-with-several-members)
for editor setup, Python examples and validation diagnostics.

## Encode into an existing Python buffer

For a single fixed-width record, choose whether to supply the storage.

```python
from rpr_fom.rpr3 import Location

value = Location(1.0, 2.0, 3.0)
wire = value.encode()  # Immutable bytes; no caller-provided storage needed.

buffer = bytearray(128)
written = value.encode_into(buffer, offset=8)  # Byte offset; returns bytes written.
assert memoryview(buffer)[8:8 + written] == wire
```

Reuse a writable C-contiguous buffer to avoid allocating child byte strings or
copying the finished record to `bytes`. Capacity and buffer shape are checked
before writing. A bad field value may leave the target region partially written;
bytes outside the target region are untouched. This option covers the named
fixed-width records, not the variable-length arrays or the registry-driven codec.
An inherited `encode_into()` writes the schema's declared fields; overriding
`encode()` does not override it. Nested adapter values still use their
width-checked `encode()` output.

For a batch, use one `EncodeBuffer` to check the buffer once. Each write
checks its own bounds and returns a byte count. The offset defaults to zero
on every call, so advance it explicitly.

```python
from rpr_fom.rpr3 import EncodeBuffer, Location, Orientation

point = Location(1, 2, 3)
angles = Orientation(0, 0.5, 1)
storage = bytearray(point.wire_size + angles.wire_size)
with EncodeBuffer(storage) as writer:
    offset = writer.write(point)
    writer.write(angles, offset=offset)
assert storage == point.encode() + angles.encode()
```

The writer holds a view that can prevent resizing until context exit or
`close()`. For single writes, prefer `encode_into()`. See the
[batch measurements](encode-buffer-experiment.md) for the trade-offs.

## Python API visibility

Import names from a public module that exports them, such as
`from rpr_fom.rpr3.records import ClockTime` or `from rpr_fom.rpr3.enums import CountryEnum16`.
Each public module lists its supported names in `__all__`. The `rpr_fom.rpr3` subpackage
provides `DecodeError`, `EncodeBuffer`, `EntityIdentifier`, `EntityType`,
`FederateIdentifier`, `FixedRecord`, `Location` and `Orientation`.

Every package type you need to use a public signature, attribute or type alias
has a supported import path. For example, construct the `velocity` field of
`rpr_fom.rpr3.composite_records.CCone2GeomRec` with `rpr_fom.rpr3.records.CVelocityVector`.
A public re-export can provide that path even when the definition is internal.
Incompatible changes to these paths or type contracts are breaking changes.

Names outside `__all__` and modules beginning with `_` are internal.
For contributor rules, see the [Python engineering policy](../CONTRIBUTING.md#python-engineering-policy)
and [verification commands](../CONTRIBUTING.md#python-checks).

`rpr_fom.rpr3.registry.TypedValue` describes the values that can round-trip through
`Datatype.decode_typed()` and `Datatype.encode()`. A `WireRecord` provides
`encode()` and a class-level `decode()`. Each datatype still requires its
own matching record class. For programmatic errors, inspect
`DecodeError.code` or the [structured validation issues](using-the-catalog.md#fix-several-validation-errors-together)
in `registry.ValidationError.issues`. The original messages remain in `errors`.

Use `dynamic.Profile` members when selecting a wire profile. Convert a string
with `dynamic.Profile(text)` before calling a codec. Unknown profile arguments
raise `TypeError`. Registry wrappers reject mismatched declarations with
`ValueError`. Array constructors also raise `ValueError` for invalid bounds,
a variable count without a prefix or invalid record alignment.

## Typed codec details

Wire bytes are not native struct memory. Decode one value at a time, and
use the type's declared encoding: the default uses standard HLA layouts or
RPR 3.0 extensions as appropriate. Strict HLA is an explicit opt-out that
rejects extension types. A location is Cartesian meters; the containing
attribute determines its reference frame. The codec does not transform it.

Use `rpr3::Location::wire_size` (C++), `Location.wire_size` (Python),
or `RPR3_LOCATION_BYTES` from `<rpr3/wire_sizes.h>` (C) to size a buffer
without constructing a record. All implemented records and the nested
federate identifier expose their standalone wire width. These widths are
not native `sizeof` values and exclude enclosing HLA alignment padding.
For registry-keyed values, use the encoded byte length; variable-width
values do not have a universal constant size for a given datatype.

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

## Scalars and arrays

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

## Generated record profile

The record generation pipeline reads the pinned Annex A archive and emits
C++ record structs and codecs (`<rpr3/records.hpp>`), C ABI declarations
(`<rpr3/cabi_records.h>`) and implementation, and typed Python records
and `RecordsCAbi` (`rpr_fom.rpr3.records`). It also emits eleven
nested geometric records and two count-prefixed arrays. The nested
types are in `<rpr3/composite_records.hpp>`,
`<rpr3/cabi_composite_records.h>`, and `rpr_fom.rpr3.composite_records`.
The array APIs are in `<rpr3/array_records.hpp>`,
`<rpr3/cabi_array_records.h>`, and `rpr_fom.rpr3.array_records`.

The native array APIs use caller-owned buffers: encoding accepts extra
capacity and leaves the unused tail intact; decoding requires one
complete array with no trailing data and checks output capacity before
writing. Counts are checked against bytes present before iterating.
The array builder is limited to fixed-width leaves aligned to at most
four octets. Use the [registry-keyed codecs](#registry-keyed-recursive-wire-codecs)
for other variable layouts and variants.
The coverage CSV distinguishes actual codecs from declarations. The
generator fails rather than guessing an unsupported selected layout.

```sh
python3 -m tools.generate_records /path/to/annex-a.zip --check
python3 -m tools.generate_catalog /path/to/annex-a.zip --check
python3 -m tools.audit_coverage /path/to/annex-a.zip --check
```

## Generated constant-width records

For fixed records whose fields resolve to scalars, fixed scalar arrays,
or other constant-width records, the XML generator adds typed values
in `<rpr3/static_records.hpp>` and `rpr_fom.rpr3.static_records`. The
Python `CODECS` mapping accepts exact registry keys. Generated record
fields use `f_` followed by the normalized XML name to avoid identifier
collisions. That does not change wire order. Both languages expose the
wire size and alignment. An enclosing record aligns each component before
writing it; the codec does not emit trailing C/C++ struct padding.
This follows the [IEEE HLA OMT wire model](https://standards.ieee.org/ieee/1516.2/3746/).
Arrays of those constant-width records are generated in
`<rpr3/static_record_arrays.hpp>` and `rpr_fom.rpr3.static_record_arrays`.
An empty counted array contains only its count. Nonempty arrays align
the first element and pad between elements, without padding the last.
The C++ API reads and writes caller-owned buffers.
These codecs do not add C ABI entry points or RTI behavior.

## Registry-keyed recursive wire codecs

For variable-width fields, nested arrays and standard HLA variant records,
use `rpr3::dynamic` in `<rpr3/dynamic.hpp>` or `rpr_fom.rpr3.dynamic`
in Python. Values are scalar or sequences: record fields are in XML
declaration order, arrays are element sequences, and a variant is
`(discriminant, payload)` or `(discriminant,)` if no alternative applies.
Use the symbolic registry to resolve member names and their order.
This is a separate API from the generated named structs and C ABI.

```python
from rpr_fom.rpr3 import dynamic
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
from rpr_fom.rpr3 import dynamic

key = "variant_record:EnvironmentRecVariantStruct"
wire = dynamic.encode(key, (655360, (1.0, 2.0, 3.0)))
value = dynamic.decode(key, wire)
```

Known alternatives must consume their entire declared payload; malformed
lengths cannot consume bytes from a following sibling. Unknown payloads
use `bytes` in Python and `Value::Opaque` in C++. This is an HLA 2010
structured codec with an RPR-specific framing profile, not a general
HLA 1.3 OMT encoder or the IEEE 1516.2-2025 extendable variant encoding.

## Full declaration registry

The pinned Annex A metadata is available in C++ as
`<rpr3/registry.hpp>` and in Python as `rpr_fom.rpr3.registry`.
It adds exact keys for every declared field, variant discriminant and
arm, enumerator, attribute, and parameter. Datatype, inheritance, and
variant-selector references point back into the same index. References
outside Annex A are marked `external_type`, not presented as imported
HLA definitions. See `docs/registry-counts.csv` for exact counts.

```python
from rpr_fom.rpr3.registry import children, find_class_member, lookup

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
python3 -m tools.generate_registry /path/to/annex-a.zip --check
```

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
from rpr_fom.rpr3.catalog import lookup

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
enumerator. Python reads the bundled schema XML on first lookup and caches the index.
C++ uses compiled tables. Both require the key prefix. The catalogue stores the exact enum value
spelling where included, not an assumed ordinal.

Verify canonical generation against the supplied original archive:

~~~sh
python3 -m tools.generate_catalog /path/to/annex-a.zip --check
~~~

Both packaged languages consume the same generated rows. The suite
checks all keys, requires sorted uniqueness, compares the C++ rows
with the packaged Python data, and rejects spelling mismatches.

## Named keys in application code

The generated C++ header `<rpr3/keys.hpp>` and Python module
`rpr_fom.rpr3.keys` expose the exact qualified object and interaction
class names. Python's values are string enums; C++ values are constexpr
string views. They hold names, not handles. The same interface exposes
named keys for the currently detailed attribute profile.

~~~cpp
#include <rpr3/keys.hpp>
constexpr auto entity_class = rpr3::keys::object_class::BaseEntity_PhysicalEntity;
~~~

~~~python
from rpr_fom.rpr3.catalog import lookup
from rpr_fom.rpr3.keys import Attribute, ObjectClass

entity_class = ObjectClass.BaseEntity_PhysicalEntity
assert entity_class.value == "HLAobjectRoot.BaseEntity.PhysicalEntity"
assert lookup(Attribute.BaseEntity_EntityIdentifier.registry_key) is not None
~~~

Each generated identifier preserves the path below the HLA root and
uses underscores between hierarchy levels. The underlying value
preserves the exact qualified FOM spelling. Generation fails on a
collision rather than inventing an alias.

## Ordered XML projection

The structural projection preserves **all 49,982 element occurrences and
2,091 XML attributes** of the 15 pinned modules, in source order within
each parent. Each local registry declaration links back to its XML
occurrences, including repeated class declarations in different modules.
Use `rpr3::projection::occurrences(key)` in C++ or
`rpr_fom.rpr3.projection.occurrences(key)` in Python. For example,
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
python3 -m tools.generate_projection /path/to/annex-a.zip --check
python3 -m tools.generate_projection /path/to/annex-a.zip \
  --include-source-values --output-root /path/to/local/projection
```

Add that directory's `include` to your C++ include path or its `src`
to Python's import path. The local output includes both reader APIs.
This represents the XML data tree, not its original serialization:
comments, namespace-prefix spellings, and formatting whitespace are
not preserved. Neither mode does RTI work or adds wire codecs.
