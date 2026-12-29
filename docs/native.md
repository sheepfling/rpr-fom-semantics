# Use RPR3 from C++ or C

The C++23 library is header-only. C11 applications use the shared library.
Both are available from the same CMake installation. Python users need this
build only when calling the native library explicitly.

## Install the CMake package

Use CMake 3.25 or newer and a C++23 compiler with `std::expected` support.
Run these commands from the repository root in a POSIX shell.

```sh
cmake -S . -B build/native -DBUILD_TESTING=OFF -DCMAKE_BUILD_TYPE=Release
cmake --build build/native --config Release
cmake --install build/native --config Release --prefix "$PWD/build/installed"
```

## C++23 example

Create a separate directory containing these two files.

**CMakeLists.txt**

```cmake
cmake_minimum_required(VERSION 3.25)
project(rpr3_example LANGUAGES CXX)
find_package(rpr3_semantics CONFIG REQUIRED)
add_executable(rpr3_example main.cpp)
target_link_libraries(rpr3_example PRIVATE rpr3::semantics)
```

**main.cpp**

```cpp
#include <cstddef>
#include <rpr3/semantics.hpp>

int main() {
    const rpr3::Location value{.x_m = 1.0, .y_m = -2.0, .z_m = 3.0};
    const auto wire = rpr3::encode(value);
    const auto decoded = rpr3::decode_location(wire);
    return wire.size() == rpr3::Location::wire_size
        && wire[0] == std::byte{0x3f} && decoded && *decoded == value ? 0 : 1;
}
```

Configure the consumer with
`cmake -S . -B build -DCMAKE_PREFIX_PATH=/absolute/path/to/rpr-fom-semantics/build/installed`,
then build with `cmake --build build --config Release` and run
`rpr3_example` (under `build/Release` on multi-config builds, typically
`build/` on single-config builds).

## C11 example

In another directory, save the following files. This example decodes the
[same aircraft identifier as the Python quickstart](../README.md#decode-an-aircraft-identifier)
and verifies the entity number.

**CMakeLists.txt**

```cmake
cmake_minimum_required(VERSION 3.25)
project(rpr3_c_example LANGUAGES C)
find_package(rpr3_semantics CONFIG REQUIRED)
add_executable(rpr3_c_example main.c)
target_compile_features(rpr3_c_example PRIVATE c_std_11)
target_link_libraries(rpr3_c_example PRIVATE rpr3::cabi)
```

**main.c**

```c
#include <rpr3/cabi.h>

int main(void) {
    const uint8_t wire[] = {0, 1, 0, 2, 0, 3};
    rpr3_entity_identifier id;
    if (rpr3_decode_entity_identifier(wire, sizeof wire, &id) != RPR3_OK) {
        return 1;
    }
    return id.entity_number == 3 ? 0 : 1;
}
```

Use the same configure and build commands as for the C++ example, then run
`rpr3_c_example`. On Windows add the installation's `bin` directory to
`PATH` so the executable can load the DLL.

## Passing actual records across the C ABI

The installed shared library exports the C interface in
[`<rpr3/cabi.h>`](../include/rpr3/cabi.h). Consumers see ordinary C
structs and fixed-width status codes, not C++ classes, templates,
exceptions or pointers to library-owned memory. Each function uses
caller-owned record and byte buffers; output is unchanged on failure.
Do not write the native struct memory onto a network transport. The
separate big-endian codec defines bytes and deliberately does not depend
on host layout.

C gets its own compilation and linking test. Python's optional ctypes
bridge mirrors the C records (`CFederateIdentifier`, `CEntityIdentifier`,
`CEntityType`, `CLocation`, `COrientation`), passes pointers, and returns
typed Python objects. No native library is loaded merely by importing the
package. Build/install the shared library for the target OS and supply
its path explicitly:

~~~python
from pathlib import Path
from rpr_fom.rpr3 import EntityIdentifier, FederateIdentifier
from rpr_fom.rpr3.cabi import CAbi

abi = CAbi(Path("build/native/librpr3_cabi.dylib"))  # macOS example
value = EntityIdentifier(FederateIdentifier(1, 2), 3)
encoded = abi.encode(value)
assert abi.decode_entity_identifier(encoded) == value
assert encoded == value.encode()
~~~

Installed CMake clients link `rpr3::cabi`. A pure Python installation can
use the semantic records and byte codecs with no dependency on the
shared library; the wheel does not bundle native binaries. These are a
subset of the typed fast paths. For all 710 datatypes, use the
[registry-keyed C ABI](#full-catalog-c-abi).

~~~sh
RPR3_CABI_LIBRARY="$PWD/build/native/librpr3_cabi.dylib" \
  python3 -m unittest discover -s tests -v
~~~

Native consumers have been tested on Linux, macOS and Windows. Independent
vendor interoperability is not claimed. Only pass correctly aligned C record pointers; the functions
are not a way to validate arbitrary pointers.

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
from rpr_fom.rpr3.catalog_cabi import CatalogCAbi

native = CatalogCAbi(Path("/path/to/librpr3_cabi.dylib"))
key = "fixed_record:LocationStruct"
wire = native.encode(key, (1.0, 2.0, 3.0))
assert native.decode(key, wire) == (1.0, 2.0, 3.0)
```
