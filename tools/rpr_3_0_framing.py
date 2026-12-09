"""RPR 3.0 extra-variant framing backed by Annex B's HLA 1.3 OMT.

The first number is the observed octet count immediately *after* the
unsigned length. The second is the enclosing alignment used by this profile,
inferred from arm layouts and explicit padding in containing OMT records.
This is not the IEEE 1516.2-2025 extendable variant encoding.
"""

ANNEX_B_SHA256 = "d21d40a2edf2a62a6862463b18ceccd399c5a3f045bbd21488ab50f1c9b1708c"
ANNEX_B_OMT_SHA256 = "3ba7f2d6e01615eec4e96b7abf2cb27bf0c4e9b067c2e86cb5c2f7181863e505"

# (Explicit bytes after the length, enclosing alignment.)
EXTENDED_LAYOUTS = {
    "AttachedOrArticulatedPartParameterTypeVariantStruct": (3, 4),
    "DamageDescriptionVariantStruct": (0, 4),
    "EnvironmentRecVariantStruct": (0, 8),
    "FundamentalParameterSystemSpecificVariantStruct": (0, 4),
    "GridAxisDataVariantStruct": (3, 8),
    "GridDataRepresentationVariantStruct": (2, 4),
    "MinefieldSensorTypeVariantStruct": (1, 2),
    "ModeSDownlinkAircraftParameterVariantStruct": (0, 4),
    "ModeSInterrogatorCodeVariantStruct": (0, 4),
    "SensorTypeVariantStruct": (3, 4),
    "TransponderDeltaAltitudeVariantStruct": (1, 2),
    "TransponderRelativeAltitudeVariantStruct": (1, 2),
    "VariableParameterVariantStruct": (3, 4),
}
# The OMT shows 3 padding bytes after the 9-byte first delta record
# when nested ahead of DeltaBarometricAltitudeStruct.
RECORD_ALIGNMENTS = {
    "DeltaBarometricAltitudeStruct": 4,
    "DeltaMode5SAltitudeStruct": 4,
}
