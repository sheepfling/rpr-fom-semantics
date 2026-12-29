# Writing batches of fixed-width records

Use [EncodeBuffer](codecs.md#encode-into-an-existing-python-buffer) when
writing many records into the same writable C-contiguous buffer. The writer
acquires its own view once per batch. It accepts the named codecs derived
from `rpr_fom.rpr3.FixedRecord`, including mixed record types. Variable-length arrays
and registry-driven encoding have separate contracts.

Each call to `writer.write(record, offset=0)` checks the declared layout
against the available bytes before packing. It returns the byte count and
keeps no cursor. A negative offset or insufficient space raises `ValueError`
without writing. Field errors may leave a partial record. Discard that region
before sending the batch. Closing releases the writer's view even if a
context exits with an exception. Caller-owned views stay valid. Writes after
close raise `ValueError`.

## Measurements

Run from the repository root with each interpreter of interest.

```sh
PYTHONPATH=src python3.12 tools/benchmark_encode_buffer_batches.py --samples 9
```

The benchmark prebuilds records and storage, verifies the bytes and boundary
sentinels, and checks that storage can resize after each method returns.
It times batches of 1, 4, 16, 64 and 256 records including view or writer
setup and release. A seeded shuffle varies method order after warmup.
The JSON includes individual samples and medians in nanoseconds per batch.

Local macOS arm64 medians in **microseconds per 256 records** follow.
The baseline uses `encode_into()` with one memoryview per batch on
`e3aa398`. The draft uses the record-owned method from `42e6c8f`.
The last two columns use the new code. Each revision ran separately.

| CPython | Record | Baseline | Draft | Writer | encode and copy |
| --- | --- | ---: | ---: | ---: | ---: |
| 3.12.16 | Location | 48.5 | 28.1 | 29.1 | 19.0 |
| 3.13.18 | Location | 57.2 | 31.8 | 30.8 | 19.1 |
| 3.14.10 | Location | 52.0 | 30.0 | 27.5 | 20.1 |
| 3.12.16 | RectVol1GeomRec | 93.7 | 68.1 | 73.8 | 111.3 |
| 3.13.18 | RectVol1GeomRec | 100.4 | 71.9 | 75.4 | 107.6 |
| 3.14.10 | RectVol1GeomRec | 95.7 | 73.1 | 72.1 | 114.2 |

The writer retained the batch advantage over repeated checked writes with
one shared API. The draft took less time for composites on 3.12 and 3.13.
For a single record, direct `encode_into(bytearray)` won over opening a writer.
For flat locations, copying `encode()` output was fastest if temporary bytes
were acceptable. Measure your own record mix before choosing a path.
