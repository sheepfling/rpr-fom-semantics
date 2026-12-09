#include <rpr3/catalog_cabi.h>
#include <rpr3/dynamic.hpp>

#include <cstring>
#include <limits>
#include <new>
#include <stdexcept>

namespace {
using rpr3::dynamic::Error;
using rpr3::dynamic::Profile;
using rpr3::dynamic::Value;
constexpr std::size_t node_limit = 1'000'000;
constexpr std::size_t depth_limit = 64;

[[nodiscard]] std::expected<Profile, Error> profile_for(std::uint32_t raw) noexcept {
    if (raw == RPR3_PROFILE_STRICT_HLA) return Profile::strict_hla;
    if (raw == RPR3_PROFILE_RPR_ALIGNED_U32) return Profile::rpr_aligned_u32;
    return std::unexpected{Error::invalid_value};
}

[[nodiscard]] std::int32_t status(Error error) noexcept {
    switch (error) {
        case Error::unsupported: return RPR3_CATALOG_UNSUPPORTED;
        case Error::wrong_size: return RPR3_WRONG_SIZE;
        case Error::invalid_value: return RPR3_CATALOG_INVALID_VALUE;
        case Error::count_out_of_range: return RPR3_COUNT_OUT_OF_RANGE;
        case Error::limit: return RPR3_CATALOG_LIMIT;
    }
    return RPR3_CATALOG_INVALID_VALUE;
}

struct Flat {
    std::vector<rpr3_catalog_node> nodes;
    Value::Opaque opaque;

    void append(const Value& value) {
        if (const auto* sequence = std::get_if<Value::Sequence>(&value.data)) {
            nodes.push_back({.bits = 0, .offset = 0, .count = sequence->size(),
                             .kind = RPR3_NODE_SEQUENCE, .reserved = 0});
            for (const auto& child : *sequence) append(child);
        } else if (const auto* bytes = std::get_if<Value::Opaque>(&value.data)) {
            nodes.push_back({.bits = 0, .offset = opaque.size(), .count = bytes->size(),
                             .kind = RPR3_NODE_OPAQUE, .reserved = 0});
            opaque.insert(opaque.end(), bytes->begin(), bytes->end());
        } else {
            auto node = rpr3_catalog_node{};
            if (const auto* unsigned_value = std::get_if<std::uint64_t>(&value.data)) {
                node.bits = *unsigned_value;
                node.kind = RPR3_NODE_UNSIGNED;
            } else if (const auto* signed_value = std::get_if<std::int64_t>(&value.data)) {
                node.bits = std::bit_cast<std::uint64_t>(*signed_value);
                node.kind = RPR3_NODE_SIGNED;
            } else if (const auto* float_value = std::get_if<float>(&value.data)) {
                node.bits = std::bit_cast<std::uint32_t>(*float_value);
                node.kind = RPR3_NODE_FLOAT32;
            } else {
                node.bits = std::bit_cast<std::uint64_t>(std::get<double>(value.data));
                node.kind = RPR3_NODE_FLOAT64;
            }
            nodes.push_back(node);
        }
    }
};

struct Unflat {
    std::span<const rpr3_catalog_node> nodes;
    std::span<const std::byte> opaque;
    std::size_t pos = 0;
    std::size_t opaque_pos = 0;

    [[nodiscard]] std::expected<Value, Error> next(std::size_t depth) {
        if (depth == depth_limit) return std::unexpected{Error::limit};
        if (pos == nodes.size()) return std::unexpected{Error::invalid_value};
        const auto& node = nodes[pos++];
        if (node.reserved != 0) return std::unexpected{Error::invalid_value};
        if (node.kind == RPR3_NODE_SEQUENCE) {
            if (node.bits != 0 || node.offset != 0 || node.count > nodes.size() - pos)
                return std::unexpected{Error::invalid_value};
            Value::Sequence children;
            for (std::size_t i = 0; i < node.count; ++i) {
                auto child = next(depth + 1);
                if (!child) return std::unexpected{child.error()};
                children.push_back(std::move(*child));
            }
            return Value{std::move(children)};
        }
        if (node.kind == RPR3_NODE_OPAQUE) {
            if (node.bits != 0 || node.offset != opaque_pos
                || node.count > opaque.size() - opaque_pos)
                return std::unexpected{Error::invalid_value};
            opaque_pos += node.count;
            if (node.count == 0) return Value{Value::Opaque{}};
            const auto slice = opaque.subspan(node.offset, node.count);
            return Value{Value::Opaque(slice.begin(), slice.end())};
        }
        if (node.count != 0 || node.offset != 0) return std::unexpected{Error::invalid_value};
        switch (node.kind) {
            case RPR3_NODE_UNSIGNED: return Value{node.bits};
            case RPR3_NODE_SIGNED: return Value{std::bit_cast<std::int64_t>(node.bits)};
            case RPR3_NODE_FLOAT32:
                if (node.bits > std::numeric_limits<std::uint32_t>::max())
                    return std::unexpected{Error::invalid_value};
                return Value{std::bit_cast<float>(static_cast<std::uint32_t>(node.bits))};
            case RPR3_NODE_FLOAT64: return Value{std::bit_cast<double>(node.bits)};
            default: return std::unexpected{Error::invalid_value};
        }
    }
};

[[nodiscard]] std::span<const std::byte> bytes(const uint8_t* data, std::size_t size) noexcept {
    return size ? std::as_bytes(std::span{data, size}) : std::span<const std::byte>{};
}
} // namespace

int32_t rpr3_catalog_decode(
    rpr3_catalog_type type, uint32_t profile, const uint8_t* wire, size_t wire_size,
    rpr3_catalog_node* nodes, size_t node_capacity, uint8_t* opaque, size_t opaque_capacity,
    size_t* nodes_needed, size_t* opaque_needed) try {
    if (!type.key || (!wire && wire_size) || (!nodes && node_capacity)
        || (!opaque && opaque_capacity) || !nodes_needed || !opaque_needed)
        return RPR3_NULL_ARGUMENT;
    const auto selected = profile_for(profile);
    if (!selected) return status(selected.error());
    const auto decoded = rpr3::dynamic::decode(
        {type.key, type.key_size}, bytes(wire, wire_size), node_limit, *selected);
    if (!decoded) return status(decoded.error());
    Flat flat;
    flat.append(*decoded);
    *nodes_needed = flat.nodes.size();
    *opaque_needed = flat.opaque.size();
    if (node_capacity < flat.nodes.size() || opaque_capacity < flat.opaque.size())
        return RPR3_INSUFFICIENT_CAPACITY;
    std::ranges::copy(flat.nodes, nodes);
    if (!flat.opaque.empty()) std::memcpy(opaque, flat.opaque.data(), flat.opaque.size());
    return RPR3_OK;
} catch (const std::bad_alloc&) {
    return RPR3_CATALOG_ALLOCATION_FAILURE;
} catch (const std::length_error&) {
    return RPR3_CATALOG_LIMIT;
} catch (...) {
    return RPR3_CATALOG_INVALID_VALUE;
}

int32_t rpr3_catalog_encode(
    rpr3_catalog_type type, uint32_t profile, const rpr3_catalog_node* nodes, size_t node_count,
    const uint8_t* opaque, size_t opaque_size, uint8_t* wire, size_t wire_capacity,
    size_t* wire_needed) try {
    if (!type.key || (!nodes && node_count) || (!opaque && opaque_size)
        || (!wire && wire_capacity) || !wire_needed)
        return RPR3_NULL_ARGUMENT;
    if (node_count == 0) return RPR3_CATALOG_INVALID_VALUE;
    if (node_count > node_limit) return RPR3_CATALOG_LIMIT;
    const auto selected = profile_for(profile);
    if (!selected) return status(selected.error());
    const std::string_view key{type.key, type.key_size};
    if (!rpr3::dynamic::supports(key, *selected)) return RPR3_CATALOG_UNSUPPORTED;
    Unflat flat{std::span{nodes, node_count}, bytes(opaque, opaque_size)};
    const auto value = flat.next(0);
    if (!value) return status(value.error());
    if (flat.pos != node_count || flat.opaque_pos != opaque_size)
        return RPR3_CATALOG_INVALID_VALUE;
    const auto encoded = rpr3::dynamic::encode(key, *value, node_limit, *selected);
    if (!encoded) return status(encoded.error());
    *wire_needed = encoded->size();
    if (wire_capacity < encoded->size()) return RPR3_INSUFFICIENT_CAPACITY;
    if (!encoded->empty()) std::memcpy(wire, encoded->data(), encoded->size());
    return RPR3_OK;
} catch (const std::bad_alloc&) {
    return RPR3_CATALOG_ALLOCATION_FAILURE;
} catch (const std::length_error&) {
    return RPR3_CATALOG_LIMIT;
} catch (...) {
    return RPR3_CATALOG_INVALID_VALUE;
}
