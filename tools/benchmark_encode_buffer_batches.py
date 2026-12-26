"""Fixed-record batch timings, including real view/writer lifetimes."""

from __future__ import annotations

import json
import platform
from argparse import ArgumentParser
from collections.abc import Callable
from random import Random
from statistics import median
from time import perf_counter_ns
from typing import TypedDict

from rpr_fom.rpr3 import EncodeBuffer, Location, Orientation
from rpr_fom.rpr3.composite_records import RectVol1GeomRec
from rpr_fom.rpr3.records import Dimension


class _Result(TypedDict):
    record: str
    batch_size: int
    median_ns_per_batch: dict[str, float]
    samples_ns_per_batch: dict[str, list[float]]


def _measure(batch: Callable[[], None], operations: int) -> float:
    start = perf_counter_ns()
    for _ in range(operations):
        batch()
    return (perf_counter_ns() - start) / operations


def _compare(count: int, composite: bool, samples: int) -> _Result:
    locations = [Location(float(i), float(i * 3 - 17), float(-i)) for i in range(count)]
    records = (
        [
            RectVol1GeomRec(p, Dimension(4.0, 5.0, 6.0), Orientation(0.0, 0.5, 1.0))
            for p in locations
        ]
        if composite
        else locations
    )
    size = records[0].wire_size
    jobs = list(zip(range(1, count * size + 1, size), records, strict=True))
    expected = b"!" + b"".join(record.encode() for record in records) + b"!"
    storage = bytearray(len(expected))

    def checked_bytearray() -> None:
        for offset, record in jobs:
            record.encode_into(storage, offset)

    def checked_view() -> None:
        with memoryview(storage) as view:
            for offset, record in jobs:
                record.encode_into(view, offset)

    def prepared() -> None:
        with EncodeBuffer(storage) as writer:
            for offset, record in jobs:
                writer.write(record, offset)

    def copy() -> None:
        with memoryview(storage) as view:
            for offset, record in jobs:
                view[offset : offset + size] = record.encode()

    modes = {
        "checked_bytearray": checked_bytearray,
        "checked_view": checked_view,
        "prepared": prepared,
        "encode_copy": copy,
    }
    measurements: dict[str, list[float]] = {name: [] for name in modes}
    for batch in modes.values():
        storage[:] = b"!" * len(expected)
        batch()
        assert storage == expected
        storage.append(33)  # No implementation may leave an export behind.
        storage.pop()
        _measure(batch, 512)
    order = list(modes)
    rng = Random(20261210)
    for _ in range(samples):
        rng.shuffle(order)
        for name in order:
            measurements[name].append(
                round(_measure(modes[name], max(350, 40_000 // count)), 1)
            )
    return _Result(
        record=type(records[0]).__name__,
        batch_size=count,
        median_ns_per_batch={k: round(median(v), 1) for k, v in measurements.items()},
        samples_ns_per_batch=measurements,
    )


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--samples", default=9, type=int)
    args = parser.parse_args()
    if args.samples < 1:
        parser.error("--samples must be positive")
    print(
        json.dumps(
            {
                "python": platform.python_version(),
                "machine": platform.machine(),
                "platform": platform.platform(),
                "rows": [
                    _compare(n, composite, args.samples)
                    for composite in (False, True)
                    for n in (1, 4, 16, 64, 256)
                ],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
