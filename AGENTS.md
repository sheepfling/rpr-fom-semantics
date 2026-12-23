# Working in this repository

Read [CONTRIBUTING.md](CONTRIBUTING.md) before changing or reviewing Python,
including generators, examples and tests. It contains the engineering policy,
compatibility decisions and verification commands for this repository.

- Keep the Python floor in `pyproject.toml`. It is intentional. Only change it
  when the task explicitly calls for a support change.
- Declare the public surface with a static `__all__`. Follow the
  [import style](CONTRIBUTING.md#import-style-and-symbol-references). Import
  clear names directly and keep qualification where it clarifies meaning.
  Never add underscore aliases just to hide dependencies.
- Keep [dependencies acyclic](CONTRIBUTING.md#4-module-architecture-and-imports).
  Import eagerly at module scope. Fix cycles at their source. Document
  integration exceptions and verify runtime annotation resolution.
- [Centralize configuration](CONTRIBUTING.md#environment-variables-and-configuration)
  and resolve it at boundaries. Protect secrets. Keep
  [module state](CONTRIBUTING.md#module-level-constants-and-state) private
  and immutable by default. Justify shared mutable state.
- Check the API from a caller's perspective. Every package type callers need
  must have a supported import path, including nested native fields. One path
  suffices. Follow [type ownership](CONTRIBUTING.md#public-api-integrity-and-type-ownership).
  Expose the existing type and fix its ownership at the source. Keep shared
  implementation helpers internal.
- Follow the [named record and ownership rules](CONTRIBUTING.md#named-records-and-collection-semantics).
  Preserve positional protocols and check the isolation of mutable results.
- Edit generators for generated code, including types, exports and docstrings.
  Preserve wire behavior, supported imports and diagnostics.
- Run the [Python checks](CONTRIBUTING.md#python-checks) and report what ran,
  what was skipped and any compatibility impact. Fix findings at their source.

Keep lasting policy changes in the contributor guide. Link to it from other
entry points so they stay consistent.
