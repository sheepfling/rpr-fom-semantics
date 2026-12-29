# RPR FOM 3.0 Semantics

Decode, inspect, and encode RPR FOM 3.0 simulation data in Python, C++, and C.
Work with named fields offline, without a runtime infrastructure (RTI) or
external FOM files.

For example, the six bytes of `Aircraft.EntityIdentifier` tell you the site,
application, and entity numbers. The catalog finds the datatype for you,
so you can read and edit those fields without calculating byte offsets.

| Start with | What you can do |
| --- | --- |
| [Command line](#install-the-python-package) | Search the catalog, inspect hex, edit JSON and check the result |
| [Python 3.12+](#work-with-a-typed-record) | Read and write typed records or look up a codec by name |
| [C++23](https://github.com/sheepfling/rpr-fom-semantics/blob/main/docs/native.md#c23-example) | Use the header-only library through `rpr3::semantics` |
| [C11](https://github.com/sheepfling/rpr-fom-semantics/blob/main/docs/native.md#c11-example) | Call the shared library through `rpr3::cabi` with caller-owned buffers |

Each attribute or parameter has its own wire value. Pass the codec the
bytes for **one complete value**. Your application manages object handles
and transport.

## Install the Python package

Activate a Python 3.12+ virtual environment. To install from PyPI once
the package is available, use `--pre` to include prereleases.

```sh
python -m pip install --pre rpr-fom-semantics
```

You can also install directly from a local wheel or source checkout.

| What you have | Run |
| --- | --- |
| A downloaded wheel | `python -m pip install --no-index --find-links=. rpr-fom-semantics` in the folder containing the wheel |
| A source checkout | `python -m pip install .` in the repository root |

The package includes the CLI, catalog, and Python API under `rpr_fom.rpr3`.
For native applications,
follow the [CMake installation guide](https://github.com/sheepfling/rpr-fom-semantics/blob/main/docs/native.md).

## Decode an aircraft identifier

Try this with the installed CLI. Each pair of hex digits represents one byte.

```sh
python -m rpr_fom.rpr3 decode Aircraft.EntityIdentifier 000100020003
```

```json
{
  "FederateIdentifier": {
    "SiteID": 1,
    "ApplicationID": 2
  },
  "EntityNumber": 3
}
```

To see the datatype and Python import, use `show`. To see how each field
maps to the original bytes, use `explain`.

```sh
python -m rpr_fom.rpr3 show Aircraft.EntityIdentifier
python -m rpr_fom.rpr3 explain Aircraft.EntityIdentifier 000100020003
```

Save the decoded value to a file.

```sh
python -m rpr_fom.rpr3 decode Aircraft.EntityIdentifier 000100020003 > identity.json
```

Change `EntityNumber` to `4` in `identity.json`, then validate and encode it.
The last command prints `000100020004`. Validation checks the fields and
wire representation. Your simulation decides which identifiers are valid.

```sh
python -m rpr_fom.rpr3 validate Aircraft.EntityIdentifier --file identity.json
python -m rpr_fom.rpr3 encode Aircraft.EntityIdentifier --file identity.json
```

## Work with a typed record

Here is the same edit in Python. The original record stays unchanged.

```python
from dataclasses import replace

from rpr_fom.rpr3 import EntityIdentifier

identity = EntityIdentifier.decode(bytes.fromhex("000100020003"))
federate = identity.federate
print(federate.site_id, federate.application_id, identity.entity_number)
# 1 2 3

updated = replace(identity, entity_number=4)
print(updated.encode().hex())  # 000100020004
```

If your application gets the class and attribute names at runtime, use
the registry. This gives you the same field names as the CLI.

```python
from rpr_fom.rpr3.registry import object_class

codec = object_class("Aircraft").attribute("EntityIdentifier")
wire = bytes.fromhex("000100020003")
fields = codec.decode_named(wire)
assert codec.encode_named(fields) == wire
```

## Explore the catalog

The catalog covers all 15 RPR FOM 3.0 Annex A modules. All 710 declared
datatypes have registry-based codecs in Python, C++ and C. A subset also
has dedicated record types. Use `search` to find names or open the
generated `rpr3-reference.html` in a browser for an offline reference.

```sh
python -m rpr_fom.rpr3 search Aircraft --kind object_class
python -m rpr_fom.rpr3 reference > rpr3-reference.html
```

- [Encode two Aircraft attributes](https://github.com/sheepfling/rpr-fom-semantics/blob/main/examples/aircraft.py) as separate wire values.
- [Find a declaration, create JSON templates and diagnose errors](https://github.com/sheepfling/rpr-fom-semantics/blob/main/docs/using-the-catalog.md).
- [Write batches into a reusable Python buffer](https://github.com/sheepfling/rpr-fom-semantics/blob/main/docs/codecs.md#encode-into-an-existing-python-buffer).
- [Look up record layouts, arrays, variants and wire profiles](https://github.com/sheepfling/rpr-fom-semantics/blob/main/docs/codecs.md).
- [Use the full catalog from C](https://github.com/sheepfling/rpr-fom-semantics/blob/main/docs/native.md#full-catalog-c-abi).

## Scope and sources

This independent library supports only the Real-time Platform Reference Federation
Object Model (RPR FOM) 3.0 for High Level Architecture (HLA) simulations.
The software version and wire profile
are separate from the [FOM generation](https://github.com/sheepfling/rpr-fom-semantics/blob/main/CONTRIBUTING.md#supporting-another-rpr-fom-generation).

The wheel includes compressed schema-only XML for all 15 Annex A modules.
You can use it offline without downloading the SISO archive.

The project code, including the schema and API implementation, uses the
[MIT License](https://github.com/sheepfling/rpr-fom-semantics/blob/main/LICENSE).
For the original FOM source terms, consult SISO-STD-001.1-2025 Annex A.
[Source notice](https://github.com/sheepfling/rpr-fom-semantics/blob/main/SISO-DATA-NOTICE.txt) · Reprinted with permission from SISO Inc.

See [source provenance and verification](https://github.com/sheepfling/rpr-fom-semantics/blob/main/docs/verification.md) for the
pinned inputs, test evidence and limits of interoperability testing.

[Contributing](https://github.com/sheepfling/rpr-fom-semantics/blob/main/CONTRIBUTING.md) · [Release guide](https://github.com/sheepfling/rpr-fom-semantics/blob/main/docs/releasing.md)
