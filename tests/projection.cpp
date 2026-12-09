#include <rpr3/projection.hpp>

#include <cstdint>
#include <iostream>
#include <string>

namespace p = rpr3::projection;
constexpr auto* base = p::lookup_module("RPR-Base_v3.0");
static_assert(base && p::get(base->root)->local_name() == "objectModel");
static_assert(p::first_child(*p::get(base->root), "dataTypes"));
static_assert(!p::get(0) && !p::get(UINT32_MAX));
constexpr auto identity = p::occurrences("attribute:HLAobjectRoot.BaseEntity.EntityIdentifier");
static_assert(!identity.empty() && p::first_child(*identity.begin(), "dataType")->text() == "EntityIdentifierStruct");
static_assert(p::occurrences("external_type:HLAfloat64BE").empty());

int main() {
    std::uint64_t digest = 14695981039346656037ULL;
    const auto update = [&digest](const std::string_view s) {
        for (const auto value : s) {
            digest = (digest ^ static_cast<unsigned char>(value)) * 1099511628211ULL;
        }
        digest = (digest ^ 0xFF) * 1099511628211ULL;
    };
    const auto number = [&update](const std::uint32_t i) { update(std::to_string(i)); };
    for (const auto& module : p::modules()) {
        update(module.name());
        number(module.root);
    }
    unsigned nodes = 0, attributes = 0, withheld = 0;
    for (p::NodeId i = 1; const auto* n = p::get(i); ++i) {
        ++nodes;
        update(n->tag());
        number(n->parent); number(n->first_child); number(n->child_count);
        number(n->first_attribute); number(n->attribute_count);
        update(n->text());
        number(static_cast<std::uint32_t>(n->text_state));
        withheld += n->text_state == p::TextState::withheld;
        for (const auto& attr : p::attributes(*n)) {
            ++attributes;
            update(attr.name());
            update(attr.value());
        }
        for (const auto& child : p::children(*n)) {
            if (child.parent != i) return 1;
        }
    }
    if (p::modules().size() != 15 || nodes != 49982 || attributes != 2091 || withheld != 2996) return 2;
    std::cout << digest << '\n';
}
