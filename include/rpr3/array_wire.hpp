#pragma once

#include <rpr3/records.hpp>

#include <algorithm>

namespace rpr3 {

enum class ArrayError { wrong_size, count_out_of_range, insufficient_capacity };

namespace array_detail {

inline constexpr std::size_t max_count = 0x7fffffff;

template<class T>
[[nodiscard]] constexpr std::expected<std::size_t, ArrayError>
size(const std::size_t count) noexcept {
    // This helper covers fixed-width members no more aligned than the count prefix.
    static_assert(T::wire_alignment > 0 && T::wire_alignment <= 4);
    static_assert(T::wire_size > 0 && T::wire_size % T::wire_alignment == 0);
    if (count > max_count || count > (std::numeric_limits<std::size_t>::max() - 4) / T::wire_size) {
        return std::unexpected{ArrayError::count_out_of_range};
    }
    return 4 + T::wire_size * count;
}

template<class T>
[[nodiscard]] constexpr std::expected<std::size_t, ArrayError>
count(std::span<const std::byte> wire) noexcept {
    if (wire.size() < 4) return std::unexpected{ArrayError::wrong_size};
    const auto n = rpr3::detail::get<std::uint32_t>(wire, 0);
    const auto required = size<T>(n);
    if (!required) return std::unexpected{required.error()};
    if (*required != wire.size()) return std::unexpected{ArrayError::wrong_size};
    return n;
}

} // namespace array_detail

template<class T, auto Decode>
struct VariableFixedArray {
    [[nodiscard]] static constexpr auto encoded_size(const std::size_t count) noexcept {
        return array_detail::size<T>(count);
    }

    [[nodiscard]] static constexpr std::expected<std::size_t, ArrayError>
    encode_into(std::span<const T> records, std::span<std::byte> out) noexcept {
        const auto bytes = encoded_size(records.size());
        if (!bytes) return std::unexpected{bytes.error()};
        if (out.size() < *bytes) return std::unexpected{ArrayError::insufficient_capacity};
        rpr3::detail::put(out, 0, static_cast<std::uint32_t>(records.size()));
        std::size_t pos = 4;
        for (const auto& record : records) {
            std::ranges::copy(encode(record), out.subspan(pos, T::wire_size).begin());
            pos += T::wire_size;
        }
        return *bytes;
    }

    [[nodiscard]] static constexpr std::expected<std::size_t, ArrayError>
    decode_into(std::span<const std::byte> wire, std::span<T> out) noexcept {
        const auto count = array_detail::count<T>(wire);
        if (!count) return std::unexpected{count.error()};
        if (out.size() < *count) return std::unexpected{ArrayError::insufficient_capacity};
        for (std::size_t i = 0; i < *count; ++i) {
            out[i] = *Decode(wire.subspan(4 + i * T::wire_size, T::wire_size));
        }
        return *count;
    }
};

} // namespace rpr3
