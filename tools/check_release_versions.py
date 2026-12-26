"""Check version parity in an isolated Git fixture; never tag the real repo."""

from __future__ import annotations

import re
import sys
from argparse import ArgumentParser
from email.parser import BytesParser
from pathlib import Path
from subprocess import PIPE, run
from tarfile import open as open_tar
from tempfile import TemporaryDirectory
from typing import Final
from zipfile import ZipFile

# These versions are test inputs and expected outputs for a disposable clone.
# Deliberately use a different number from the actual release. Never read the
# expected result from setuptools-scm or CMake: that would test a tool against itself.
_FIXTURE_VERSION: Final = "9.8.7"
_FIXTURE_ALPHA: Final = f"{_FIXTURE_VERSION}a1"
_FIXTURE_DISTRIBUTION: Final = "rpr-fom-semantics"
_VERSION_WITHOUT_GIT_OR_METADATA: Final = "0.0.0.dev0"


def tag(version: str) -> str:
    return f"v{version}"


def output(cwd: Path, *command: str) -> str:
    return run(command, cwd=cwd, stdout=PIPE, text=True, check=True).stdout.strip()


def check(source: Path, build_dir: Path, version: str) -> None:
    python_version = output(source, sys.executable, "-m", "setuptools_scm")
    output(
        source, "cmake", "-S", str(source), "-B", str(build_dir), "-DBUILD_TESTING=OFF",
        "-DCMAKE_BUILD_TYPE=Release"
    )
    header = (build_dir / "generated/rpr3/version.hpp").read_text(encoding="utf-8")
    match = re.search(r'package_version = "([^"]+)"', header)
    if match is None or match[1] != version or python_version != version:
        raise AssertionError((version, python_version, header))
    print(f"{build_dir.name}: {version}", flush=True)


def check_consumer(root: Path, build: Path, version: str, *, prerelease: bool) -> None:
    prefix = root / f"installed-{version}"
    output(
        root, "cmake", "--build", str(build), "--config", "Release", "--parallel", "2"
    )
    output(
        root,
        "cmake",
        "--install",
        str(build),
        "--config",
        "Release",
        "--prefix",
        str(prefix),
    )
    source = root / "consumer"
    source.mkdir(exist_ok=True)
    (source / "CMakeLists.txt").write_text(
        """cmake_minimum_required(VERSION 3.25)
project(consumer LANGUAGES C CXX)
find_package(rpr3_semantics ${REQUEST} CONFIG REQUIRED)
if(NOT rpr3_semantics_VERSION_FULL STREQUAL EXPECTED)
  message(FATAL_ERROR "Expected ${EXPECTED}, found ${rpr3_semantics_VERSION_FULL}")
endif()
if(NOT TARGET rpr3::semantics OR NOT TARGET rpr3::cabi)
  message(FATAL_ERROR "Missing package targets")
endif()
add_executable(consumer main.c)
target_link_libraries(consumer PRIVATE rpr3::cabi)
""",
        encoding="utf-8",
    )
    (source / "main.c").write_text(
        """#include <rpr3/cabi.h>
int main(void) {
    const rpr3_location value = {1.0, -2.0, 3.0};
    uint8_t wire[RPR3_LOCATION_BYTES];
    return rpr3_encode_location(&value, wire, sizeof(wire)) != 0 || wire[0] != 0x3f;
}
""",
        encoding="utf-8",
    )
    exact_request = f"-DREQUEST={_FIXTURE_VERSION};EXACT"
    build_dir = root / ("consumer-alpha" if prerelease else "consumer-final")
    args = [
        "cmake",
        "-S",
        str(source),
        f"-DCMAKE_PREFIX_PATH={prefix}",
        f"-DEXPECTED={version}",
    ]
    if prerelease:
        output(root, *args, "-B", str(build_dir))
        denied = run(
            [*args, "-B", str(root / "reject-alpha"), exact_request],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
        )
        if denied.returncode == 0 or version not in denied.stderr:
            raise AssertionError(
                f"Expected versioned discovery to reject the alpha: {denied.stderr}"
            )
    else:
        output(root, *args, "-B", str(build_dir), exact_request)
    output(root, "cmake", "--build", str(build_dir), "--config", "Release")
    print(f"Installed package discovery and C link: {version}", flush=True)


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--checkout", type=Path, default=Path("."), help="Git checkout to rehearse")
    parser.add_argument("--no-isolation", action="store_true", help="use installed build dependencies")
    args = parser.parse_args()
    checkout = args.checkout.resolve()
    with TemporaryDirectory(prefix="rpr-version-check-") as scratch:
        root = Path(scratch)
        fixture = root / "fixture"
        output(
            root,
            "git",
            "clone",
            "--quiet",
            "--no-local",
            "--no-tags",
            str(checkout),
            str(fixture),
        )
        output(
            fixture,
            "git",
            "checkout",
            "--quiet",
            "--detach",
            output(checkout, "git", "rev-parse", "HEAD"),
        )
        count = output(fixture, "git", "rev-list", "--count", "HEAD")
        check(fixture, root / "untagged", f"0.0.0.dev{count}")
        untagged = root / "untagged-source"
        untagged.mkdir()
        archive = root / "untagged.tar"
        output(fixture, "git", "archive", "--output", str(archive), "HEAD")
        with open_tar(archive) as tf:
            tf.extractall(untagged, filter="data")
        check(untagged, root / "untagged-archive", _VERSION_WITHOUT_GIT_OR_METADATA)
        output(fixture, "git", "tag", tag(_FIXTURE_ALPHA))
        check(fixture, root / "tagged", _FIXTURE_ALPHA)
        check_consumer(root, root / "tagged", _FIXTURE_ALPHA, prerelease=True)

        archive = root / "tagged.tar"
        output(fixture, "git", "archive", "--output", str(archive), tag(_FIXTURE_ALPHA))
        extracted = root / "tagged-source"
        extracted.mkdir()
        with open_tar(archive) as tf:
            tf.extractall(extracted, filter="data")
        check(extracted, root / "git-archive", _FIXTURE_ALPHA)

        dist = root / "dist"
        build_args = ["--no-isolation"] if args.no_isolation else []
        output(fixture, sys.executable, "-m", "build", *build_args, "--outdir", str(dist))
        sdist = next(dist.glob("*.tar.gz"))
        sdist_dir = root / "source-dist"
        sdist_dir.mkdir()
        with open_tar(sdist) as tf:
            if any(
                name.endswith(
                    (".zip", ".xml", "/record_semantics.py", "/record_semantics.hpp")
                )
                for name in tf.getnames()
            ):
                raise AssertionError(
                    "private Annex input or local prose in source distribution"
                )
            tf.extractall(sdist_dir, filter="data")
        check(next(sdist_dir.iterdir()), root / "sdist", _FIXTURE_ALPHA)
        wheel = next(dist.glob("*.whl"))
        with ZipFile(wheel) as zf:
            meta = next(
                name for name in zf.namelist() if name.endswith(".dist-info/METADATA")
            )
            metadata = BytesParser().parsebytes(zf.read(meta))
            assert metadata["Name"] == _FIXTURE_DISTRIBUTION
            assert metadata["Version"] == _FIXTURE_ALPHA
        print(output(fixture, sys.executable, "-m", "tools.check_wheel", str(wheel)))

        output(
            fixture,
            "git",
            "-c",
            "user.name=Version Test",
            "-c",
            "user.email=version-test@example.invalid",
            "commit",
            "--allow-empty",
            "-m",
            "Development fixture",
        )
        check(fixture, root / "past-tag", f"{_FIXTURE_ALPHA}.post1.dev1")
        output(fixture, "git", "tag", tag(_FIXTURE_VERSION))
        check(fixture, root / "final-tag", _FIXTURE_VERSION)
        check_consumer(root, root / "final-tag", _FIXTURE_VERSION, prerelease=False)


if __name__ == "__main__":
    main()
