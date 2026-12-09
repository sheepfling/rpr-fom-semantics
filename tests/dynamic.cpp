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
    if (argc != 3) return 1;
    for (const int input : {1, 2}) {
        std::ifstream in(argv[input]);
        if (!in) return 2;
        std::string line;
        std::size_t count = 0;
        const auto profile = input == 1 ? Profile::strict_hla : Profile::rpr_3_0;
        for (; std::getline(in, line); ++count) {
            const auto sep = line.find('\t');
            if (sep == std::string::npos) return 3;
            const auto key = std::string_view(line).substr(0, sep);
            auto hex = std::string_view(line).substr(sep + 1);
            if (hex == "-") hex = {};
            if (hex.size() % 2 != 0) return 3;
            std::vector<std::byte> bytes(hex.size() / 2);
            for (std::size_t i = 0; i < bytes.size(); ++i)
                bytes[i] = static_cast<std::byte>((nibble(hex[i * 2]) << 4) | nibble(hex[i * 2 + 1]));
            const auto decoded = decode(key, bytes);
            if (!supports(key) || decoded != decode(key, bytes, 1'000'000, profile)
                || !decoded || encode(key, *decoded) != bytes) return 18;
            if (!decoded || encode(key, *decoded, 1'000'000, profile) != bytes) {
                std::cerr << "Round trip failed: " << key << '\n';
                return 4;
            }
            bytes.push_back(std::byte{});
            const auto trailing = decode(key, bytes, 1'000'000, profile);
            if (trailing || trailing.error() != Error::wrong_size) return 5;
            if (input == 2 && supports(key, Profile::strict_hla)) return 12;
        }
        if (count != (input == 1 ? 756 : 111)) return 6;
    }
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
    constexpr auto extension = "variant_record:AttachedOrArticulatedPartParameterTypeVariantStruct";
    constexpr std::array frame{
        std::byte{0x28}, std::byte{}, std::byte{}, std::byte{}, std::byte{2},
        std::byte{}, std::byte{}, std::byte{}, std::byte{0xf1}, std::byte{0x22},
    };
    const auto opaque = decode(extension, frame, 10, Profile::rpr_3_0);
    if (!opaque || *opaque != Value{Value::Sequence{
            Value{std::uint64_t{0x28}}, Value{Value::Opaque{std::byte{0xf1}, std::byte{0x22}}},
        }}) return 13;
    if (decode(extension, frame, 3, Profile::strict_hla).error() != Error::unsupported) return 14;
    constexpr auto environment = "variant_record:EnvironmentRecVariantStruct";
    std::array<std::byte, 32> point{};
    point[1] = std::byte{0x0a};  // Point_Record_1
    point[7] = std::byte{24};    // GRIM §6.9.5.1, excludes the prefix
    const auto decoded_point = decode(environment, point, 10, Profile::rpr_3_0);
    if (!decoded_point) return 15;
    const auto encoded_point = encode(environment, *decoded_point, 10, Profile::rpr_3_0);
    if (!encoded_point || !std::ranges::equal(*encoded_point, point)) return 16;
    point[7] = std::byte{23};    // Structured alternative would overrun its declared payload.
    const auto malformed = decode(environment, point, 10, Profile::rpr_3_0);
    if (malformed || malformed.error() != Error::wrong_size) return 17;
}
