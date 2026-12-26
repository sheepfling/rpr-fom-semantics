# Build Python and C++ from the same version

A Git tag is the release version for both languages. Use `vMAJOR.MINOR.PATCH`
or the same form with a PEP 440 prerelease suffix such as `v0.1.0a1`.
Do not publish from an untagged or dirty checkout. Untagged builds carry
a development version. Put only one release tag on each release commit.
Git-free archives without a release tag use `0.0.0.dev0`; use a tagged
archive or an sdist to preserve release identity. No version file needs
a manual edit at release time.

The distribution `rpr-fom-semantics` has one software version. The
[subpackage name selects the FOM generation](../CONTRIBUTING.md#supporting-another-rpr-fom-generation).

## Moving from an earlier development build

This is a breaking rename for users of pre-publication builds. Use a clean
environment or uninstall `siso-rpr3` before installing `rpr-fom-semantics`.
Replace `import rpr3` with `from rpr_fom import rpr3`, use
`from rpr_fom.rpr3.records import ClockTime` for direct imports, and run
`python -m rpr_fom.rpr3` in scripts. There is no top-level `rpr3` alias.
CMake targets, C++ namespaces, C symbols and wire bytes are unchanged.

## Read the version

- Python: `importlib.metadata.version("rpr-fom-semantics")` after installation.
  setuptools-scm supplies the version to the wheel and source distribution.
- C++: `rpr3::package_version` in `<rpr3/version.hpp>` after a CMake configure.
  The installed package also exposes `rpr3_semantics_VERSION_FULL`.
- CMake's own numeric version leaves off any prerelease or development suffix.
  For alpha and development builds, request the package without a version
  and pin the source revision or package artifact. Final releases support
  exact numeric version queries.

## Install and verify without publishing

Run the [Python checks](../CONTRIBUTING.md#python-checks) on the minimum
supported interpreter before verifying distribution artifacts.

```sh
python -m build
python -m twine check --strict dist/*
python -m tools.check_wheel "dist/REPLACE_WITH_THE_BUILT_WHEEL.whl"
cmake -S . -B build/wiring -DBUILD_TESTING=OFF
cmake --build build/wiring
cmake --install build/wiring --prefix /path/to/install
```

A consumer calls `find_package(rpr3_semantics CONFIG REQUIRED)` and links
`rpr3::semantics` or `rpr3::cabi`. FetchContent consumers can pin the same Git
revision. A vcpkg overlay can install the CMake exports; no public port
is assumed. The Python wheel does not bundle the native C ABI.

For a version rehearsal, install `build` and `setuptools-scm` into a development
environment and run `python -m tools.check_release_versions` from a committed
checkout (or select it with `--checkout`). The fixture uses intentionally
unrelated version numbers in a disposable clone to test Git and Git-free
builds, including the installed C target and Python wheel. It does not tag,
push, or publish the real repository. Use `--no-isolation` for an offline
rehearsal with all project build dependencies already installed.

The Annex ZIPs and local prose are not distribution inputs. Installed packages
use the checked-in generated code. The pinned local Annex A archive is needed
only for regeneration and source verification. Check that the wheel, source archive and
native installation carry both the [MIT license](../LICENSE) for project
code and the [SISO source notice](../SISO-DATA-NOTICE.txt). Review the
separate schema/API and documentation terms before adding source material.
