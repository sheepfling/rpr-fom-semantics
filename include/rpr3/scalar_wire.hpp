#pragma once

#include <rpr3/semantics.hpp>

#include <type_traits>

namespace rpr3::scalars {

template <typename Rep, typename Tag>
struct Scalar {
    using representation = Rep;
    using bits_type = std::conditional_t<
        sizeof(Rep) == 1, std::uint8_t,
        std::conditional_t<sizeof(Rep) == 2, std::uint16_t,
        std::conditional_t<sizeof(Rep) == 4, std::uint32_t, std::uint64_t>>>;
    static constexpr std::size_t wire_size = sizeof(bits_type);
    static constexpr std::size_t wire_alignment = wire_size;
    static_assert(!std::is_floating_point_v<Rep> || std::numeric_limits<Rep>::is_iec559);

    Rep value;

    friend constexpr bool operator==(const Scalar&, const Scalar&) = default;

    [[nodiscard]] constexpr std::array<std::byte, wire_size> encode() const noexcept {
        std::array<std::byte, wire_size> out{};
        detail::put(out, 0, std::bit_cast<bits_type>(value));
        return out;
    }

    [[nodiscard]] static constexpr std::expected<Scalar, DecodeError>
    decode(std::span<const std::byte> wire) noexcept {
        if (wire.size() != wire_size) return std::unexpected{DecodeError::wrong_size};
        return Scalar{std::bit_cast<Rep>(detail::get<bits_type>(wire, 0))};
    }
};

} // namespace rpr3::scalars
