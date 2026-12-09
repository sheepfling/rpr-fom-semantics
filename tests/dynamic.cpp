#include <rpr3/dynamic.hpp>

#include <fstream>
#include <iostream>
#include <string>

namespace {
constexpr unsigned nibble(char ch) noexcept {
    return static_cast<unsigned>(ch <= '9' ? ch - '0' : ch - 'a' + 10);
}
} // namespace

int main(int argc, char* argv[]) {
    using namespace rpr3::dynamic;
    if (argc != 2) return 1;
    std::ifstream in(argv[1]);
    if (!in) return 2;
    std::string line;
    std::size_t count = 0;
    for (; std::getline(in, line); ++count) {
        const auto sep = line.find('\t');
        if (sep == std::string::npos) return 3;
        const auto key = std::string_view(line).substr(0, sep);
        const auto hex = std::string_view(line).substr(sep + 1);
        std::vector<std::byte> bytes(hex.size() / 2);
        for (std::size_t i = 0; i < bytes.size(); ++i)
            bytes[i] = static_cast<std::byte>((nibble(hex[i * 2]) << 4) | nibble(hex[i * 2 + 1]));
        const auto decoded = decode(key, bytes);
        if (!decoded || encode(key, *decoded) != bytes) {
            std::cerr << "Round trip failed: " << key << '\n';
            return 4;
        }
        bytes.push_back(std::byte{});
        if (decode(key, bytes).error() != Error::wrong_size) return 5;
    }
    if (count != 89) return 6;
    constexpr auto encoded = std::array{std::byte{0x00}, std::byte{0x0f},
        std::byte{0x00}, std::byte{0x00}, std::byte{0x3f}, std::byte{0x80},
        std::byte{0x00}, std::byte{0x00}, std::byte{0xc0}, std::byte{0x00},
        std::byte{0x00}, std::byte{0x00}};
    Value value{Value::Sequence{Value{std::uint64_t{15}}, Value{Value::Sequence{
        Value{1.0f}, Value{-2.0f},
    }}}};
    constexpr auto station = "variant_record:StationNameLocationVariantStruct";
    if (decode(station, encoded) != value) return 7;
    const auto round_trip = encode(station, value);
    if (!round_trip || !std::ranges::equal(*round_trip, encoded)) return 8;
    if (decode(station, encoded, 1).error() != Error::limit) return 9;
    if (encode(station, Value{Value::Sequence{Value{std::uint64_t{15}}}}).error()
        != Error::invalid_value) return 10;
    constexpr auto time_tag = "fixed_record:RPRUserDefinedTag";
    constexpr auto min_time = std::int64_t{-9223372036854775807LL - 1};
    const auto tagged = Value{Value::Sequence{Value{min_time}, Value{std::uint64_t{1}}}};
    const auto stamp = encode(time_tag, tagged);
    if (!stamp || stamp->size() != 9 || stamp->front() != std::byte{0x80}
        || stamp->back() != std::byte{1} || decode(time_tag, *stamp) != tagged) return 11;
}
