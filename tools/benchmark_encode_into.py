"""Measure installed fixed-width codecs; no third-party benchmark dependencies."""

from __future__ import annotations

import argparse
import gc
import platform
import statistics
import sys
import timeit
import tracemalloc
from contextlib import ExitStack
from importlib.metadata import version

import rpr3
from rpr3 import Location, Orientation, _LOCATION, _write_into
from rpr3.composite_records import RectVol1GeomRec
from rpr3.records import Dimension, _DIMENSION


class CustomLocation(Location):
    def encode(self) -> bytes:
        return Location(self.x_m + 3, self.y_m, self.z_m).encode()


def build_cases(record, view, storage, prepared):
    size = len(record.encode())
    bound = record._pack_into

    def copy(offset: int) -> None:
        view[offset:offset + size] = record.encode()

    immutable = record.encode()

    def copy_only(offset: int) -> None:
        view[offset:offset + size] = immutable

    def view_and_pack(offset: int) -> None:
        with memoryview(storage) as fresh:
            record._pack_into(fresh, offset)

    modes = {
        "encode+copy": copy,
        "copy-only": copy_only,
        "public bytearray": lambda offset: record.encode_into(storage, offset),
        "public memoryview": lambda offset: record.encode_into(view, offset),
        "helper memoryview": lambda offset: _write_into(view, offset, size, record._pack_into),
        "helper prebound": lambda offset: _write_into(view, offset, size, bound),
        "direct record pack": lambda offset: record._pack_into(view, offset),
        "fresh view + direct": view_and_pack,
    }
    if prepared is not None:
        modes["prepared"] = lambda offset: record.encode_into_prepared(prepared, offset)
    if type(record) is Location:
        modes["direct Struct"] = lambda offset: _LOCATION.pack_into(
            view, offset, record.x_m, record.y_m, record.z_m
        )
    if type(record) is Dimension:
        modes["direct Struct"] = lambda offset: _DIMENSION.pack_into(
            view, offset, record.x_axis_length, record.y_axis_length, record.z_axis_length
        )
    return modes, immutable


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--number", type=int, default=100_000)
    parser.add_argument("--repeat", type=int, default=7)
    args = parser.parse_args()
    print(sys.version.splitlines()[0], platform.platform(), platform.machine())
    print(rpr3.__file__, version("siso-rpr3"))
    location = Location(1.0, 2.0, 3.0)
    dimension = Dimension(4.0, 5.0, 6.0)
    orientation = Orientation(0.0, 0.5, 1.0)
    records = {
        "Location": location,
        "Dimension": dimension,
        "RectVol1GeomRec": RectVol1GeomRec(location, dimension, orientation),
        "RectVol1GeomRec subclass": RectVol1GeomRec(
            CustomLocation(1., 2., 3.), dimension, orientation
        ),
    }
    print("ns/write, median; peak traced temporary bytes (one separate write after warmup)")
    for label, record in records.items():
        n = len(record.encode())
        with ExitStack() as context:
            storage = bytearray(256 * n + 2)
            view = context.enter_context(memoryview(storage))
            writer = getattr(rpr3, "EncodeBuffer", None)
            prepared = context.enter_context(writer(storage)) if writer else None
            modes, expected = build_cases(record, view, storage, prepared)
            print(f"\n{label} ({n} bytes)")
            med = lambda xs: round(statistics.median(xs), 1)
            base_encode = timeit.repeat(record.encode, number=args.number, repeat=args.repeat)
            print(f"{'immutable encode':25} {med(x * 1e9 / args.number for x in base_encode):7.1f}")
            for name, mode in modes.items():
                storage[:] = b"!" * len(storage)
                mode(1)
                assert storage[:1] == b"!" and storage[1:1+n] == expected and storage[1+n:] == b"!" * (len(storage)-n-1)
                single = timeit.repeat(lambda: mode(1), number=args.number, repeat=args.repeat)
                offsets = tuple(range(1, 1 + 256 * n, n))

                def batch() -> None:
                    for offset in offsets:
                        mode(offset)

                count = max(1, args.number // len(offsets))
                stream = timeit.repeat(batch, number=count, repeat=args.repeat)
                mode(1)
                gc.collect()
                tracemalloc.start()
                mode(1)
                _, peak = tracemalloc.get_traced_memory()
                tracemalloc.stop()
                print(
                    f"{name:25} {med(x * 1e9 / args.number for x in single):7.1f} "
                    f"{med(x * 1e9 / (count * len(offsets)) for x in stream):7.1f} {peak:5}"
                )


if __name__ == "__main__":
    main()
