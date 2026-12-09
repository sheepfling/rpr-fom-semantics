#ifndef RPR3_CABI_H
#define RPR3_CABI_H

#include <stddef.h>
#include <stdint.h>

#if defined(_WIN32)
#  if defined(RPR3_CABI_BUILD)
#    define RPR3_API __declspec(dllexport)
#  else
#    define RPR3_API __declspec(dllimport)
#  endif
#elif defined(__GNUC__)
#  define RPR3_API __attribute__((visibility("default")))
#else
#  define RPR3_API
#endif

#ifdef __cplusplus
extern "C" {
#endif

typedef struct rpr3_federate_identifier {
    uint16_t site_id;
    uint16_t application_id;
} rpr3_federate_identifier;

typedef struct rpr3_entity_identifier {
    rpr3_federate_identifier federate;
    uint16_t entity_number;
} rpr3_entity_identifier;

typedef struct rpr3_entity_type {
    uint8_t kind;
    uint8_t domain;
    uint16_t country_code;
    uint8_t category;
    uint8_t subcategory;
    uint8_t specific;
    uint8_t extra;
} rpr3_entity_type;

typedef struct rpr3_location {
    double x_m;
    double y_m;
    double z_m;
} rpr3_location;

typedef struct rpr3_orientation {
    float psi_rad;
    float theta_rad;
    float phi_rad;
} rpr3_orientation;

enum {
    RPR3_OK = 0,
    RPR3_NULL_ARGUMENT = 1,
    RPR3_WRONG_SIZE = 2,
    /* Reserved legacy status codes; wire codecs do not emit them. */
    RPR3_NONFINITE_LOCATION = 3,
    RPR3_NONFINITE_ORIENTATION = 4,
    RPR3_ENTITY_IDENTIFIER_BYTES = 6,
    RPR3_ENTITY_TYPE_BYTES = 8,
    RPR3_LOCATION_BYTES = 24,
    RPR3_ORIENTATION_BYTES = 12,
};

/* Sizes are exact wire sizes. Caller owns storage. Failure preserves output. */
RPR3_API int32_t rpr3_encode_entity_identifier(
    const rpr3_entity_identifier *record, uint8_t *out, size_t size);
RPR3_API int32_t rpr3_decode_entity_identifier(
    const uint8_t *in, size_t size, rpr3_entity_identifier *out);
RPR3_API int32_t rpr3_encode_entity_type(
    const rpr3_entity_type *record, uint8_t *out, size_t size);
RPR3_API int32_t rpr3_decode_entity_type(
    const uint8_t *in, size_t size, rpr3_entity_type *out);
RPR3_API int32_t rpr3_encode_location(
    const rpr3_location *record, uint8_t *out, size_t size);
RPR3_API int32_t rpr3_decode_location(
    const uint8_t *in, size_t size, rpr3_location *out);

RPR3_API int32_t rpr3_encode_orientation(
    const rpr3_orientation *record, uint8_t *out, size_t size);
RPR3_API int32_t rpr3_decode_orientation(
    const uint8_t *in, size_t size, rpr3_orientation *out);

#ifdef __cplusplus
}
#endif
#endif
