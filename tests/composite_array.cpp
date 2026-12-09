#include <rpr3/array_records.hpp>
#include <rpr3/composite_records.hpp>

#include <algorithm>
#include <array>
#include <compare>

static_assert(std::three_way_comparable<rpr3::FederateIdentifier, std::strong_ordering>);
static_assert(std::three_way_comparable<rpr3::EntityIdentifier, std::strong_ordering>);
static_assert(std::three_way_comparable<rpr3::EntityType, std::strong_ordering>);
static_assert(std::three_way_comparable<rpr3::ClockTime, std::strong_ordering>);
static_assert(!std::three_way_comparable<rpr3::Location>);
static_assert(!std::three_way_comparable<rpr3::Orientation>);
static_assert(!std::three_way_comparable<rpr3::Point2GeomRec>);
static_assert(!std::three_way_comparable<rpr3::VelocityVector>);
static_assert(rpr3::ClockTime{0, 1} != rpr3::ClockTime{0, 2});

constexpr bool sorted_ids() {
    constexpr rpr3::EntityIdentifier first{{1, 2}, 8};
    constexpr rpr3::EntityIdentifier second{{1, 2}, 9};
    constexpr rpr3::EntityIdentifier third{{1, 3}, 0};
    constexpr rpr3::EntityIdentifier fourth{{2, 0}, 0};
    std::array ids{third, second, fourth, first};
    std::ranges::sort(ids);
    return ids == std::array{first, second, third, fourth};
}
static_assert(sorted_ids());

int main() {
    constexpr auto point = rpr3::Point2GeomRec{
        .location = {1, 2, 3},
        .velocity = {1, 2, 3},
    };
    constexpr auto wire = rpr3::encode(point);
    static_assert(wire.size() == 36 && wire[0] == std::byte{0x3f} && wire[24] == std::byte{0x3f});
    static_assert(rpr3::decode_point2_geom_rec(wire) == point);
    constexpr std::array in{rpr3::ClockTime{-7, 0xfedcba98}};
    constexpr auto required = rpr3::ClockTimeArray::encoded_size(in.size());
    static_assert(required == 12);
    std::array<std::byte, 13> out{};
    out.back() = std::byte{0xff};
    if (rpr3::ClockTimeArray::encode_into(in, out) != 12 || out.back() != std::byte{0xff}) return 1;
    std::array<rpr3::ClockTime, 1> observed{};
    if (rpr3::ClockTimeArray::decode_into(out, observed) != std::unexpected{rpr3::ArrayError::wrong_size}) return 2;
    if (rpr3::ClockTimeArray::decode_into(std::span{out}.first<12>(), observed) != 1) return 3;
    return observed[0].hours == -7 && observed[0].time_past_the_hour == 0xfedcba98 ? 0 : 4;
}
