#pragma once

#include <array>
#include <bit>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <expected>
#include <limits>
#include <span>

namespace rpr3 {

struct FederateIdentifier {
    std::uint16_t site_id;
    std::uint16_t application_id;
    friend bool operator==(const FederateIdentifier&, const FederateIdentifier&) = default;
};

struct EntityIdentifier {
    FederateIdentifier federate;
    std::uint16_t entity_number;
    friend bool operator==(const EntityIdentifier&, const EntityIdentifier&) = default;
};

struct EntityType {
    std::uint8_t kind;
    std::uint8_t domain;
    std::uint16_t country_code;
    std::uint8_t category;
    std::uint8_t subcategory;
    std::uint8_t specific;
    std::uint8_t extra;
    friend bool operator==(const EntityType&, const EntityType&) = default;
};

// In meters. Reference system comes from the enclosing FOM field/use.
struct Location {
    double x_m;
    double y_m;
    double z_m;
    friend bool operator==(const Location&, const Location&) = default;
};

// RPR Z/Y/X Euler angles in radians. No coordinate conversion or normalization.
struct Orientation {
    float psi_rad;
    float theta_rad;
    float phi_rad;
    friend bool operator==(const Orientation&, const Orientation&) = default;
};

enum class DecodeError : std::uint8_t { wrong_size, nonfinite_location, nonfinite_orientation };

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

inline bool finite(const Location& value) noexcept {
    return std::isfinite(value.x_m) && std::isfinite(value.y_m) && std::isfinite(value.z_m);
}

} // namespace detail

// These codecs handle complete standalone attribute/record buffers, not
// fields at arbitrary byte offsets within enclosing HLA encodings.
[[nodiscard]] constexpr std::array<std::byte, 6> encode(const EntityIdentifier& value) noexcept {
    std::array<std::byte, 6> out{};
    detail::put(out, 0, value.federate.site_id);
    detail::put(out, 2, value.federate.application_id);
    detail::put(out, 4, value.entity_number);
    return out;
}

[[nodiscard]] constexpr std::expected<EntityIdentifier, DecodeError>
decode_entity_identifier(const std::span<const std::byte> in) noexcept {
    if (in.size() != 6) {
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

[[nodiscard]] constexpr std::array<std::byte, 8> encode(const EntityType& value) noexcept {
    std::array<std::byte, 8> out{
        static_cast<std::byte>(value.kind),
        static_cast<std::byte>(value.domain),
        std::byte{},
        std::byte{},
        static_cast<std::byte>(value.category),
        static_cast<std::byte>(value.subcategory),
        static_cast<std::byte>(value.specific),
        static_cast<std::byte>(value.extra),
    };
    detail::put(out, 2, value.country_code);
    return out;
}

[[nodiscard]] constexpr std::expected<EntityType, DecodeError>
decode_entity_type(const std::span<const std::byte> in) noexcept {
    if (in.size() != 8) {
        return std::unexpected{DecodeError::wrong_size};
    }
    return EntityType{
        .kind = std::to_integer<std::uint8_t>(in[0]),
        .domain = std::to_integer<std::uint8_t>(in[1]),
        .country_code = detail::get<std::uint16_t>(in, 2),
        .category = std::to_integer<std::uint8_t>(in[4]),
        .subcategory = std::to_integer<std::uint8_t>(in[5]),
        .specific = std::to_integer<std::uint8_t>(in[6]),
        .extra = std::to_integer<std::uint8_t>(in[7]),
    };
}

static_assert(sizeof(double) == 8 && std::numeric_limits<double>::is_iec559);

[[nodiscard]] inline std::expected<std::array<std::byte, 24>, DecodeError>
encode(const Location& value) noexcept {
    if (!detail::finite(value)) {
        return std::unexpected{DecodeError::nonfinite_location};
    }
    std::array<std::byte, 24> out{};
    detail::put(out, 0, std::bit_cast<std::uint64_t>(value.x_m));
    detail::put(out, 8, std::bit_cast<std::uint64_t>(value.y_m));
    detail::put(out, 16, std::bit_cast<std::uint64_t>(value.z_m));
    return out;
}

[[nodiscard]] inline std::expected<Location, DecodeError>
decode_location(const std::span<const std::byte> in) noexcept {
    if (in.size() != 24) {
        return std::unexpected{DecodeError::wrong_size};
    }
    const Location value{
        .x_m = std::bit_cast<double>(detail::get<std::uint64_t>(in, 0)),
        .y_m = std::bit_cast<double>(detail::get<std::uint64_t>(in, 8)),
        .z_m = std::bit_cast<double>(detail::get<std::uint64_t>(in, 16)),
    };
    if (!detail::finite(value)) {
        return std::unexpected{DecodeError::nonfinite_location};
    }
    return value;
}

static_assert(sizeof(float) == 4 && std::numeric_limits<float>::is_iec559);

[[nodiscard]] inline std::expected<std::array<std::byte, 12>, DecodeError>
encode(const Orientation& value) noexcept {
    if (!std::isfinite(value.psi_rad) || !std::isfinite(value.theta_rad) || !std::isfinite(value.phi_rad)) {
        return std::unexpected{DecodeError::nonfinite_orientation};
    }
    std::array<std::byte, 12> out{};
    detail::put(out, 0, std::bit_cast<std::uint32_t>(value.psi_rad));
    detail::put(out, 4, std::bit_cast<std::uint32_t>(value.theta_rad));
    detail::put(out, 8, std::bit_cast<std::uint32_t>(value.phi_rad));
    return out;
}

[[nodiscard]] inline std::expected<Orientation, DecodeError>
decode_orientation(const std::span<const std::byte> in) noexcept {
    if (in.size() != 12) {
        return std::unexpected{DecodeError::wrong_size};
    }
    const Orientation value{
        .psi_rad = std::bit_cast<float>(detail::get<std::uint32_t>(in, 0)),
        .theta_rad = std::bit_cast<float>(detail::get<std::uint32_t>(in, 4)),
        .phi_rad = std::bit_cast<float>(detail::get<std::uint32_t>(in, 8)),
    };
    if (!std::isfinite(value.psi_rad) || !std::isfinite(value.theta_rad) || !std::isfinite(value.phi_rad)) {
        return std::unexpected{DecodeError::nonfinite_orientation};
    }
    return value;
}

} // namespace rpr3
