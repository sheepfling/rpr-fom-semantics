# Reusing a validated buffer for fixed-record encoding

This is a local experiment against main at
`d55fb5215a1149fc56970e7495416ae46f58ad9a`. It is not an API promise.

The shipped `encode_into(buffer, offset)` uses a checked helper; it no
longer has the outer exact-type dispatch described in the earlier PR
snapshot. A nested exact built-in still writes directly. A nested other
type calls its `encode()` and checks the bytes against the declared field
width. That nested behavior is documented and regression-tested. An
override of the outer value's `encode()` does not change its inherited
`encode_into()`; this experiment preserves that distinction.

## Candidate and use

```python
from rpr3 import EncodeBuffer, Location

value = Location(1, 2, 3)
storage = bytearray(128)
with EncodeBuffer(storage) as target:
    width = value.encode_into_prepared(target, 8)
    value.encode_into_prepared(target, 8 + width)
assert storage[8:32] == value.encode()
```

The prepared target acquires its own export, validates shape and
writability once, and casts to a byte view without copying when needed.
The exporter cannot be resized while it is retained. Close it explicitly
or use the context manager; the caller's original view is never released.
Each write still checks byte offset and full declared width before the
first write. Field errors may leave a partial record, as in the current
API. Use external synchronization when sharing buffers across threads.

The prepared entry point deliberately has a different name: the first
prototype dispatched on the argument type inside every `encode_into()`
and added overhead even for callers without a prepared target. The final
experiment leaves normal writes unchanged. The prepared method is emitted
by the three fixed-record generators and supplied explicitly for the four
handwritten encodable records. No wire format, codec field layout, or
C/C++ code changes.

## Reproduction

Build both wheels in separate checkouts and use a fresh virtual environment
per wheel. Run the following command from outside both checkouts, with an
absolute path to the benchmark script from the experimental tree. The
baseline will not have the prepared mode. Use the same interpreter build:

```sh
python3.12 -m venv /tmp/rpr-consumer
/tmp/rpr-consumer/bin/python -m pip install /path/to/wheel.whl
/tmp/rpr-consumer/bin/python -I /path/to/tools/benchmark_encode_into.py \
  --number 150000 --repeat 7
```

The script verifies bytes and sentinels for each mode. It reports median
nanoseconds for a fixed offset and for batches of 256 increasing offsets.
Observed medians include Python wrapper and loop overhead and should not
be subtracted as perfectly additive component costs. Independently reported
one-write tracemalloc peaks describe traced temporary memory, not total
allocations or actual wire-byte traffic. The copied-bytes control reuses a
prebuilt payload; `encode+copy` creates it in the timed path. Direct
`_pack_into` and direct `Struct.pack_into` are comparison floors, not safe
substitutes for the checked API.

Benchmarked on an arm64 MBP, CPython 3.12.16. Do not extrapolate these
results to x86-64, real network I/O, or GIL-free concurrent writes. See
the paired benchmark transcripts for timings and the verification report
for recommendations and tested coverage.

## Batch lifetime benchmark

The companion benchmark includes opening and releasing one view or prepared
writer per batch. It writes different values at adjacent byte offsets and
checks all bytes, both exterior sentinels, and that storage can resize after
the batch. Run from outside the checkout against the installed candidate:

```sh
/path/to/venv/bin/python -I /path/to/repo/tools/benchmark_encode_buffer_batches.py
```

The JSON output includes nine timing samples and their median for each
batch size and method. Methods are interleaved in seeded order. On one
arm64 macOS machine across CPython 3.12–3.15, the prepared path was slower
than ordinary checked writes for a single 48-byte composite, faster at
the next sampled size of four, and 22–24% faster than a reused checked
view at 256. The single-write winner on this composite was ordinary
`encode_into()`; for the scalar `Location`, immutable encode plus copy
won on elapsed time even at 256, but that path still copies. These
measurements are workload evidence, not a universal crossover guarantee.
