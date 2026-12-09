#ifndef RPR3_WIRE_SIZES_H
#define RPR3_WIRE_SIZES_H

/* HLA octets for standalone records, independent of native struct layout.
 * When embedded, a record may require alignment padding before it. */
enum {
    RPR3_FEDERATE_IDENTIFIER_BYTES = 4,
    RPR3_ENTITY_IDENTIFIER_BYTES = 6,
    RPR3_ENTITY_TYPE_BYTES = 8,
    RPR3_LOCATION_BYTES = 24,
    RPR3_ORIENTATION_BYTES = 12,
};

#endif
