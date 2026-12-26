"""RPR 3.0 extra-variant framing backed by Annex B's HLA 1.3 OMT.

Padding follows the unsigned length. The enclosing alignment is
inferred from arm layouts and explicit padding in containing OMT records.
This is not the IEEE 1516.2-2025 extendable variant encoding.
"""

from dataclasses import dataclass
from types import MappingProxyType
from typing import Final

ANNEX_B_SHA256: Final = "d21d40a2edf2a62a6862463b18ceccd399c5a3f045bbd21488ab50f1c9b1708c"
ANNEX_B_OMT_SHA256: Final = "3ba7f2d6e01615eec4e96b7abf2cb27bf0c4e9b067c2e86cb5c2f7181863e505"


@dataclass(frozen=True, slots=True)
class Framing:
    padding: int
    alignment: int


EXTENDED_LAYOUTS: Final = MappingProxyType({
    "AttachedOrArticulatedPartParameterTypeVariantStruct": Framing(3, 4),
    "DamageDescriptionVariantStruct": Framing(0, 4),
    "EnvironmentRecVariantStruct": Framing(0, 8),
    "FundamentalParameterSystemSpecificVariantStruct": Framing(0, 4),
    "GridAxisDataVariantStruct": Framing(3, 8),
    "GridDataRepresentationVariantStruct": Framing(2, 4),
    "MinefieldSensorTypeVariantStruct": Framing(1, 2),
    "ModeSDownlinkAircraftParameterVariantStruct": Framing(0, 4),
    "ModeSInterrogatorCodeVariantStruct": Framing(0, 4),
    "SensorTypeVariantStruct": Framing(3, 4),
    "TransponderDeltaAltitudeVariantStruct": Framing(1, 2),
    "TransponderRelativeAltitudeVariantStruct": Framing(1, 2),
    "VariableParameterVariantStruct": Framing(3, 4),
})
# The OMT shows 3 padding bytes after the 9-byte first delta record
# when nested ahead of DeltaBarometricAltitudeStruct.
RECORD_ALIGNMENTS: Final = MappingProxyType({
    "DeltaBarometricAltitudeStruct": 4,
    "DeltaMode5SAltitudeStruct": 4,
})
