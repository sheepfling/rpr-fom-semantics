#include <rpr3/catalog.hpp>
#include <rpr3/keys.hpp>
#include <fstream>
#include <string>

static_assert(rpr3::catalog::lookup("fixed_record:LocationStruct")->codec == "standalone");
static_assert(!rpr3::catalog::lookup("fixed_record:locationstruct"));
static_assert(rpr3::keys::object_class::BaseEntity == "HLAobjectRoot.BaseEntity");
static_assert(rpr3::keys::attribute::BaseEntity_EntityIdentifier == "HLAobjectRoot.BaseEntity.EntityIdentifier");

int main(int argc, char** argv) {
    if (argc != 2) {
        return 1;
    }
    std::ifstream expected(argv[1]);
    std::string line;
    std::string_view previous;
    std::size_t total = 0;
    for (const auto& row : rpr3::catalog::symbols()) {
        if (!std::getline(expected, line)) {
            return 2;
        }
        const std::string actual = std::string{row.key} + '\t' + std::string{row.modules}
            + '\t' + std::string{row.detail.empty() ? "-" : row.detail} + '\t' + std::string{row.codec.empty() ? "-" : row.codec};
        if (actual != line || previous >= row.key || !rpr3::catalog::lookup(row.key)) {
            return 3;
        }
        previous = row.key;
        ++total;
    }
    return std::getline(expected, line) || total != 1238 ? 4 : 0;
}
