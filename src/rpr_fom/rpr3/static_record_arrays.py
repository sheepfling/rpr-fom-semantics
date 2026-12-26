"""Count-prefixed arrays of constant-width record values."""

from collections.abc import Mapping

from ._static_record_arrays import CODECS
from ._wire_records import Record, RecordArray

__all__ = [
    "Record",
    "RecordArray",
    "codecs",
]


def codecs() -> Mapping[str, RecordArray]:
    """Look up record array codecs by exact Annex A registry key."""
    return CODECS
