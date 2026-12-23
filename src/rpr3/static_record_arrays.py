"""Count-prefixed arrays of constant-width record values."""

from collections.abc import Mapping

from ._record_array import Record, RecordArray
from ._static_record_arrays import CODECS

__all__ = [
    "Record",
    "RecordArray",
    "codecs",
]


def codecs() -> Mapping[str, RecordArray]:
    """Look up record array codecs by exact Annex A registry key."""
    return CODECS
