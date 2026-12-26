# Contributing to rpr-fom-semantics

## Supporting another RPR FOM generation

Publish one Python distribution, `rpr-fom-semantics`. Keep the `rpr_fom`
package initializer free of generation-specific imports. Select a generation
explicitly, for example with `from rpr_fom.rpr3 import EntityIdentifier` or
`from rpr_fom import rpr3`. Use `python -m rpr_fom.rpr3` for its CLI.
Applications can select a different generation in the same process without
changing global state.

Only RPR3 is implemented. The other rows illustrate the naming convention.

| Generation | Python package | C++ namespace | C symbol prefix |
| --- | --- | --- | --- |
| RPR2 (legacy example) | `rpr_fom.rpr2` | `rpr2::` | `rpr2_` |
| RPR3 (current) | `rpr_fom.rpr3` | `rpr3::` | `rpr3_` |
| RPR4 (hypothetical) | `rpr_fom.rpr4` | `rpr4::` | `rpr4_` |

### Keep generation, release and profile separate

- The FOM generation determines the meaning of fields, identifiers and
  enumerations. Preserve existing RPR3 import paths and native symbols.
- A [software release](docs/releasing.md) versions the implementation. All Python
  generations shipped in a wheel share its release version. Keep the Python
  and native builds aligned on the same source revision.
- A wire profile selects encoding rules within a generation. For example,
  `Profile.STRICT_HLA` rejects RPR extensions. The RPR3 catalog stays selected.

### Adding a generation

1. Pin its source declarations and review its semantics. Generate its own
   registries and types. Verify them against generation-specific golden vectors.
   Share parsing, generation and test tooling where the rules agree.
   Keep each generation’s runtime code and data in its own subpackage.
2. Give native headers, CMake packages, exported targets and shared libraries
   distinct names, following `<rpr3/...>`, `rpr3_semantics`, `rpr3::semantics`,
   `rpr3::cabi` and `rpr3_cabi`. Test both generations installed together
   in one Python environment and linked into one native program.
3. Keep conversions in a separate, opt-in integration layer. Decode with the
   source codec, map named fields and validate with the destination codec.
   For example, when a source enum code has no reviewed destination mapping,
   report the field and original code. Require explicit input for missing
   information and explicit consent for lossy mappings. Reject unsupported
   conversions. Equal byte widths alone never establish semantic equivalence.

## Python engineering policy

### 1. Scope and principles

Apply these rules when writing or reviewing Python, including generated
Python. The supported library is `src/rpr_fom/rpr3`. Repository tools, tests and
examples follow the same engineering practices without becoming library APIs.
“Must” marks a requirement. “Should” describes the default when no concrete
reason justifies a different choice. Document exceptions beside the affected
code or configuration with the reason and the condition for revisiting them.

### 2. Python baseline and tooling

The minimum in [pyproject.toml](pyproject.toml) is intentional. Keep syntax,
runtime imports, Ruff and Pyright compatible with that minimum even when
developing on a newer interpreter. A tooling upgrade alone is no reason to
raise it. An intentional support change must update metadata, tooling,
installation guidance and minimum-version tests together.

Run Ruff and strict Pyright as described in [Python checks](#python-checks).
Fix legitimate findings and explain any narrowly scoped suppressions.

### 3. Public API and visibility

- Public modules must define a literal, alphabetically ordered `__all__`
  immediately after imports. Use Ruff's `RUF022` ordering. Include intentional
  re-exports. Names outside that list carry no public guarantee.
- Prefix internal modules and packages with `_`. Mark private definitions
  where useful. Internal modules need no export list. Empty initializers are
  fine. A package initializer offering an API must declare its exports.
- Follow each public signature through constructors, inherited methods,
  attributes, properties, aliases, protocols and nested `ctypes` fields.
  Package types callers need to name, construct or implement must be
  importable through a public module's `__all__`. An intentional re-export
  can expose a private implementation. Prefer that supported path in
  annotations when practical. Avoid repeated re-exports and root aliases.
- Standard library and third-party public types already have import paths.
  Internal code may share private helpers. These conventions describe
  support without restricting runtime access.

For example, a caller constructing a geometry record can use these imports.
The geometry module need only export its own record.

```python
from rpr_fom.rpr3.composite_records import CCone2GeomRec
from rpr_fom.rpr3.records import CVelocityVector

cone = CCone2GeomRec(velocity=CVelocityVector(1, 2, 3))
assert cone.velocity.y_velocity == 2
```

#### Public API integrity and type ownership

Each domain concept must have one authoritative definition. Trace a public
value from its constructor through lookup, decoding and nested fields. Expose
that same type through a supported import path. If its owner is misplaced,
move the definition, reorganize dependencies or intentionally re-export it.
Verify identity with `is` where consumers expect the same class.

Never introduce a duplicate type, wrapper, protocol, compatibility alias or
conversion layer just to work around visibility. A protocol must describe
a genuine capability. For example, `registry.WireRecord` describes codecs
of any width. `static_record_arrays.Record` extends that contract with
`wire_size` because the array codec needs a fixed stride.

Keep compatibility mechanisms only to preserve established public contracts.
Document the constraint and revisit it when a breaking change is possible.
For example, `rpr_fom.rpr3.FederateIdentifier` validates `site_id` and `application_id`
at construction, while the existing generated
`rpr_fom.rpr3.static_records.FederateIdentifierStruct` accepts `f_site_id` and
`f_application_id` and packs them at encoding. Replacing either with the
other would break callers. Use the existing type for each API.

### 4. Module architecture and imports

Imports must form a directional, acyclic graph. Keep related responsibilities
together and move shared contracts below their consumers. For example,
`_declarations` owns Annex A lookup. The dynamic codec and schema builder
can read declarations without importing the higher-level `registry` that
uses them. The registry provides the supported public paths.

Import eagerly and unconditionally at module scope. A local import needs a
documented integration or runtime requirement. Keep optional dependency
selection at entry points or integration boundaries and pass selected
implementations through typed contracts. Report unavailable features clearly.
Propagate missing required dependencies, including transitive failures.
Reserve dynamic imports for runtime selection such as plugin discovery.

Review every `TYPE_CHECKING` guard. Only justified optional dependencies,
third-party constraints or specialized typing integrations qualify. Annotation
use alone is insufficient. Avoid blanket Ruff `TC` fixes. Forward references,
guards and deferred loading must preserve runtime type hints, validation
and schema generation. Never use them to work around cycles.

Only defer imports for a demonstrated operational benefit. While supporting
Python before 3.15, follow [PEP 810](https://peps.python.org/pep-0810/) with
a static, alphabetized `__lazy_modules__` list of fully qualified names after
future imports and before ordinary imports. Test eager and deferred behavior,
including initialization and failure handling. Prefer native lazy imports
once the minimum reaches 3.15. Avoid custom hooks and proxies.

#### Import style and symbol references

Prefer direct imports for unambiguous classes, functions, constants, enums,
protocols and type aliases. Keep annotations concise. For example, import
`Profile` from `rpr_fom.rpr3.dynamic` and annotate a parameter as `profile: Profile`.
Use supported public paths. Within a package, direct imports from its own
internal modules are fine. Preserve public paths for types callers need.
Avoid adding re-exports, intermediate modules or cycles for import style.

Keep a namespace when it clarifies meaning, groups related operations or
distinguishes names such as `grim.lookup` and `registry.lookup`. Preserve
conventional aliases such as `numpy as np`. Use descriptive aliases for
collisions, as in `from struct import error as StructError`. Never use
wildcard imports. Never add underscore aliases or private qualification to
hide dependencies. Only `__all__` declares the supported exports.

Group standard library, third-party and first-party imports in that order.
Run `ruff check --select I --fix` to sort imports. Review symbol choices
for clarity and edit the generator for any affected generated files.

#### Environment variables and configuration

Declare each environment setting once in a discoverable schema. Use typed
public constants for names that callers need. A Pydantic Settings model
can own names, aliases, defaults and parsing directly. Do not duplicate
its declarations in constants or a parallel schema.

Resolve values at application or integration boundaries. Parse them into
typed configuration and pass only the necessary values to consumers.
Define precedence, defaults and behavior for absent, empty or invalid
inputs. Keep environment reads out of domain code and import-time state.

Treat resolved secrets as sensitive throughout their lifetime. Limit access
and avoid exposing values in logs, exceptions, representations, serialized
settings or test fixtures. Identify invalid settings by name. Test redaction
with synthetic values whenever secrets are supported.

The installed library requires no environment settings. The test boundary
in [tests/_integration.py](tests/_integration.py) owns the three optional
integration inputs. Missing or empty values skip dependent checks. An
explicit but unusable input must fail the relevant check.

#### Module-level constants and state

Default to private `_UPPER_CASE` constants. Reserve `UPPER_CASE` for names
intended for other modules. Include public library constants in `__all__`.
Use `Final` with a meaningful type, inferred when clear. It prevents static
reassignment only. Use tuples, frozensets or read-only mappings over
unshared storage when values must stay stable. Check nested values too.

Justify mutable globals, caches, registries and singletons. Specify who
owns the state, its lifetime and how it stays valid. Here, process-local
caches avoid reparsing the pinned XML and rebuilding indexes on each
lookup. Keep the shared XML tree private and never mutate it. Cache keys come from the finite catalog. Restart after replacing
installed data. Keep cached results immutable and editable results separate.
Never retain credentials or arbitrary caller inputs in global caches.

### 5. Static typing

- Fully annotate parameters, returns, fields and public attributes. Omit
  conventional `self` and `cls` annotations. Prefer inference for clear locals.
  Reserve `object` for arbitrary objects. Avoid `Any`, casts, artificial type
  guards and suppressions that conceal a mismatch.
- Use built-in generics, unions with `|` and interfaces from `collections.abc`.
  Use `Self` when returning the receiver's dynamic type, including compatible
  `cls(...)` constructors. Use a concrete type for a fixed result type.
- Accept the weakest interface the operation needs. Use `Iterable` for a
  single pass, `Container` for membership, `Sized` for length, `Collection`
  for all three, `Set` for set operations, `Sequence` for ordered indexing,
  `Mapping` for lookup and `Buffer` for buffer inputs. Require mutation only
  when intended. Test a
  generator when promising iterable support. Guarantee the most precise
  supported return type, including domain types. Return `Iterator` for lazy
  single-pass results unless callers need generator-specific operations.
- Use native generic parameters and `type PascalCase = ...` for meaningful
  aliases. A private alias starts with `_`. Never construct, subclass or
  perform runtime checks against a modern type alias. Use a protocol for a
  genuine behavioral contract, `NewType` for static distinctions and a
  validated value object for runtime invariants.
- Keep a single real constructor signature. Prefer generated constructors
  and named alternatives for distinct input formats. Avoid manual argument
  binding and divergent `TYPE_CHECKING` signatures.

### 6. Domain modeling and validation

Parse external values once at the boundary that understands them. Carry
the resulting domain types through processing. Use `Literal` for small fixed
choices, enums for shared closed sets and validated identifiers when the
domain is extensible. Reject unknown identifiers where membership is required.
For a direct literal alias, derive runtime choices with
`get_args(Alias.__value__)` when needed. Validate inputs separately. Static
analysis does not verify the introspection result.

Here, registry lookup requires a known declaration. Wire decoding must
preserve representable unknown enum numbers for forwarding. Keep scalar
width checks, profile rules and opt-in GRIM defaults with their respective
owners. Never silently apply simulation policy in a wire codec.

Use explicit variants for mutually exclusive states. Reserve `TypedDict` for intentional dictionary
contracts such as serialized keys or `Unpack` forwarding. Distinguish
`Required` and `NotRequired` keys from nullable values. A `TypedDict` provides
no runtime validation. Prefer explicit keywords for owned signatures.
Reserve open mappings for dynamic keys. Serialize at the boundary.

#### Named records and collection semantics

Values with different roles must have named fields, even inside collections
and multiple return values. Prefer keyword-only dataclasses and direct
attribute access. Reserve reflection for generic operations such as resolving
a codec from the generated catalog. Use
`NamedTuple` when consumers rely on unpacking, indexing or positional
interoperability. For example, `registry.CountBounds` exposes `minimum` and
`maximum` while preserving existing tuple operations. Use Pydantic when
model validation and serialization require it.

Prefer generated value equality. Ensure hashing, equality across types,
indexing, iteration, length and truthiness have domain meaning. Avoid adding
sequence or mapping behavior for serialization alone.

Use `tuple[T, ...]` for immutable collections whose members serve the same
role. Two integers can mean different things. Never hide a fixed record in
a homogeneous collection annotation. Keep positional data at the boundaries
that require it, including mathematical coordinates, `ctypes` field tables,
JSON object pairs and the established dynamic HLA wire API. Document a new
exception and test its interoperability.

Keep a naturally produced list when it meets the contract and the caller
can own it. Convert collections only for a concrete reason such as a stable
snapshot, normalization, hashability or protocol compatibility. A read-only
interface does not guarantee ownership or immutability. Changing supported
collection representations or named fields can break consumers.

#### Copying, identity and reconstruction

Reuse stable immutable values. Share registry declarations and validated
metadata. Keep editable templates independent and protect cached mappings
from caller mutation. Document whether nested values are shared. For
example, `grim.with_defaults` creates a fresh outer mapping and retains
the supplied nested values.

Copy only for a specific identity, isolation or snapshot requirement.
Preserve the dynamic type. Use `dataclasses.replace` for modified dataclasses.
It runs initialization and shares unchanged fields. Use `model_copy` when
appropriate for Pydantic models and remember that `update` skips validation.
Deep copying is for recursive isolation. Serialization helpers such as
`asdict` and `model_dump` are unsuitable for general copying. Avoid
reconstructing and revalidating unchanged values through mappings.

### 7. Implementation and domain behavior

Keep domain metadata and dispatch together. Derive diagnostics, schemas and
behavior from the same definitions. Prefer a table for repeated identifier
dispatch and ordinary conditionals for simple or ordered decisions. Avoid
frameworks and abstractions that duplicate language features.

### 8. Dataclasses and Pydantic v2

Prefer immutable, slotted dataclasses for values. For new designs, use
keyword-only fields and named construction by default. Enforce
cross-field invariants in `__post_init__`, use factories for mutable defaults
and protect nested data when immutability matters.

The shipped codecs use the standard library. If a feature uses Pydantic,
use v2 native constructors and `ConfigDict`. Validate defaults unless a
documented constraint prevents it. Describe public fields with
`Annotated[T, Field(description=...)]`. Omit assignments for required
fields, including required nullable fields. Use ordinary assignments for
static defaults and assignment-form `Field` for constructor-affecting
options. Choose strictness, extra-field handling, freezing and assignment
validation for the model's responsibilities. Prefer declarative constraints,
then typed field or model validators. Use `model_validate`,
`model_validate_json`, `model_dump`, `model_dump_json` and
`model_json_schema` at the corresponding boundaries. Preserve aliases and
serialization contracts.

### 9. Exceptions

Public exceptions must expose documented diagnostics where callers need
them. Keep diagnostic attributes logically immutable while preserving
tracebacks, chaining and notes. For example, callers can inspect
`DecodeError.code` and `ValidationError.issues` directly. Preserve the matching text in
`ValidationError.errors` for existing consumers. Preserve causes
when translating errors. Avoid wrappers that only change an exception's name.

### 10. Documentation and compatibility

Public packages, modules, classes, functions, methods and properties must
have Google-style docstrings. Document construction on the class or
constructor. Unchanged overrides may inherit documentation. Explain units,
constraints, failures and side effects where relevant. A single useful
sentence often suffices. Avoid restating annotations.

Treat removing supported imports, narrowing valid inputs, weakening return
guarantees or changing validation, exceptions, defaults, schemas or wire
representations as breaking changes. Identify the affected callers and a
migration path before making an intentional break. Preserve positional
construction and field order where supported. Dictionary keys, requiredness,
nullability and defaults are also contractual. Internal code can change
freely within these constraints.

Changes to supported environment names, aliases, precedence, defaults,
parsing, requiredness or secret handling can also break users. Document
configuration changes and migrations with the affected entry point.

### 11. Review checklist

- Can callers import and use the authoritative types? Are dependencies acyclic?
- Do input and output types preserve domain invariants and supported behavior?
- Does one declaration own each setting? Are parsing, missing values, invalid
  values, compatibility and secret protection covered at the boundary?
- Are constants private and immutable where appropriate? Is each shared
  cache or mutable object justified, bounded and safe across calls?
- Are copying, reflection, collection choices and compatibility exceptions
  necessary? Do tests exercise the affected caller and failure cases?

## Python checks

From the checkout root, use an environment with Ruff, Pyright and a supported
Python interpreter. Include the minimum interpreter in compatibility checks.

```sh
ruff check
pyright
PYTHONPATH=src python3.12 -m unittest discover -s tests -v
```

Ruff checks annotations across the repository and public docstrings in the
shipped package. Ruff checks import order with `I` and flags local imports
with `PLC0415`. Pyright
`reportImportCycles` rejects cycles, including guarded dependencies.
Strict Pyright covers the package, build script, generators,
tools and tests. For the [optional REF-010 examples](docs/ref010-interop.md),
install the example dependency and run `pyright examples` and the example tests.
Within the package, Pyright permits private helper access.
`tests/test_public_api.py` checks export declarations and public type paths.
Review the contract itself as well. A passing type check cannot tell whether
a caller should need a given type or whether a wire rule changed.

- For generated changes, edit the owning `tools/generate_*.py` file, then
  [regenerate and verify](docs/verification.md#regenerate-everything) using the locked
  Annex A input. Review the generated diff. Keep local source archives and
  restricted prose out of commits.
- Set `RPR3_ANNEX_A`, `RPR3_CABI_LIBRARY` and `RPR3_PROJECTION_TEST` to
  the local archive, native library and projection executable respectively
  for the corresponding integration checks. Report unavailable coverage.
  [GitHub Actions](.github/workflows/python.yml) builds native dependencies
  and tests the installed wheel. The locked Annex A archive stays local, so
  run the source checks locally before submitting generated changes.
- For packaging or public import changes, [verify the built wheel](docs/verification.md#verify-the-python-wheel).
  Follow the [release guide](docs/releasing.md) for release rehearsals.

In review, show how a consumer imports and uses the change, what happens
on invalid input, and which checks exercised those cases. Explain the roles
of named fields, ownership of returned collections and any copying costs. For a bug fix,
add a regression test at the boundary where the failure was observable.
