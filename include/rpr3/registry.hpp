#pragma once

#include <algorithm>
#include <cstddef>
#include <ranges>
#include <span>
#include <string_view>

namespace rpr3::registry {

struct Entry {
    std::string_view key;
    std::string_view name;
    std::string_view modules;
    std::string_view owner;        // Declaring record/type/class; parent for a class.
    std::string_view datatype;     // Exact registry key, not merely a type name.
    std::string_view selectors;    // Comma-separated exact enumerator keys.
    std::string_view literal;      // Exact XML value, including aliases or ranges.
    std::string_view encoding;
    std::string_view cardinality;
    std::string_view codec;        // Nonempty only for verified standalone codecs.
    std::size_t ordinal;            // One-based direct-member declaration order.

    [[nodiscard]] constexpr std::string_view kind() const noexcept {
        return key.substr(0, key.find(':'));
    }
};

namespace implementation {
using namespace std::string_view_literals;
inline constexpr Entry table[] = {
#include "registry_data.inc"
};
inline constexpr std::size_t child_indexes[] = {
#include "registry_children.inc"
};
} // namespace implementation

[[nodiscard]] constexpr std::span<const Entry> entries() noexcept {
    return implementation::table;
}

[[nodiscard]] constexpr const Entry* lookup(const std::string_view key) noexcept {
    const auto result = std::ranges::lower_bound(entries(), key, {}, &Entry::key);
    return result != entries().end() && result->key == key ? &*result : nullptr;
}

[[nodiscard]] constexpr auto children(const std::string_view owner) noexcept {
    const auto indices = std::span{implementation::child_indexes};
    const auto bounds = std::ranges::equal_range(indices, owner, {}, [](const std::size_t i) {
        return implementation::table[i].owner;
    });
    return bounds | std::views::transform([](const std::size_t i) -> const Entry& {
        return implementation::table[i];
    });
}

[[nodiscard]] constexpr const Entry* find_class_member(
    const std::string_view class_key, const std::string_view local_name) noexcept {
    const auto* scope = lookup(class_key);
    if (!scope) return nullptr;
    const auto kind = scope->kind();
    if (kind != "object_class" && kind != "interaction_class") return nullptr;
    const auto member_kind = kind == "object_class" ? "attribute" : "parameter";
    while (scope) {
        for (const auto& member : children(scope->key)) {
            if (member.kind() == member_kind && member.name == local_name) return &member;
        }
        scope = scope->owner.empty() ? nullptr : lookup(scope->owner);
    }
    return nullptr;
}

} // namespace rpr3::registry
