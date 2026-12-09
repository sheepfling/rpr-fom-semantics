#include <rpr3/scalar_arrays.hpp>

#include <cstdio>
#include <string_view>

namespace {

template <typename Codec, std::size_t Count>
bool verify(std::string_view expected) {
    using T = typename Codec::element_type;
    std::array<T, Count> values{};
    values.fill(T{.value = 17});
    const auto size = Codec::encoded_size(Count);
    if (!size || expected.size() != 2 * *size) return false;
    // Tests use at most 256 four-byte elements.
    std::array<std::byte, 1029> bytes{};
    bytes.fill(std::byte{0x7f});
    if (Codec::encode_into(values, bytes) != size || bytes[*size] != std::byte{0x7f}) return false;
    constexpr std::string_view hex = "0123456789abcdef";
    for (std::size_t i = 0; i < *size; ++i) {
        const auto octet = std::to_integer<unsigned>(bytes[i]);
        if (hex[octet >> 4] != expected[2 * i]
            || hex[octet & 15] != expected[2 * i + 1]) return false;
    }
    std::array<T, Count> result{};
    const auto input = std::span{bytes}.first(*size);
    return Codec::decode_into(input, result) == Count
        && result == values
        && !Codec::decode_into(std::span{bytes}.first(*size + 1), result)
        && (*size == 0 || !Codec::decode_into(input.first(*size - 1), result));
}
} // namespace

int main() {
#define ARRAY_VECTOR(Type, Count, Hex)                                           \
    if (!verify<rpr3::scalar_arrays::Type, Count>(Hex)) {                         \
        std::fprintf(stderr, "%s count %s failed\n", #Type, #Count);              \
        return 1;                                                                \
    }
#include "scalar_array_vectors.inc"
#undef ARRAY_VECTOR
    using Fixed = rpr3::scalar_arrays::OpaqueDatum32;
    using Plus = rpr3::scalar_arrays::UnsignedInteger16Array1Plus;
    static_assert(!Fixed::encoded_size(3) && Fixed::encoded_size(4) == 4);
    static_assert(!Plus::encoded_size(0) && Plus::encoded_size(2) == 8);
    constexpr std::array invalid{std::byte{0xff}, std::byte{0xff}, std::byte{0xff}, std::byte{0xff}};
    static_assert(Plus::decoded_count(invalid).error() == rpr3::ArrayError::count_out_of_range);
    const std::array values{Plus::element_type{.value = 17}};
    std::array<std::byte, 6> buffer{};
    std::array<Plus::element_type, 0> no_capacity{};
    return Plus::encode_into(values, std::span{buffer}.first(5)).error()
            == rpr3::ArrayError::insufficient_capacity
        && Plus::encode_into(values, buffer) == buffer.size()
        && Plus::decode_into(buffer, no_capacity).error() == rpr3::ArrayError::insufficient_capacity
        ? 0 : 2;
}
