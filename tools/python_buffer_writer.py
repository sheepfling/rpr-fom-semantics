"""Emit the experimental prevalidated-buffer entry for a fixed record."""

from __future__ import annotations


def prepared_writer(width: str | int) -> list[str]:
    """Use the declared width rather than a possibly overridden class attribute."""
    return [
        "",
        "    def encode_into_prepared(self, buffer: EncodeBuffer, offset: int = 0) -> int:",
        '        """Write into a prepared buffer without repeating its shape validation."""',
        "        if type(offset) is not int:",
        "            offset = index(offset)",
        "        wire = buffer._wire",
        f"        if offset < 0 or offset > len(wire) - {width}:",
        '            raise ValueError("encode_into record region is outside the buffer")',
        "        self._pack_into(wire, offset)",
        f"        return {width}",
    ]
