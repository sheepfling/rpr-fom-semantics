#include <rpr3/cabi.h>
#include <rpr3/semantics.hpp>

#include <cstring>

static_assert(sizeof(rpr3_federate_identifier) == 4);
static_assert(sizeof(rpr3_entity_identifier) == 6);
static_assert(offsetof(rpr3_entity_identifier, entity_number) == 4);
static_assert(sizeof(rpr3_entity_type) == 8);
static_assert(offsetof(rpr3_entity_type, country_code) == 2);
static_assert(offsetof(rpr3_entity_type, extra) == 7);
static_assert(sizeof(rpr3_location) == 24);
static_assert(offsetof(rpr3_location, y_m) == 8 && offsetof(rpr3_location, z_m) == 16);

static_assert(sizeof(rpr3_orientation) == 12);
static_assert(offsetof(rpr3_orientation, theta_rad) == 4 && offsetof(rpr3_orientation, phi_rad) == 8);

namespace {

template <typename In, typename Out>
int32_t precheck(const In* in, Out* out, const size_t size, const size_t expected) noexcept {
    if (in == nullptr || out == nullptr) {
        return RPR3_NULL_ARGUMENT;
    }
    return size == expected ? RPR3_OK : RPR3_WRONG_SIZE;
}

std::span<const std::byte> bytes(const uint8_t* in, const size_t size) noexcept {
    return std::as_bytes(std::span{in, size});
}

} // namespace

extern "C" {

int32_t rpr3_encode_entity_identifier(
    const rpr3_entity_identifier* record, uint8_t* out, const size_t size) {
    if (const auto status = precheck(record, out, size, RPR3_ENTITY_IDENTIFIER_BYTES); status != RPR3_OK) {
        return status;
    }
    const auto value = rpr3::encode(rpr3::EntityIdentifier{
        .federate = {.site_id = record->federate.site_id, .application_id = record->federate.application_id},
        .entity_number = record->entity_number,
    });
    std::memcpy(out, value.data(), value.size());
    return RPR3_OK;
}

int32_t rpr3_decode_entity_identifier(
    const uint8_t* in, const size_t size, rpr3_entity_identifier* out) {
    if (const auto status = precheck(in, out, size, RPR3_ENTITY_IDENTIFIER_BYTES); status != RPR3_OK) {
        return status;
    }
    const auto value = rpr3::decode_entity_identifier(bytes(in, size));
    if (!value) {
        return RPR3_WRONG_SIZE;
    }
    *out = {
        .federate = {.site_id = value->federate.site_id, .application_id = value->federate.application_id},
        .entity_number = value->entity_number,
    };
    return RPR3_OK;
}

int32_t rpr3_encode_entity_type(
    const rpr3_entity_type* record, uint8_t* out, const size_t size) {
    if (const auto status = precheck(record, out, size, RPR3_ENTITY_TYPE_BYTES); status != RPR3_OK) {
        return status;
    }
    const auto value = rpr3::encode(rpr3::EntityType{
        .kind = record->kind, .domain = record->domain, .country_code = record->country_code,
        .category = record->category, .subcategory = record->subcategory,
        .specific = record->specific, .extra = record->extra,
    });
    std::memcpy(out, value.data(), value.size());
    return RPR3_OK;
}

int32_t rpr3_decode_entity_type(const uint8_t* in, const size_t size, rpr3_entity_type* out) {
    if (const auto status = precheck(in, out, size, RPR3_ENTITY_TYPE_BYTES); status != RPR3_OK) {
        return status;
    }
    const auto value = rpr3::decode_entity_type(bytes(in, size));
    if (!value) {
        return RPR3_WRONG_SIZE;
    }
    *out = {
        .kind = value->kind, .domain = value->domain, .country_code = value->country_code,
        .category = value->category, .subcategory = value->subcategory,
        .specific = value->specific, .extra = value->extra,
    };
    return RPR3_OK;
}

int32_t rpr3_encode_location(const rpr3_location* record, uint8_t* out, const size_t size) {
    if (const auto status = precheck(record, out, size, RPR3_LOCATION_BYTES); status != RPR3_OK) {
        return status;
    }
    const auto value = rpr3::encode(rpr3::Location{.x_m = record->x_m, .y_m = record->y_m, .z_m = record->z_m});
    if (!value) {
        return RPR3_NONFINITE_LOCATION;
    }
    std::memcpy(out, value->data(), value->size());
    return RPR3_OK;
}

int32_t rpr3_decode_location(const uint8_t* in, const size_t size, rpr3_location* out) {
    if (const auto status = precheck(in, out, size, RPR3_LOCATION_BYTES); status != RPR3_OK) {
        return status;
    }
    const auto value = rpr3::decode_location(bytes(in, size));
    if (!value) {
        return RPR3_NONFINITE_LOCATION;
    }
    *out = {.x_m = value->x_m, .y_m = value->y_m, .z_m = value->z_m};
    return RPR3_OK;
}

int32_t rpr3_encode_orientation(const rpr3_orientation* record, uint8_t* out, const size_t size) {
    if (const auto status = precheck(record, out, size, RPR3_ORIENTATION_BYTES); status != RPR3_OK) {
        return status;
    }
    const auto value = rpr3::encode(rpr3::Orientation{
        .psi_rad = record->psi_rad, .theta_rad = record->theta_rad, .phi_rad = record->phi_rad,
    });
    if (!value) {
        return RPR3_NONFINITE_ORIENTATION;
    }
    std::memcpy(out, value->data(), value->size());
    return RPR3_OK;
}

int32_t rpr3_decode_orientation(const uint8_t* in, const size_t size, rpr3_orientation* out) {
    if (const auto status = precheck(in, out, size, RPR3_ORIENTATION_BYTES); status != RPR3_OK) {
        return status;
    }
    const auto value = rpr3::decode_orientation(bytes(in, size));
    if (!value) {
        return RPR3_NONFINITE_ORIENTATION;
    }
    *out = {.psi_rad = value->psi_rad, .theta_rad = value->theta_rad, .phi_rad = value->phi_rad};
    return RPR3_OK;
}

} // extern "C"
