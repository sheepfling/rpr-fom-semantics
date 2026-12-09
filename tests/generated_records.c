#include <rpr3/cabi_records.h>
#include <string.h>

int main(void) {
    rpr3_scaled_world_orientation_quaternion value = {0xabcd, 1, -2, 0.5};
    const uint8_t expected[] = {0xab, 0xcd, 0, 0, 0x3f, 0x80, 0, 0,
                               0xc0, 0, 0, 0, 0x3f, 0, 0, 0};
    uint8_t wire[RPR3_SCALED_WORLD_ORIENTATION_QUATERNION_BYTES];
    rpr3_scaled_world_orientation_quaternion out = {1, 0, 0, 0};
    if (rpr3_scaled_world_orientation_quaternion_encode(&value, wire, sizeof wire) != RPR3_OK
        || memcmp(wire, expected, sizeof expected) != 0
        || rpr3_scaled_world_orientation_quaternion_decode(wire, sizeof wire - 1, &out) != RPR3_WRONG_SIZE
        || out.scaled0 != 1
        || rpr3_scaled_world_orientation_quaternion_decode(wire, sizeof wire, &out) != RPR3_OK
        || out.scaled0 != value.scaled0 || out.x != value.x || out.y != value.y || out.z != value.z) {
        return 1;
    }
    return 0;
}
