#include <rpr3/registry.hpp>

#include <array>
#include <iostream>
#include <string>

namespace registry = rpr3::registry;

constexpr auto* aircraft_id = registry::find_class_member(
    "object_class:HLAobjectRoot.BaseEntity.PhysicalEntity.Platform.Aircraft", "EntityIdentifier");
static_assert(aircraft_id && aircraft_id->owner == "object_class:HLAobjectRoot.BaseEntity");
static_assert(aircraft_id->datatype == "fixed_record:EntityIdentifierStruct");
static_assert(registry::lookup("external_type:HLAfloat32BE"));
static_assert(!registry::lookup("field:LocationStruct.x"));
static_assert((*registry::children("fixed_record:LocationStruct").begin()).name == "X");

int main() {
    for (const auto& row : registry::entries()) {
        const std::array fields{
            row.key, row.name, row.modules, row.owner, row.datatype, row.selectors,
            row.literal, row.encoding, row.cardinality, row.codec,
        };
        for (const auto value : fields) std::cout << value << '\t';
        std::cout << row.ordinal << '\n';
        if (registry::lookup(row.key) != &row) return 4;
        if ((!row.owner.empty() && !registry::lookup(row.owner))
            || (!row.datatype.empty() && !registry::lookup(row.datatype))) return 5;
    }
    return std::cout ? 0 : 6;
}
