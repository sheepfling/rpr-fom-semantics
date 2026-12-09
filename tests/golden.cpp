#include <rpr3/semantics.hpp>

#include <algorithm>
#include <charconv>
#include <fstream>
#include <iostream>
#include <sstream>
#include <string>
#include <vector>

int main(int argc, char** argv) {
    if (argc != 2) {
        return 1;
    }
    std::ifstream input(argv[1]);
    std::string line;
    unsigned count = 0;
    while (std::getline(input, line)) {
        std::istringstream row(line);
        std::string kind, hex;
        if (!(row >> kind >> hex) || hex.size() % 2 != 0) {
            return 2;
        }
        std::vector<std::byte> in;
        for (std::size_t i = 0; i < hex.size(); i += 2) {
            unsigned value{};
            const auto end = hex.data() + i + 2;
            const auto result = std::from_chars(hex.data() + i, end, value, 16);
            if (result.ec != std::errc{} || result.ptr != end) {
                return 3;
            }
            in.push_back(static_cast<std::byte>(value));
        }
        const auto matches = [&](const auto& value) {
            return std::ranges::equal(value, in);
        };
        bool valid = false;
        if (kind == "identifier") {
            std::uint16_t site{}, app{}, entity{};
            const auto decoded = rpr3::decode_entity_identifier(in);
            valid = bool(row >> site >> app >> entity)
                && decoded == rpr3::EntityIdentifier{{site, app}, entity}
                && matches(rpr3::encode(*decoded));
        } else if (kind == "type") {
            unsigned kind_code{}, domain{}, country{}, cat{}, sub{}, specific{}, extra{};
            const auto decoded = rpr3::decode_entity_type(in);
            valid = bool(row >> kind_code >> domain >> country >> cat >> sub >> specific >> extra)
                && decoded.has_value()
                && decoded->kind == kind_code && decoded->domain == domain
                && decoded->country_code == country && decoded->category == cat
                && decoded->subcategory == sub && decoded->specific == specific
                && decoded->extra == extra && matches(rpr3::encode(*decoded));
        } else if (kind == "location") {
            double x{}, y{}, z{};
            const auto decoded = rpr3::decode_location(in);
            valid = bool(row >> x >> y >> z) && decoded == rpr3::Location{x, y, z}
                && matches(rpr3::encode(*decoded).value());
        }
        else if (kind == "orientation") {
            float psi{}, theta{}, phi{};
            const auto decoded = rpr3::decode_orientation(in);
            valid = bool(row >> psi >> theta >> phi)
                && decoded == rpr3::Orientation{psi, theta, phi}
                && matches(rpr3::encode(*decoded).value());
        }
        if (!valid) {
            std::cerr << "vector failed: " << line << '\n';
            return 4;
        }
        ++count;
    }
    const std::array<std::byte, 5> short_id{};
    const std::array<std::byte, 9> long_type{};
    const std::array<std::byte, 24> nan_position{std::byte{0x7f}, std::byte{0xf8}};
    if (count != 8
        || rpr3::decode_entity_identifier(short_id) != std::unexpected{rpr3::DecodeError::wrong_size}
        || rpr3::decode_entity_type(long_type) != std::unexpected{rpr3::DecodeError::wrong_size}
        || rpr3::decode_location(nan_position) != std::unexpected{rpr3::DecodeError::nonfinite_location}
        || rpr3::encode(rpr3::Location{0, 0, std::numeric_limits<double>::infinity()})
            != std::unexpected{rpr3::DecodeError::nonfinite_location}) {
        return 5;
    }
    std::cout << "8 shared records; short, oversized and nonfinite cases rejected\n";
}
