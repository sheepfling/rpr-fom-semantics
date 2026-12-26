#include <rpr3/catalog.hpp>
#include <rpr3/keys.hpp>
#include <iostream>
#include <string>

static_assert(rpr3::catalog::lookup("fixed_record:LocationStruct")->codec == "standalone");
static_assert(!rpr3::catalog::lookup("fixed_record:locationstruct"));
static_assert(rpr3::keys::object_class::BaseEntity == "HLAobjectRoot.BaseEntity");
static_assert(rpr3::keys::attribute::BaseEntity_EntityIdentifier == "HLAobjectRoot.BaseEntity.EntityIdentifier");

int main() {
    std::string_view previous;
    std::size_t total = 0;
    for (const auto& row : rpr3::catalog::symbols()) {
        const std::string actual = std::string{row.key} + '\t' + std::string{row.modules}
            + '\t' + std::string{row.detail.empty() ? "-" : row.detail} + '\t' + std::string{row.codec.empty() ? "-" : row.codec};
        std::cout << actual << '\n';
        if (previous >= row.key || !rpr3::catalog::lookup(row.key)) {
            return 3;
        }
        previous = row.key;
        ++total;
    }
    return !std::cout || total != 1238 ? 4 : 0;
}
