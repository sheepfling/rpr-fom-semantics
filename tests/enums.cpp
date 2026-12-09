#include <cstdint>
#include <type_traits>
#include <utility>
#include <rpr3/enums.hpp>
#include <rpr3/scalars.hpp>

int main() {
    using Enum = rpr3::enums::PlatformSurfaceOtherVesselsSubcategoriesEnum8;
    using Wire = rpr3::scalars::PlatformSurfaceOtherVesselsSubcategoriesEnum8;
    static_assert(std::is_same_v<std::underlying_type_t<Enum>, std::uint8_t>);
    static_assert(std::to_underlying(Enum::v_Catamaran) == 7);
    static_assert(std::to_underlying(rpr3::enums::RPRboolean::v_True) == 1);
    static_assert(Wire{std::to_underlying(Enum::v_Catamaran)}.encode()[0] == std::byte{7});
}
