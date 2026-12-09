#include <rpr3/static_records.hpp>

#include <cstdio>
#include <string_view>

namespace {
constexpr unsigned nibble(char ch) noexcept {
    return static_cast<unsigned>(ch <= '9' ? ch - '0' : ch - 'a' + 10);
}
template <typename T, auto Decode>
bool verify(std::string_view hex) {
    std::array<std::byte, T::wire_size> wire{};
    if (hex.size() != wire.size() * 2) return false;
    for (std::size_t i = 0; i < wire.size(); ++i) {
        wire[i] = static_cast<std::byte>((nibble(hex[2 * i]) << 4) | nibble(hex[2 * i + 1]));
    }
    const auto value = Decode(wire);
    return value && encode(*value) == wire && !Decode(std::span{wire}.first(wire.size() - 1));
}
} // namespace

int main() {
    using namespace rpr3::static_records;
#define RECORD_VECTOR(Type, Hex)                                 \
    if (!verify<Type, decode_##Type>(Hex)) {                      \
        std::fprintf(stderr, "%s round trip failed\n", #Type);    \
        return 1;                                                 \
    }
#include "static_record_vectors.inc"
#undef RECORD_VECTOR
    constexpr ArticulatedPartParameterTypeStruct record{
        .f_parameter_type_class = static_cast<rpr3::enums::ArticulatedPartsTypeClassEnum32>(0x89abcdef),
        .f_parameter_type_metric = static_cast<rpr3::enums::ArticulatedPartsTypeMetricEnum8>(0x42),
    };
    constexpr std::array expected{
        std::byte{0x89}, std::byte{0xab}, std::byte{0xcd}, std::byte{0xef}, std::byte{0x42},
    };
    static_assert(encode(record) == expected);  // no trailing C struct padding
    static_assert(decode_ArticulatedPartParameterTypeStruct(expected) == record);
}
