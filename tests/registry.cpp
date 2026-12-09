#include <rpr3/registry.hpp>

#include <array>
#include <fstream>
#include <string>

namespace registry = rpr3::registry;

constexpr auto* aircraft_id = registry::find_class_member(
    "object_class:HLAobjectRoot.BaseEntity.PhysicalEntity.Platform.Aircraft", "EntityIdentifier");
static_assert(aircraft_id && aircraft_id->owner == "object_class:HLAobjectRoot.BaseEntity");
static_assert(aircraft_id->datatype == "fixed_record:EntityIdentifierStruct");
static_assert(registry::lookup("external_type:HLAfloat32BE"));
static_assert(!registry::lookup("field:LocationStruct.x"));
static_assert((*registry::children("fixed_record:LocationStruct").begin()).name == "X");

int main(int argc, char* argv[]) {
    if (argc != 2) return 1;
    std::ifstream file(argv[1], std::ios::binary);
    if (!file) return 2;
    std::string actual;
    for (const auto& row : registry::entries()) {
        if (!std::getline(file, actual)) return 3;
        const std::array fields{
            row.key, row.name, row.modules, row.owner, row.datatype, row.selectors,
            row.literal, row.encoding, row.cardinality, row.codec,
        };
        std::string expected;
        for (const auto value : fields) {
            expected.append(value);
            expected.push_back('\t');
        }
        expected += std::to_string(row.ordinal);
        if (actual != expected) return 4;
        if ((!row.owner.empty() && !registry::lookup(row.owner))
            || (!row.datatype.empty() && !registry::lookup(row.datatype))) return 5;
    }
    return !std::getline(file, actual) && file.eof() ? 0 : 6;
}
