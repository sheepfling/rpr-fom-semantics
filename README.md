# RPR FOM 3.0 semantic helpers

A narrow, RTI-independent C++23 and typed Python alpha for working with
selected RPR FOM values. A C++ object and a Python object have the same
fields and encode to the same standalone record bytes. They do not share
a compiler ABI or expose C++ memory layouts as a protocol.

| Value | Meaning | Scope of this alpha |
| --- | --- | --- |
| EntityIdentifier | Nested federate identifier (site and application) plus entity number | Preserve all three unsigned 16-bit values, including symbolic values. An exercise/federation scope belongs outside the record; do not use the triple as a globally unique key. |
| EntityType | The seven numeric classification fields | Preserve the country and classification codes exactly, including unrecognized values. Resolving them into names needs a separate, versioned vocabulary. |
| Location | Three Cartesian coordinates in meters | Preserve the axes and numeric values. The containing field/use determines the reference system. Encoding does not silently convert world and relative frames. Nonfinite coordinates are rejected by this helper. |

These codecs accept exactly one standalone record at offset zero. They
do not parse an RTI callback, publish an object, implement Spatial or dead
reckoning, or infer entity identity from an RTI handle. In particular,
Location is a record used within Spatial, not a substitute for a complete
Spatial attribute. No RTI, DIS transport, PHOS, or Petrova dependency.
This is not a claim of whole-FOM coverage or RTI conformance.

## Try it

~~~python
from rpr3_semantics import EntityIdentifier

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
unsigned high-bit cases and a signed-zero coordinate. Exact-size
and nonfinite-input checks use stable error codes.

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
