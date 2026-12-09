#include <rpr3/cabi.h>
#include <string.h>
#include <math.h>

_Static_assert(RPR3_FEDERATE_IDENTIFIER_BYTES == 4, "federate identifier wire size");
_Static_assert(RPR3_ENTITY_IDENTIFIER_BYTES == 6, "entity identifier wire size");
_Static_assert(RPR3_ENTITY_TYPE_BYTES == 8, "entity type wire size");
_Static_assert(RPR3_LOCATION_BYTES == 24, "location wire size");
_Static_assert(RPR3_ORIENTATION_BYTES == 12, "orientation wire size");

int main(void) {
    const rpr3_entity_identifier id = {{1, 2}, 3};
    const uint8_t expected_id[] = {0, 1, 0, 2, 0, 3};
    uint8_t buf[RPR3_LOCATION_BYTES];
    rpr3_entity_identifier parsed = {{5, 5}, 5};
    if (rpr3_encode_entity_identifier(&id, buf, sizeof expected_id) != RPR3_OK
        || memcmp(buf, expected_id, sizeof expected_id) != 0
        || rpr3_decode_entity_identifier(buf, sizeof expected_id - 1, &parsed) != RPR3_WRONG_SIZE
        || parsed.entity_number != 5
        || rpr3_decode_entity_identifier(buf, sizeof expected_id, &parsed) != RPR3_OK
        || parsed.federate.site_id != 1 || parsed.federate.application_id != 2 || parsed.entity_number != 3) {
        return 1;
    }
    rpr3_entity_type type = {1, 2, 300, 4, 5, 6, 7};
    const uint8_t expected_type[] = {1, 2, 1, 44, 4, 5, 6, 7};
    if (rpr3_encode_entity_type(&type, buf, sizeof expected_type) != RPR3_OK
        || memcmp(buf, expected_type, sizeof expected_type)
        || rpr3_decode_entity_type(buf, sizeof expected_type, &type) != RPR3_OK
        || type.country_code != 300) {
        return 2;
    }
    rpr3_location special = {INFINITY, -INFINITY, NAN};
    const rpr3_location pos = {1.0, -2.0, -0.0};
    rpr3_location invalid = {INFINITY, 0, 0};
    if (rpr3_encode_location(NULL, buf, sizeof buf) != RPR3_NULL_ARGUMENT
        || rpr3_encode_location(&pos, buf, sizeof buf) != RPR3_OK
        || rpr3_decode_location(buf, sizeof buf, &invalid) != RPR3_OK
        || invalid.x_m != 1.0 || invalid.y_m != -2.0 || !signbit(invalid.z_m)) {
        return 3;
    }
    const rpr3_orientation angles = {0.25f, -0.5f, -0.0f};
    rpr3_orientation received = {9.0f, 9.0f, 9.0f};
    const uint8_t expected_angles[] = {0x3e,0x80,0,0,0xbf,0,0,0,0x80,0,0,0};
    const rpr3_orientation bad_angles = {INFINITY, 0, 0};
    if (rpr3_encode_orientation(&angles, buf, sizeof expected_angles) != RPR3_OK
        || memcmp(buf, expected_angles, sizeof expected_angles)
        || rpr3_decode_orientation(buf, sizeof expected_angles, &received) != RPR3_OK
        || received.psi_rad != 0.25f || received.theta_rad != -0.5f || !signbit(received.phi_rad)) {
        return 4;
    }
    if (rpr3_encode_location(&special, buf, sizeof buf) != RPR3_OK
        || rpr3_decode_location(buf, sizeof buf, &invalid) != RPR3_OK
        || invalid.x_m != INFINITY || invalid.y_m != -INFINITY || !isnan(invalid.z_m)
        || rpr3_encode_orientation(&bad_angles, buf, sizeof expected_angles) != RPR3_OK
        || rpr3_decode_orientation(buf, sizeof expected_angles, &received) != RPR3_OK
        || received.psi_rad != INFINITY) {
        return 5;
    }
    return 0;
}
