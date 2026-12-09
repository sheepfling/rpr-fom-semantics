#include <rpr3/semantics.hpp>

#include <algorithm>
#include <charconv>
#include <fstream>
#include <iostream>
#include <sstream>
#include <string>
#include <vector>

static_assert(rpr3::FederateIdentifier::wire_size == 4);
static_assert(rpr3::EntityIdentifier::wire_size == 6);
static_assert(rpr3::EntityType::wire_size == 8);
static_assert(rpr3::Location::wire_size == 24);
static_assert(rpr3::Orientation::wire_size == 12);
static_assert(rpr3::encode(rpr3::Location{}).size() == rpr3::Location::wire_size);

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
                && static_cast<std::uint16_t>(decoded->country_code) == country && decoded->category == cat
                && decoded->subcategory == sub && decoded->specific == specific
                && decoded->extra == extra && matches(rpr3::encode(*decoded));
        } else if (kind == "location") {
            double x{}, y{}, z{};
            const auto decoded = rpr3::decode_location(in);
            valid = bool(row >> x >> y >> z) && decoded == rpr3::Location{x, y, z}
                && matches(rpr3::encode(*decoded));
        }
        else if (kind == "orientation") {
            float psi{}, theta{}, phi{};
            const auto decoded = rpr3::decode_orientation(in);
            valid = bool(row >> psi >> theta >> phi)
                && decoded == rpr3::Orientation{psi, theta, phi}
                && matches(rpr3::encode(*decoded));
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
    const rpr3::Location special{
        std::bit_cast<double>(UINT64_C(0x7ff8000000001234)),
        std::numeric_limits<double>::infinity(),
        -std::numeric_limits<double>::infinity(),
    };
    constexpr auto angle_payload = UINT32_C(0x7fc01234);
    const auto angle_wire = rpr3::encode(rpr3::Orientation{
        std::bit_cast<float>(angle_payload), -0.0f, -std::numeric_limits<float>::infinity(),
    });
    const auto angles = rpr3::decode_orientation(angle_wire);
    const auto position_wire = rpr3::encode(special);
    const auto position = rpr3::decode_location(position_wire);
    if (count != 8
        || rpr3::decode_entity_identifier(short_id) != std::unexpected{rpr3::DecodeError::wrong_size}
        || rpr3::decode_entity_type(long_type) != std::unexpected{rpr3::DecodeError::wrong_size}
        || !rpr3::decode_location(nan_position)
        || rpr3::decode_location(short_id) != std::unexpected{rpr3::DecodeError::wrong_size}
        || rpr3::decode_orientation(long_type) != std::unexpected{rpr3::DecodeError::wrong_size}
        || !position || rpr3::is_finite(*position) || rpr3::encode(*position) != position_wire
        || !angles || rpr3::is_finite(*angles) || rpr3::encode(*angles) != angle_wire) {
        return 5;
    }
    std::cout << "8 shared records; short/oversized buffers rejected; special floats round-trip\n";
}
