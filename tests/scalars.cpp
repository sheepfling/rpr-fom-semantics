#include <rpr3/scalars.hpp>

#include <cstdio>
#include <string_view>

namespace {

template <typename Scalar>
bool verify(typename Scalar::representation value, std::string_view expected) {
    const auto wire = Scalar{.value = value}.encode();
    if (expected.size() != wire.size() * 2) return false;
    constexpr std::string_view hex = "0123456789abcdef";
    for (std::size_t i = 0; i < wire.size(); ++i) {
        const auto octet = std::to_integer<unsigned>(wire[i]);
        if (hex[octet >> 4] != expected[2 * i]
            || hex[octet & 15] != expected[2 * i + 1]) return false;
    }
    const auto decoded = Scalar::decode(wire);
    return decoded && decoded->value == value && decoded->encode() == wire
        && !Scalar::decode(std::span{wire}.first(wire.size() - 1));
}

} // namespace

int main() {
#define SCALAR_VECTOR(Type, Value, Hex)                                           \
    if (!verify<rpr3::scalars::Type>(                                             \
            static_cast<rpr3::scalars::Type::representation>(Value), Hex)) {      \
        std::fprintf(stderr, "%s: %s (%s)\n", #Type, #Value, Hex);                 \
        return 1;                                                                \
    }
#include "scalar_vectors.inc"
#undef SCALAR_VECTOR
    static_assert(!std::is_same_v<rpr3::scalars::Float32, rpr3::scalars::DepthMeterFloat32>);
    using ClockPart = rpr3::scalars::RPRunsignedInteger64BE;
    constexpr auto wire = ClockPart{.value = 0xfedcba9876543210ULL}.encode();
    static_assert(wire[0] == std::byte{0xfe} && wire[7] == std::byte{0x10});
    static_assert(ClockPart::decode(wire)->value == 0xfedcba9876543210ULL);
}
