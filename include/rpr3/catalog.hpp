#pragma once

#include <algorithm>
#include <iterator>
#include <optional>
#include <span>
#include <string_view>

namespace rpr3::catalog {

struct Symbol {
    std::string_view key;
    // Comma-separated contributing modules for repeated class declarations.
    std::string_view modules;
    // Datatype for a field/attribute, exact XML literal for an enumerator.
    std::string_view detail;
    // Empty means catalog-only; do not infer codec availability from the name.
    std::string_view codec;
};

namespace implementation {
inline constexpr Symbol table[] = {
#include "catalog_data.inc"
};
} // namespace implementation

[[nodiscard]] constexpr std::span<const Symbol> symbols() noexcept {
    return implementation::table;
}

[[nodiscard]] constexpr std::optional<Symbol> lookup(const std::string_view key) noexcept {
    const auto entries = symbols();
    const auto result = std::lower_bound(entries.begin(), entries.end(), key,
        [](const Symbol& entry, const std::string_view wanted) { return entry.key < wanted; });
    if (result == entries.end() || result->key != key) {
        return std::nullopt;
    }
    return *result;
}

} // namespace rpr3::catalog
