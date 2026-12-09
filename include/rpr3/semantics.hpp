#pragma once

#include <rpr3/enums.hpp>

#include <rpr3/wire_sizes.h>

#include <array>
#include <bit>
#include <cmath>
#include <compare>
#include <cstddef>
#include <cstdint>
#include <expected>
#include <limits>
#include <span>

namespace rpr3 {

struct FederateIdentifier {
    static constexpr std::size_t wire_size = RPR3_FEDERATE_IDENTIFIER_BYTES;

    std::uint16_t site_id;
    std::uint16_t application_id;
    friend auto operator<=>(const FederateIdentifier&, const FederateIdentifier&) = default;
};

struct EntityIdentifier {
    static constexpr std::size_t wire_size = RPR3_ENTITY_IDENTIFIER_BYTES;

    FederateIdentifier federate;
    std::uint16_t entity_number;
    friend auto operator<=>(const EntityIdentifier&, const EntityIdentifier&) = default;
};

struct EntityType {
    static constexpr std::size_t wire_size = RPR3_ENTITY_TYPE_BYTES;

    std::uint8_t kind;
    std::uint8_t domain;
    enums::CountryEnum16 country_code;
    std::uint8_t category;
    std::uint8_t subcategory;
    std::uint8_t specific;
    std::uint8_t extra;
    friend auto operator<=>(const EntityType&, const EntityType&) = default;
};

// In meters. Reference system comes from the enclosing FOM field/use.
struct Location {
    static constexpr std::size_t wire_size = RPR3_LOCATION_BYTES;
    static constexpr std::size_t wire_alignment = 8;

    double x_m;
    double y_m;
    double z_m;
    friend bool operator==(const Location&, const Location&) = default;
};

// RPR Z/Y/X Euler angles in radians. No coordinate conversion or normalization.
struct Orientation {
    static constexpr std::size_t wire_size = RPR3_ORIENTATION_BYTES;
    static constexpr std::size_t wire_alignment = 4;

    float psi_rad;
    float theta_rad;
    float phi_rad;
    friend bool operator==(const Orientation&, const Orientation&) = default;
};

enum class DecodeError : std::uint8_t { wrong_size };

namespace detail {

template <typename UInt>
constexpr void put(std::span<std::byte> out, std::size_t pos, const UInt value) noexcept {
    for (std::size_t i = 0; i < sizeof(UInt); ++i) {
        const auto shift = 8 * (sizeof(UInt) - 1 - i);
        out[pos + i] = static_cast<std::byte>((value >> shift) & 0xff);
    }
}

template <typename UInt>
constexpr UInt get(std::span<const std::byte> in, std::size_t pos) noexcept {
    UInt value{};
    for (std::size_t i = 0; i < sizeof(UInt); ++i) {
        value = static_cast<UInt>((value << 8) | std::to_integer<unsigned int>(in[pos + i]));
    }
    return value;
}

} // namespace detail

// These codecs handle complete standalone attribute/record buffers, not
// fields at arbitrary byte offsets within enclosing HLA encodings.
[[nodiscard]] constexpr std::array<std::byte, EntityIdentifier::wire_size> encode(const EntityIdentifier& value) noexcept {
    std::array<std::byte, EntityIdentifier::wire_size> out{};
    detail::put(out, 0, value.federate.site_id);
    detail::put(out, 2, value.federate.application_id);
    detail::put(out, 4, value.entity_number);
    return out;
}

[[nodiscard]] constexpr std::expected<EntityIdentifier, DecodeError>
decode_entity_identifier(const std::span<const std::byte> in) noexcept {
    if (in.size() != EntityIdentifier::wire_size) {
        return std::unexpected{DecodeError::wrong_size};
    }
    return EntityIdentifier{
        .federate = {
            .site_id = detail::get<std::uint16_t>(in, 0),
            .application_id = detail::get<std::uint16_t>(in, 2),
        },
        .entity_number = detail::get<std::uint16_t>(in, 4),
    };
}

[[nodiscard]] constexpr std::array<std::byte, EntityType::wire_size> encode(const EntityType& value) noexcept {
    std::array<std::byte, EntityType::wire_size> out{
        static_cast<std::byte>(value.kind),
        static_cast<std::byte>(value.domain),
        std::byte{},
        std::byte{},
        static_cast<std::byte>(value.category),
        static_cast<std::byte>(value.subcategory),
        static_cast<std::byte>(value.specific),
        static_cast<std::byte>(value.extra),
    };
    detail::put(out, 2, static_cast<std::uint16_t>(value.country_code));
    return out;
}

[[nodiscard]] constexpr std::expected<EntityType, DecodeError>
decode_entity_type(const std::span<const std::byte> in) noexcept {
    if (in.size() != EntityType::wire_size) {
        return std::unexpected{DecodeError::wrong_size};
    }
    return EntityType{
        .kind = std::to_integer<std::uint8_t>(in[0]),
        .domain = std::to_integer<std::uint8_t>(in[1]),
        .country_code = static_cast<enums::CountryEnum16>(detail::get<std::uint16_t>(in, 2)),
        .category = std::to_integer<std::uint8_t>(in[4]),
        .subcategory = std::to_integer<std::uint8_t>(in[5]),
        .specific = std::to_integer<std::uint8_t>(in[6]),
        .extra = std::to_integer<std::uint8_t>(in[7]),
    };
}

static_assert(sizeof(double) == 8 && std::numeric_limits<double>::is_iec559);

[[nodiscard]] constexpr std::array<std::byte, Location::wire_size> encode(const Location& value) noexcept {
    std::array<std::byte, Location::wire_size> out{};
    detail::put(out, 0, std::bit_cast<std::uint64_t>(value.x_m));
    detail::put(out, 8, std::bit_cast<std::uint64_t>(value.y_m));
    detail::put(out, 16, std::bit_cast<std::uint64_t>(value.z_m));
    return out;
}

[[nodiscard]] constexpr std::expected<Location, DecodeError>
decode_location(const std::span<const std::byte> in) noexcept {
    if (in.size() != Location::wire_size) {
        return std::unexpected{DecodeError::wrong_size};
    }
    return Location{
        .x_m = std::bit_cast<double>(detail::get<std::uint64_t>(in, 0)),
        .y_m = std::bit_cast<double>(detail::get<std::uint64_t>(in, 8)),
        .z_m = std::bit_cast<double>(detail::get<std::uint64_t>(in, 16)),
    };
}

// Optional application check; not part of the wire codec.
[[nodiscard]] inline bool is_finite(const Location& value) noexcept {
    return std::isfinite(value.x_m) && std::isfinite(value.y_m) && std::isfinite(value.z_m);
}

static_assert(sizeof(float) == 4 && std::numeric_limits<float>::is_iec559);

[[nodiscard]] constexpr std::array<std::byte, Orientation::wire_size> encode(const Orientation& value) noexcept {
    std::array<std::byte, Orientation::wire_size> out{};
    detail::put(out, 0, std::bit_cast<std::uint32_t>(value.psi_rad));
    detail::put(out, 4, std::bit_cast<std::uint32_t>(value.theta_rad));
    detail::put(out, 8, std::bit_cast<std::uint32_t>(value.phi_rad));
    return out;
}

[[nodiscard]] constexpr std::expected<Orientation, DecodeError>
decode_orientation(const std::span<const std::byte> in) noexcept {
    if (in.size() != Orientation::wire_size) {
        return std::unexpected{DecodeError::wrong_size};
    }
    return Orientation{
        .psi_rad = std::bit_cast<float>(detail::get<std::uint32_t>(in, 0)),
        .theta_rad = std::bit_cast<float>(detail::get<std::uint32_t>(in, 4)),
        .phi_rad = std::bit_cast<float>(detail::get<std::uint32_t>(in, 8)),
    };
}

// Optional application check; not part of the wire codec.
[[nodiscard]] inline bool is_finite(const Orientation& value) noexcept {
    return std::isfinite(value.psi_rad) && std::isfinite(value.theta_rad) && std::isfinite(value.phi_rad);
}

} // namespace rpr3
