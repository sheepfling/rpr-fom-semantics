# Find, inspect, and encode an RPR FOM 3.0 datatype

| I want to… | Start here |
| --- | --- |
| Find every declared datatype and where it came from | [Datatype inventory](datatypes.csv), then `rpr_fom.rpr3.registry` or `<rpr3/registry.hpp>` |
| Find a record's field order, an enum's named values, or a class's members | Look up the exact registry key, then call `children`; use `find_class_member` for inherited class members |
| Use a named scalar or record in code | See [named record profiles](codecs.md#generated-constant-width-records) and [scalar codecs](codecs.md#scalars-and-arrays) |
| Encode by name, including types without a dedicated struct | Python `rpr_fom.rpr3.dynamic` or C++ `<rpr3/dynamic.hpp>` |
| Call the native codecs across languages | [Catalog C ABI](native.md#full-catalog-c-abi) |
| Attach a human-readable label to a decoded entity type | [Optional REF-010 example](ref010-interop.md) |
| See how a declaration appears in the original XML modules | [Ordered XML projection](codecs.md#ordered-xml-projection) |

The registry describes the schema; the XML projection preserves where and how
it was declared; the codec reads and writes the wire bytes. None is an RTI.
All 710 Annex A datatypes have registry-keyed codecs under the default RPR
profile. The inventory's `declaration_only` label means no dedicated named
codec in that inventory, not that the registry-keyed codec is unavailable.

## Find a declaration

`registry.search_catalog("Aircraft")` searches datatypes, classes, attributes
and parameters by case-insensitive substring. Exact local names sort first.
Searching for `Aircraft.EntityType` also finds inherited attributes and
returns the declaring entry. A misspelling such as `Aircraft.EntityTyp`
in `show` or `resolve` produces a suggestion without selecting a match.
Use `registry.resolve("Aircraft.EntityType")` for the declaring entry of an
inherited attribute. Exact resolution accepts case-sensitive short names,
qualified names and full registry keys. An ambiguous name such as
`PercentComplete` raises `ValueError` listing the possible keys.

```sh
python -m rpr_fom.rpr3 search PercentComplete
python -m rpr_fom.rpr3 show ArealObject.PercentComplete
python -m rpr_fom.rpr3 show AcknowledgeR.OriginatingEntity
```

## Discover a Python codec

Use `registry.search("location")` to list datatypes whose key contains the
text, ignoring case. Pass `kind="array"` to narrow the results or use
`registry.search("")` to list all 710 Annex A datatypes in key order.
The five external HLA wire helpers in `dynamic.supported_keys()` are outside
this inventory.

Use `registry.datatype(name)` for an exact, case-sensitive name or full key.
Unknown names raise `KeyError`. Ambiguous names require a full key.
Use `registry.lookup(key)` for exact lookup of any declaration, including
classes, members and fields. It still returns `None` for a missing key.

| Property | What it provides |
| --- | --- |
| `entry` and `key` | Registry metadata and the full codec key |
| `fields` | Fixed-record fields in wire order, empty for other kinds |
| `wire_size` | Fixed byte count, or `None` when the size depends on the value |
| `python_type` | A named record, array wrapper or enum class when available |
| `named_codec` | A dedicated record or array class, scalar or array codec object, or `None` |
| `wire_alignment` and `requires_rpr` | Alignment in bytes and whether strict HLA rejects this layout |
| `element` and `count_bounds` | Array element declaration and inclusive `CountBounds.minimum` and `CountBounds.maximum` limits. Bounds still unpack as a pair |
| `enum_values` | Original enum labels mapped to integers |
| `discriminant` and `alternatives` | Variant selector declaration and numeric selector-to-arm mapping |

### Choose a representation

- `decode(wire)` returns the dynamic representation with numeric enum values
  and ordered tuples. `encode(value)` accepts this format or the matching
  typed value.
- `decode_named(wire)` and `encode_named(value)` use dictionaries for records
  and variants, tuples or lists for arrays and numbers for scalar values. Field names
  must match the XML exactly. Dictionary order is immaterial.
- `decode_typed(wire)` uses the dedicated codec. Known enums become enum
  members and unknown values remain integers. Record arrays return a tuple
  of records or the dedicated array wrapper. A type without a dedicated
  codec raises `LookupError`. Use `decode_named` for those types.

These methods accept `profile` and `node_limit`. Typed record conversions
also run the dynamic decoder to check limits and profile compatibility.
For a direct typed fast path use the record class's own `decode` and `encode`.

```python
from rpr_fom.rpr3 import registry, scalars
from rpr_fom.rpr3.enums import CountryEnum16

country = registry.datatype("enum:CountryEnum16")
assert country.python_type is CountryEnum16
codec = country.named_codec
assert isinstance(codec, scalars.Scalar)
assert codec.encode(1) == country.encode(1)

variant = registry.datatype("StationNameLocationVariantStruct")
assert variant.named_codec is None
value = (15, (1.0, -2.0))
assert variant.decode(variant.encode(value)) == value
```

### Construct and validate named JSON

`new()` returns a fresh example using zero for simple numbers, zero or the
first declared value for enums, and the minimum element count for arrays.
Variants select their first declared arm when available. Pass a numeric
`selector` to choose a different arm. An unknown extended selector uses an
empty hexadecimal payload. These choices are editable placeholders.

`validate(value)` checks a named value without constructing a wire message.
It verifies field sets, scalar representability, array counts, variant shape,
profile and node budget. It permits unknown enum numbers that fit their wire
type. It does not check domain constraints such as whether a country code
and platform classification describe a real entity.

```python
import json
from rpr_fom.rpr3 import registry

target = registry.object_class("Aircraft").attribute("EntityType")
wire = bytes.fromhex("010200e103040506")
data = target.decode_named(wire, labels=True, json_safe=True)
restored = json.loads(json.dumps(data, allow_nan=False))
assert restored["CountryCode"]["value"] == 225
target.validate(restored)
assert target.encode_named(restored) == wire
```

With `labels=True`, known enum values carry both the numeric `value` and
the original `label`. To change one, replace the whole pair with a number
or supply the matching label. Stale labels raise an error. Unknown values
remain numbers. With `json_safe=True`, arrays become lists, opaque payloads
become hex strings and nonfinite floats use `"nan"`, `"inf"` or `"-inf"`.
JSON cannot preserve NaN payload bits. Original padding bytes are not retained.

The CLI accepts an exact datatype or member path. Read from a UTF-8 file
with `--file` or from standard input by default. Edit the template before
encoding to use real application values.

```sh
python -m rpr_fom.rpr3 template StationNameLocationVariantStruct --selector 15 > station.json
python -m rpr_fom.rpr3 validate StationNameLocationVariantStruct --file station.json
python -m rpr_fom.rpr3 encode StationNameLocationVariantStruct --file station.json
python -m rpr_fom.rpr3 decode Aircraft.EntityType 010200e103040506 --labels | python -m rpr_fom.rpr3 encode Aircraft.EntityType
```

### Work with several members

Use a class template to prepare a partial update. Omitting the selection
creates a template for every effective member, including inherited ones.
An empty selection creates an empty mapping. Only the supplied members
are validated and encoded. The resulting buffers are independent values
for your application to pass to its RTI.

```python
from rpr_fom.rpr3 import registry

aircraft = registry.object_class("Aircraft")
values = aircraft.new(attributes=["EntityIdentifier", "EntityType"])
values["EntityIdentifier"] = {
    "FederateIdentifier": {"SiteID": 1, "ApplicationID": 2},
    "EntityNumber": 3,
}
aircraft.validate(values)
buffers = aircraft.encode_attributes(values)
assert buffers["EntityIdentifier"].hex() == "000100020003"
assert len(buffers["EntityType"]) == 8

reply = registry.interaction_class("AcknowledgeR")
params = reply.new(parameters=["OriginatingEntity"])
params["OriginatingEntity"] = values["EntityIdentifier"]
assert reply.encode_parameters(params)["OriginatingEntity"] == buffers["EntityIdentifier"]
```

The CLI accepts the same class names. Repeat `--member` for a subset.
A class produces a JSON object of hexadecimal strings. A single member
produces just its hexadecimal string.

```sh
python -m rpr_fom.rpr3 template Aircraft --member EntityIdentifier --member EntityType > aircraft.json
python -m rpr_fom.rpr3 validate Aircraft --file aircraft.json
python -m rpr_fom.rpr3 encode Aircraft --file aircraft.json
python -m rpr_fom.rpr3 template AcknowledgeR --member OriginatingEntity | python -m rpr_fom.rpr3 encode AcknowledgeR
```

Class validation checks each member as a separate value with its own node
budget. It does not require every attribute or parameter to be present,
apply defaults or enforce simulation policy. For example, 101 fits an
unsigned byte even though it exceeds 100 percent.

### Fix several validation errors together

`validate` reports independent errors in a single pass. A malformed
discriminant prevents checking its dependent payload. Profile and
node-limit failures stop validation of the affected value.

```python
from rpr_fom.rpr3 import registry

entity = registry.datatype("EntityTypeStruct")
value = entity.new()
assert isinstance(value, dict)
value.update(Domain=300, CountryCode=99999)
try:
    entity.validate(value)
except registry.ValidationError as exc:
    assert len(exc.errors) == 2
    for issue in exc.issues:
        print(issue.member, issue.path, issue.code, issue.message)
    assert tuple(issue.message for issue in exc.issues) == exc.errors
```

Each immutable `ValidationIssue` carries the member name for class updates
and a datatype path such as `fixed_record:EntityTypeStruct.Domain` for field
errors. An unknown member has an empty datatype path. Use `code` to branch
on the failure, such as `missing_field`, `unexpected_field`, `invalid_type`,
`invalid_value`, `count_out_of_range` or `unknown_member`. Member checks can
also report `limit` and `unsupported`. The ordered `errors` strings and CLI
output remain available for display.

### Connect a JSON editor

Generate a self-contained Draft 2020-12 schema for a class, datatype or
member. It describes field names, integer bounds, array lengths, variant
choices and labelled enum inputs. Class members are optional. Inside a
supplied record all fields are required.

```sh
python -m rpr_fom.rpr3 schema Aircraft > aircraft.schema.json
python -m rpr_fom.rpr3 schema Aircraft.EntityType > entity.schema.json
```

Associate the files in the editor rather than inserting an extra field
into the input. For example, merge this setting into a VS Code workspace's
`.vscode/settings.json` when the schemas are at its root.

```json
{
  "json.schemas": [
    {"fileMatch": ["aircraft.json"], "url": "./aircraft.schema.json"},
    {"fileMatch": ["entity.json"], "url": "./entity.schema.json"}
  ]
}
```

Python callers can use `aircraft.json_schema()` and `entity.json_schema()`.
Still run `validate` to check runtime limits and your selected wire profile.
JSON Schema considers `1.0` an integer, while an integer wire field expects
an integer token such as `1`.

### Inspect the original bytes

```sh
python -m rpr_fom.rpr3 explain Aircraft.EntityIdentifier 000100020003
python -m rpr_fom.rpr3 explain StationNameLocationVariantStruct 000fabcd3f800000c0000000
```

Offsets are zero-based hexadecimal byte positions in the input. Sizes are
decimal byte counts. The second example shows `abcd` as padding, even though
re-encoding the value would write zero padding. Counts and extended payload
lengths have their own rows. Opaque bytes and padding have no scalar value.
Use `--strict-hla` to reject RPR extensions.

```python
from rpr_fom.rpr3 import registry

identity = registry.object_class("Aircraft").attribute("EntityIdentifier")
wire = bytes.fromhex("000100020003")
spans = identity.explain(wire)
assert spans[1].path == "FederateIdentifier.ApplicationID"
assert spans[1].offset == 2 and spans[1].value == 2
assert b"".join(span.data for span in spans) == wire
```

### Opt-in GRIM defaults

`rpr_fom.rpr3.grim` contains a small, reviewed subset of SISO-STD-001-2025.
Lookups use the declaring member, including inherited members. A missing
rule means the catalog has no guidance for that member. No datatype,
constructor, decoder or template applies these rules automatically.

| Scope | Reviewed guidance |
| --- | --- |
| [ArealObject attributes, table 25, p. 84](https://cdn.ymaws.com/www.sisostandards.org/resource/resmgr/standards_products/siso-std-001-2025_grim_rpr_f.pdf#page=84) | Required PointsData and seven optional attributes |
| [ArealObjectTransaction parameters, table 43, p. 95](https://cdn.ymaws.com/www.sisostandards.org/resource/resmgr/standards_products/siso-std-001-2025_grim_rpr_f.pdf#page=95) | Required PointsData and seven optional parameters |
| [MinefieldData attribute, table 59, p. 107](https://cdn.ymaws.com/www.sisostandards.org/resource/resmgr/standards_products/siso-std-001-2025_grim_rpr_f.pdf#page=107) | WireVertices has a conditional requirement. Inspect the rule before using its fallback. |

```python
from rpr_fom.rpr3 import grim, registry

scope = registry.object_class("ArealObject").entry.key
assert grim.default(scope, "PercentComplete") == 100
initial = grim.with_defaults(scope, {"PercentComplete": 0})
later = grim.with_defaults(scope, {"Damage": 1}, previous=initial)
assert later["PercentComplete"] == 0
rule = grim.lookup(scope, "PointsData")
assert rule is not None and rule.requirement == "required"
```

`default` returns only unconditional optional values. `with_defaults` fills
missing reviewed optional members on initial receipt. It leaves required,
conditional and unreviewed members alone. Callers remain responsible for
completeness. For an object update, pass `previous` even if it is empty.
Only explicitly supplied fields then replace existing state. In particular,
an explicitly empty association can clear an earlier one
([GRIM §6.9.6.1, p. 43](https://cdn.ymaws.com/www.sisostandards.org/resource/resmgr/standards_products/siso-std-001-2025_grim_rpr_f.pdf#page=43)). Interactions have no previous state.

### Inspect a variant

The discriminant determines which payload field is valid. A standard variant
without a matching arm has only its discriminant. For an unknown extended
variant, `_payload` contains opaque bytes that round-trip unchanged.

```python
from rpr_fom.rpr3 import registry

station = registry.datatype("StationNameLocationVariantStruct")
assert station.alternatives[15].name == "RelativeRangeAndBearing"
wire = bytes.fromhex("000f00003f800000c0000000")
named = station.decode_named(wire)
assert named == {
    "StationName": 15,
    "RelativeRangeAndBearing": {"Range": 1.0, "Bearing": -2.0},
}
assert station.encode_named(named) == wire
```

### Find attributes and parameters

Class lookup accepts a unique short name, qualified name, full registry key
or generated class enum. Names are case-sensitive. Missing classes or members
raise `KeyError`. Ambiguous short names require qualification.

```python
from rpr_fom.rpr3 import registry
from rpr_fom.rpr3.keys import ObjectClass

aircraft = registry.object_class(ObjectClass.BaseEntity_PhysicalEntity_Platform_Aircraft)
identity = aircraft.attribute("EntityIdentifier")
reply = registry.interaction_class("AcknowledgeR")
assert reply.parameter("OriginatingEntity") == identity
assert any(p.name == "OriginatingEntity" for p in reply.inherited_parameters)
```

`attributes` and `parameters` include inherited members. Each entry's
`owner` gives the declaring class. Use `inherited_attributes` or
`inherited_parameters` for just the inherited subset.

### Inspect from the terminal

```sh
python -m rpr_fom.rpr3 members interaction AcknowledgeR
python -m rpr_fom.rpr3 show StationNameLocationVariantStruct
python -m rpr_fom.rpr3 decode StationNameLocationVariantStruct 000f00003f800000c0000000
python -m rpr_fom.rpr3 reference > rpr3-reference.html
```

Open the HTML file in a browser and filter by name, field, enum label or
module. The Python examples assume `from rpr_fom.rpr3 import registry`. C++23 snippets
assume `#include <rpr3/dynamic.hpp>` and a byte span named `wire`.
The CLI displays tuples as arrays and opaque payloads as hexadecimal.
Add `--strict-hla` to `decode` to reject RPR extensions.

### Diagnose an invalid value

Dynamic codecs attach context to exceptions as Python exception notes.
Tracebacks display these automatically. If you catch the exception, inspect
`getattr(exc, "__notes__", ())` for details. Existing error strings and
`DecodeError.code` stay stable.

```python
from rpr_fom.rpr3 import registry

try:
    registry.datatype("LocationStruct").encode(("west", 2.0, 3.0))
except ValueError as exc:
    assert str(exc) == "invalid_value"
    print(*exc.__notes__, sep="\n")
```

The notes identify `fixed_record:LocationStruct.X`, the expected
`MeterFloat64` and the supplied `str`. Short reads report the byte offset
from the start of the input, including inside a length-delimited payload.

## Discover the names and values

```python
from rpr_fom.rpr3 import dynamic, projection, registry

record_key = "fixed_record:LocationStruct"
assert [field.name for field in registry.children(record_key)] == ["X", "Y", "Z"]

enum_key = "enum:PlatformSurfaceOtherVesselsSubcategoriesEnum8"
values = {item.name: int(item.literal) for item in registry.children(enum_key)}
assert values["Catamaran"] == 7
assert dynamic.encode(enum_key, values["Catamaran"]) == b"\x07"

field_key = "field:AngularVelocityVectorStruct.XAngularVelocity"
field = registry.lookup(field_key)
assert field is not None and field.name == "XAngularVelocity"
(node,) = projection.occurrences(field_key)
datatype = node.child("dataType")
assert datatype is not None and datatype.text == "AngularVelocityRadianPerSecondFloat32"
```

In C++, `rpr3::registry::children(enum_key)` exposes the same enumerator
names and literal strings. For named values, use `from rpr_fom.rpr3.enums import PlatformSurfaceOtherVesselsSubcategoriesEnum8`
and `PlatformSurfaceOtherVesselsSubcategoriesEnum8.v_Catamaran` in Python, or
`rpr3::enums::PlatformSurfaceOtherVesselsSubcategoriesEnum8::v_Catamaran` from
`<rpr3/enums.hpp>` in C++. Use `std::to_underlying` from `<utility>` to pass a
C++ enum to a scalar codec. Members use a `v_` prefix to avoid keywords;
punctuation is normalized and the original labels remain in the registry.
Named records accept these enum members directly in fields declared with an
Annex A enum datatype. C++ fields use the scoped enum type, including unnamed
values representable by its underlying integer. Python decoders return an
`IntEnum` member for known values and an `int` otherwise. Python record
constructors also accept plain integers. The C ABI and registry-keyed wire
codecs keep their numeric representations. For example:

```python
from rpr_fom.rpr3 import EntityType
from rpr_fom.rpr3.enums import CountryEnum16

record = EntityType(1, 2, CountryEnum16.v_Andorra_AND, 3, 4, 5, 6)
assert EntityType.decode(record.encode()).country_code is CountryEnum16.v_Andorra_AND
```

```cpp
const rpr3::EntityType record{.country_code = rpr3::enums::CountryEnum16::v_Andorra_AND};
```

A numeric codec accepts an
enum integer that fits its representation; it does not enforce membership
in the enumerator list. To enforce a closed vocabulary, validate before
encoding. For variants, inspect the discriminant and arm entries for the
selector-to-payload mapping.

The XML spells the field `XAngularVelocity`; the named C++ record spells
it `x_angular_velocity`. The record describes body-frame angular rate and
its field type specifies rad/s, although the XML field prose calls each axis
component acceleration. Use the type and record context; do not treat the
field wording as a unit change. Published projection nodes flag withheld
prose instead of supplying it. To inspect it from a locally held copy of
Annex A, use the README's local-only `--include-source-values` workflow.

## Generate local source documentation

With your pinned Annex A ZIP, generate a local copy outside the checkout:

```sh
python -m tools.regenerate /path/to/annex-a.zip \
  --include-record-semantics --include-enum-semantics \
  --output-root /path/to/local/rpr-notes
```

The staged typed record files add C/C++ documentation comments and Python
class docstrings. The companion `rpr_fom.rpr3.record_semantics` module and
`<rpr3/record_semantics.hpp>` cover all 160 records by registry key, including
variant records without dedicated classes. The enum option adds type descriptions
beside the C++ enum declarations and as Python class docstrings. Annex A
supplies an enum description and named numeric values, but no separate prose
for individual enum literals. Neither option imports HLA transport metadata.
The angular-rate field override
applies only to the known source wording and matching datatype. The default
checked-in output and wire codecs are unchanged. The output contains Annex A
prose; keep it local unless you have permission to redistribute it.

## Round-trip a record

The registry-keyed value for a fixed record is a sequence in declared
field order. For an array, it is a sequence of elements. For a variant,
it is a discriminant plus its payload, or only a discriminant for a
payload-free alternative.

```python
from rpr_fom.rpr3 import dynamic

key = "fixed_record:LocationStruct"
value = (1.0, -2.0, 3.0)
wire = dynamic.encode(key, value)
assert len(wire) == 24
assert dynamic.decode(key, memoryview(wire)) == value
```

```cpp
#include <cassert>
#include <rpr3/dynamic.hpp>

int main() {
    using namespace rpr3::dynamic;
    constexpr auto key = "fixed_record:LocationStruct";
    const Value value{Value::Sequence{Value{1.0}, Value{-2.0}, Value{3.0}}};
    const auto wire = encode(key, value);
    assert(wire && wire->size() == 24);
    const auto decoded = decode(key, *wire);
    assert(decoded && *decoded == value);
}
```

Use the encoded size rather than native `sizeof` to reason about wire
buffers. The default follows each datatype's declared HLA or RPR encoding.
Choose the strict HLA profile only to reject data types that use an RPR
extension. This choice is an API argument, not a field in the bytes.
