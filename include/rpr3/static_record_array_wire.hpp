#pragma once

#include <rpr3/array_wire.hpp>

namespace rpr3::static_record_arrays {

template <typename Element, auto Decode, std::size_t Alignment,
          std::size_t Minimum, std::size_t Maximum>
struct Array {
    using element_type = Element;
    static_assert(Alignment == 1 || Alignment == 2 || Alignment == 4 || Alignment == 8);
    static_assert(Minimum <= Maximum && Maximum <= array_detail::max_count);
    static_assert(Element::wire_size > 0);
    static constexpr std::size_t wire_alignment = std::max(std::size_t{4}, Alignment);
    static constexpr std::size_t element_stride =
        (Element::wire_size + Alignment - 1) / Alignment * Alignment;

    [[nodiscard]] static constexpr std::expected<std::size_t, ArrayError>
    encoded_size(std::size_t count) noexcept {
        if (count < Minimum || count > Maximum) {
            return std::unexpected{ArrayError::count_out_of_range};
        }
        if (count == 0) return 4;
        constexpr auto base = wire_alignment + Element::wire_size;
        if (count - 1 > (std::numeric_limits<std::size_t>::max() - base) / element_stride) {
            return std::unexpected{ArrayError::count_out_of_range};
        }
        return base + (count - 1) * element_stride;
    }

    [[nodiscard]] static constexpr std::expected<std::size_t, ArrayError>
    encode_into(std::span<const Element> values, std::span<std::byte> out) noexcept {
        const auto size = encoded_size(values.size());
        if (!size) return std::unexpected{size.error()};
        if (out.size() < *size) return std::unexpected{ArrayError::insufficient_capacity};
        std::ranges::fill(out.first(*size), std::byte{});
        detail::put(out, 0, static_cast<std::uint32_t>(values.size()));
        for (std::size_t i = 0; i < values.size(); ++i) {
            const auto offset = wire_alignment + i * element_stride;
            std::ranges::copy(encode(values[i]), out.subspan(offset, Element::wire_size).begin());
        }
        return *size;
    }

    [[nodiscard]] static constexpr std::expected<std::size_t, ArrayError>
    decoded_count(std::span<const std::byte> wire) noexcept {
        if (wire.size() < 4) return std::unexpected{ArrayError::wrong_size};
        const auto count = detail::get<std::uint32_t>(wire, 0);
        const auto size = encoded_size(count);
        if (!size) return std::unexpected{size.error()};
        if (*size != wire.size()) return std::unexpected{ArrayError::wrong_size};
        return count;
    }

    [[nodiscard]] static constexpr std::expected<std::size_t, ArrayError>
    decode_into(std::span<const std::byte> wire, std::span<Element> out) noexcept {
        const auto count = decoded_count(wire);
        if (!count) return std::unexpected{count.error()};
        if (out.size() < *count) return std::unexpected{ArrayError::insufficient_capacity};
        for (std::size_t i = 0; i < *count; ++i) {
            const auto offset = wire_alignment + i * element_stride;
            const auto value = Decode(wire.subspan(offset, Element::wire_size));
            if (!value) return std::unexpected{ArrayError::wrong_size};
            out[i] = *value;
        }
        return *count;
    }
};

} // namespace rpr3::static_record_arrays
