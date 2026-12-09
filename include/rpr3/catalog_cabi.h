#ifndef RPR3_CATALOG_CABI_H
#define RPR3_CATALOG_CABI_H

#include <rpr3/cabi_array_records.h>

#ifdef __cplusplus
extern "C" {
#endif

typedef struct rpr3_catalog_type {
    const char *key;
    size_t key_size;
} rpr3_catalog_type;

enum {
    RPR3_PROFILE_STRICT_HLA = 0,
    /* Value 1 was the retired provisional framing. Do not reuse it. */
    RPR3_PROFILE_RPR_3_0 = 2,
    /* C callers pass this explicitly for the Python/C++ default. */
    RPR3_PROFILE_DEFAULT = RPR3_PROFILE_RPR_3_0,
};

enum {
    RPR3_NODE_UNSIGNED = 0,
    RPR3_NODE_SIGNED = 1,
    RPR3_NODE_FLOAT32 = 2,
    RPR3_NODE_FLOAT64 = 3,
    RPR3_NODE_SEQUENCE = 4,
    RPR3_NODE_OPAQUE = 5,
};

enum {
    RPR3_CATALOG_UNSUPPORTED = 20,
    RPR3_CATALOG_INVALID_VALUE = 21,
    RPR3_CATALOG_LIMIT = 22,
    RPR3_CATALOG_ALLOCATION_FAILURE = 23,
};

/*
 * A preorder semantic value tree, separate from the wire encoding.
 *
 * Scalars use bits (signed integers use full 64-bit two's complement;
 * binary32 uses the low 32 bits, binary64 all 64), and unused fields are zero.
 * A sequence uses count for its immediate children; those subtrees follow it.
 * Opaque nodes use offset/count in a contiguous, fully consumed byte buffer.
 * reserved must be zero. No pointers, implicit native padding, or RTI data
 * enter the wire encoding through these nodes.
 */
typedef struct rpr3_catalog_node {
    uint64_t bits;
    size_t offset;
    size_t count;
    uint32_t kind;
    uint32_t reserved;
} rpr3_catalog_node;

/* Names are generated from Annex A. */
#include <rpr3/catalog_cabi_names.inc>

/*
 * Buffers and result-count pointers must be nonoverlapping. A null buffer
 * is allowed only with zero capacity. Use zero capacities to query lengths.
 * OK and INSUFFICIENT_CAPACITY return the required counts; the latter never
 * partially fills either buffer. Other failures leave counts/buffers alone.
 * Parsing uses a bounded tree (1,000,000 nodes; flat inputs max depth 64).
 */
RPR3_API int32_t rpr3_catalog_decode(
    rpr3_catalog_type type, uint32_t profile, const uint8_t *wire, size_t wire_size,
    rpr3_catalog_node *nodes, size_t node_capacity, uint8_t *opaque, size_t opaque_capacity,
    size_t *nodes_needed, size_t *opaque_needed);

RPR3_API int32_t rpr3_catalog_encode(
    rpr3_catalog_type type, uint32_t profile, const rpr3_catalog_node *nodes, size_t node_count,
    const uint8_t *opaque, size_t opaque_size, uint8_t *wire, size_t wire_capacity,
    size_t *wire_needed);

#ifdef __cplusplus
}
#endif

#endif
