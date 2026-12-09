#include <cstdint>
#include <type_traits>
#include <utility>
#include <rpr3/enums.hpp>
#include <rpr3/scalars.hpp>
#include <rpr3/static_records.hpp>

int main() {
    using Enum = rpr3::enums::PlatformSurfaceOtherVesselsSubcategoriesEnum8;
    using Wire = rpr3::scalars::PlatformSurfaceOtherVesselsSubcategoriesEnum8;
    static_assert(std::is_same_v<std::underlying_type_t<Enum>, std::uint8_t>);
    static_assert(std::to_underlying(Enum::v_Catamaran) == 7);
    static_assert(std::to_underlying(rpr3::enums::RPRboolean::v_True) == 1);
    static_assert(Wire{std::to_underlying(Enum::v_Catamaran)}.encode()[0] == std::byte{7});
    using namespace rpr3::static_records;
    using Color = rpr3::enums::ColorEnum8;
    constexpr SpeedBumpStruct known{.f_color = Color::v_Red_VGA};
    static_assert(decode_SpeedBumpStruct(encode(known))->f_color == Color::v_Red_VGA);
    constexpr SpeedBumpStruct unknown{.f_color = static_cast<Color>(255)};
    static_assert(std::to_underlying(decode_SpeedBumpStruct(encode(unknown))->f_color) == 255);
    constexpr rpr3::EntityType entity{.country_code = rpr3::enums::CountryEnum16::v_Andorra_AND};
    static_assert(rpr3::decode_entity_type(rpr3::encode(entity))->country_code == entity.country_code);
}
