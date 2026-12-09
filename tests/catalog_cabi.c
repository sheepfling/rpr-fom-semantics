#include <rpr3/catalog_cabi.h>
#include <stdio.h>
#include <string.h>

int main(void) {
    const rpr3_catalog_type type = rpr3_type_fixed_record_LocationStruct;
    const unsigned char expected[] = {
        0x3f,0xf0,0,0,0,0,0,0, 0x40,0,0,0,0,0,0,0, 0x40,0x08,0,0,0,0,0,0,
    };
    rpr3_catalog_node input[4] = {
        {.count = 3, .kind = RPR3_NODE_SEQUENCE},
        {.bits = UINT64_C(0x3ff0000000000000), .kind = RPR3_NODE_FLOAT64},
        {.bits = UINT64_C(0x4000000000000000), .kind = RPR3_NODE_FLOAT64},
        {.bits = UINT64_C(0x4008000000000000), .kind = RPR3_NODE_FLOAT64},
    };
    if (rpr3_field_LocationStruct_X != 0 || rpr3_field_LocationStruct_Z != 2) return 1;
    size_t wire_needed = 0;
    unsigned char wire[25];
    memset(wire, 0x5a, sizeof wire);
    if (rpr3_catalog_encode(type, 0, input, 4, NULL, 0, wire, 23, &wire_needed)
        != RPR3_INSUFFICIENT_CAPACITY || wire_needed != 24 || wire[0] != 0x5a) return 2;
    if (rpr3_catalog_encode(type, 0, input, 4, NULL, 0, wire, sizeof wire, &wire_needed)
        || memcmp(wire, expected, sizeof expected) || wire[24] != 0x5a) return 3;
    size_t nodes_needed = 0, bytes_needed = 0;
    rpr3_catalog_node out[5] = {{.bits = 123}};
    if (rpr3_catalog_decode(type, 0, wire, 24, out, 3, NULL, 0, &nodes_needed, &bytes_needed)
        != RPR3_INSUFFICIENT_CAPACITY || out[0].bits != 123 || nodes_needed != 4 || bytes_needed) return 4;
    if (rpr3_catalog_decode(type, 0, wire, 24, out, 5, NULL, 0, &nodes_needed, &bytes_needed)) return 5;
    for (size_t i = 0; i < 4; ++i) {
        if (out[i].kind != input[i].kind || out[i].bits != input[i].bits
            || out[i].count != input[i].count) return 6;
    }
    input[0].count = 6;
    wire_needed = 17;
    if (rpr3_catalog_encode(type, 0, input, 4, NULL, 0, wire, sizeof wire, &wire_needed)
        != RPR3_CATALOG_INVALID_VALUE || wire_needed != 17) return 7;

    const rpr3_catalog_type extension =
        rpr3_type_variant_record_AttachedOrArticulatedPartParameterTypeVariantStruct;
    const unsigned char framed[] = {0x28,0,0,0,2,0,0,0,0xf1,0x22};
    if (rpr3_catalog_decode(extension, 2, framed, sizeof framed,
        out, 5, NULL, 0, &nodes_needed, &bytes_needed) != RPR3_CATALOG_INVALID_VALUE) return 13;
    unsigned char opaque[3] = {0x77,0x77,0x77};
    if (rpr3_catalog_decode(extension, RPR3_PROFILE_STRICT_HLA, framed, sizeof framed,
        out, 5, opaque, 3, &nodes_needed, &bytes_needed) != RPR3_CATALOG_UNSUPPORTED) return 8;
    if (rpr3_catalog_decode(extension, RPR3_PROFILE_RPR_3_0, framed, sizeof framed,
        out, 5, opaque, 1, &nodes_needed, &bytes_needed) != RPR3_INSUFFICIENT_CAPACITY
        || opaque[0] != 0x77 || bytes_needed != 2 || nodes_needed != 3) return 9;
    if (rpr3_catalog_decode(extension, RPR3_PROFILE_DEFAULT, framed, sizeof framed,
        out, 5, opaque, 3, &nodes_needed, &bytes_needed) || opaque[2] != 0x77
        || opaque[0] != 0xf1 || opaque[1] != 0x22 || out[2].kind != RPR3_NODE_OPAQUE) return 10;
    if (rpr3_catalog_encode(extension, RPR3_PROFILE_DEFAULT, out, 3, opaque, 2,
        wire, sizeof wire, &wire_needed) || wire_needed != sizeof framed
        || memcmp(wire, framed, sizeof framed)) return 11;
    if (RPR3_PROFILE_DEFAULT != 1) return 14;
    if (rpr3_catalog_decode(extension, 1, framed, sizeof framed,
        out, 5, opaque, 3, &nodes_needed, &bytes_needed)
        || nodes_needed != 3 || bytes_needed != 2 || out[2].kind != RPR3_NODE_OPAQUE
        || opaque[0] != 0xf1 || opaque[1] != 0x22) return 15;
    if (rpr3_catalog_encode(extension, 1, out, 3, opaque, 2,
        wire, sizeof wire, &wire_needed) || wire_needed != sizeof framed
        || memcmp(wire, framed, sizeof framed)) return 16;
    if (rpr3_catalog_encode(extension, 2, out, 3, opaque, 2,
        wire, sizeof wire, &wire_needed) != RPR3_CATALOG_INVALID_VALUE) return 17;
    out[2].offset = 1;
    if (rpr3_catalog_encode(extension, RPR3_PROFILE_RPR_3_0, out, 3, opaque, 3,
        wire, sizeof wire, &wire_needed) != RPR3_CATALOG_INVALID_VALUE) return 12;
    return 0;
}
