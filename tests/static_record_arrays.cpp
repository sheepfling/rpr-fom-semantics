#include <rpr3/static_record_arrays.hpp>

#include <cstdio>
#include <string_view>
#include <vector>

namespace {
constexpr unsigned nibble(char ch) noexcept {
    return static_cast<unsigned>(ch <= '9' ? ch - '0' : ch - 'a' + 10);
}

template <typename Codec, std::size_t Count>
bool verify(std::string_view hex) {
    std::vector<std::byte> wire(hex.size() / 2);
    for (std::size_t i = 0; i < wire.size(); ++i) {
        wire[i] = static_cast<std::byte>((nibble(hex[2 * i]) << 4) | nibble(hex[2 * i + 1]));
    }
    if (Codec::encoded_size(Count) != wire.size() || Codec::decoded_count(wire) != Count) return false;
    std::array<typename Codec::element_type, Count> values{};
    if (Codec::decode_into(wire, values) != Count) return false;
    std::vector<std::byte> target(wire.size() + 1, std::byte{0xff});
    return Codec::encode_into(values, target) == wire.size()
        && std::ranges::equal(wire, std::span{target}.first(wire.size()))
        && target.back() == std::byte{0xff}
        && !Codec::decode_into(std::span{wire}.first(wire.size() - 1), values)
        && !Codec::decode_into(target, values);
}
} // namespace

int main() {
    using namespace rpr3::static_record_arrays;
#define ARRAY_VECTOR(Type, Count, Hex)                                            \
    if (!verify<Type, Count>(Hex)) {                                               \
        std::fprintf(stderr, "%s count=%s failed\n", #Type, #Count);                \
        return 1;                                                                 \
    }
#include "static_record_array_vectors.inc"
#undef ARRAY_VECTOR
    static_assert(LocationStructArray::encoded_size(0) == 4);
    static_assert(LocationStructArray::encoded_size(1) == 32);
    static_assert(!ShaftDataStructArray1Plus::encoded_size(0));
}
