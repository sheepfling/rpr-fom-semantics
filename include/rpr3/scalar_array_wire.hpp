#pragma once

#include <rpr3/array_wire.hpp>
#include <rpr3/scalar_wire.hpp>

namespace rpr3::scalar_arrays {

template <typename Element, std::size_t Minimum, std::size_t Maximum, bool Counted>
struct Array {
    using element_type = Element;
    static_assert(Minimum <= Maximum && Maximum <= array_detail::max_count);
    static_assert((Counted && Element::wire_alignment <= 4) || (!Counted && Minimum == Maximum));
    static constexpr std::size_t minimum_count = Minimum;
    static constexpr std::size_t maximum_count = Maximum;
    static constexpr bool counted = Counted;
    static constexpr std::size_t prefix_size = Counted ? 4 : 0;
    static constexpr std::size_t wire_alignment =
        Counted ? 4 : Element::wire_alignment;

    [[nodiscard]] static constexpr std::expected<std::size_t, ArrayError>
    encoded_size(std::size_t count) noexcept {
        if (count < Minimum || count > Maximum
            || count > (std::numeric_limits<std::size_t>::max() - prefix_size) / Element::wire_size) {
            return std::unexpected{ArrayError::count_out_of_range};
        }
        return prefix_size + count * Element::wire_size;
    }

    [[nodiscard]] static constexpr std::expected<std::size_t, ArrayError>
    encode_into(std::span<const Element> values, std::span<std::byte> out) noexcept {
        const auto size = encoded_size(values.size());
        if (!size) return std::unexpected{size.error()};
        if (out.size() < *size) return std::unexpected{ArrayError::insufficient_capacity};
        if constexpr (Counted) detail::put(out, 0, static_cast<std::uint32_t>(values.size()));
        for (std::size_t i = 0; i < values.size(); ++i) {
            const auto offset = prefix_size + i * Element::wire_size;
            std::ranges::copy(values[i].encode(), out.subspan(offset, Element::wire_size).begin());
        }
        return *size;
    }

    [[nodiscard]] static constexpr std::expected<std::size_t, ArrayError>
    decoded_count(std::span<const std::byte> wire) noexcept {
        if (wire.size() < prefix_size) return std::unexpected{ArrayError::wrong_size};
        std::size_t count = Minimum;
        if constexpr (Counted) count = detail::get<std::uint32_t>(wire, 0);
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
            const auto offset = prefix_size + i * Element::wire_size;
            out[i] = *Element::decode(wire.subspan(offset, Element::wire_size));
        }
        return *count;
    }
};

} // namespace rpr3::scalar_arrays
