#pragma once

#include <algorithm>
#include <cstdint>
#include <iterator>
#include <ranges>
#include <span>
#include <string_view>

namespace rpr3::projection {

using NodeId = std::uint32_t; // Zero represents no node.
enum class TextState : std::uint32_t { absent, present, withheld };

struct Node {
    std::uint32_t tag_index;
    NodeId parent;
    NodeId first_child;
    std::uint32_t child_count;
    std::uint32_t first_attribute;
    std::uint32_t attribute_count;
    std::uint32_t text_index;
    TextState text_state;

    [[nodiscard]] constexpr std::string_view tag() const noexcept;
    [[nodiscard]] constexpr std::string_view local_name() const noexcept;
    [[nodiscard]] constexpr std::string_view text() const noexcept;
};

struct Attribute {
    std::uint32_t name_index;
    std::uint32_t value_index;

    [[nodiscard]] constexpr std::string_view name() const noexcept;
    [[nodiscard]] constexpr std::string_view value() const noexcept;
};

struct Module {
    std::uint32_t name_index;
    NodeId root;

    [[nodiscard]] constexpr std::string_view name() const noexcept;
};

namespace implementation {
using namespace std::string_view_literals;
inline constexpr std::string_view strings[] = {
#include "projection_strings.inc"
};
inline constexpr Node nodes[] = {
#include "projection_nodes.inc"
};
inline constexpr Attribute attributes[] = {
#include "projection_attributes.inc"
};
struct Binding {
    std::uint32_t key_index;
    NodeId node;
};
inline constexpr Binding bindings[] = {
#include "projection_bindings.inc"
};
inline constexpr Module modules[] = {
#include "projection_modules.inc"
};
} // namespace implementation

constexpr std::string_view Node::tag() const noexcept {
    return implementation::strings[tag_index];
}
constexpr std::string_view Node::local_name() const noexcept {
    const auto qualified = tag();
    const auto brace = qualified.find('}');
    return brace == std::string_view::npos ? qualified : qualified.substr(brace + 1);
}
constexpr std::string_view Node::text() const noexcept {
    return implementation::strings[text_index];
}
constexpr std::string_view Attribute::name() const noexcept {
    return implementation::strings[name_index];
}
constexpr std::string_view Attribute::value() const noexcept {
    return implementation::strings[value_index];
}
constexpr std::string_view Module::name() const noexcept {
    return implementation::strings[name_index];
}

[[nodiscard]] constexpr std::span<const Module> modules() noexcept {
    return implementation::modules;
}
[[nodiscard]] constexpr const Node* get(const NodeId id) noexcept {
    return id && id < std::size(implementation::nodes) ? &implementation::nodes[id] : nullptr;
}
[[nodiscard]] constexpr auto children(const Node& node) noexcept {
    return std::views::iota(node.first_child, node.first_child + node.child_count)
        | std::views::transform([](const NodeId id) -> const Node& { return implementation::nodes[id]; });
}
[[nodiscard]] constexpr std::span<const Attribute> attributes(const Node& node) noexcept {
    return std::span{implementation::attributes}.subspan(node.first_attribute, node.attribute_count);
}
[[nodiscard]] constexpr const Node* first_child(
    const Node& node, const std::string_view local_name) noexcept {
    for (const auto& child : children(node)) {
        if (child.local_name() == local_name) return &child;
    }
    return nullptr;
}
[[nodiscard]] constexpr auto occurrences(const std::string_view registry_key) noexcept {
    const auto bindings = std::span{implementation::bindings};
    const auto matches = std::ranges::equal_range(bindings, registry_key, {}, [](const auto& item) {
        return implementation::strings[item.key_index];
    });
    return matches | std::views::transform([](const auto& item) -> const Node& {
        return implementation::nodes[item.node];
    });
}

[[nodiscard]] constexpr const Module* lookup_module(const std::string_view name) noexcept {
    for (const auto& module : modules()) {
        if (module.name() == name) return &module;
    }
    return nullptr;
}

} // namespace rpr3::projection
