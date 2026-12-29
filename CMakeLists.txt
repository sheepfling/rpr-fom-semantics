cmake_minimum_required(VERSION 3.25)
include(cmake/RprVersion.cmake)
project(rpr3_semantics VERSION ${RPR3_SEMANTICS_CORE_VERSION} LANGUAGES C CXX)

include(CTest)
include(GNUInstallDirs)
include(CMakePackageConfigHelpers)
configure_file(cmake/version.hpp.in generated/rpr3/version.hpp @ONLY)
add_library(rpr3_semantics INTERFACE)
add_library(rpr3::semantics ALIAS rpr3_semantics)
set_target_properties(rpr3_semantics PROPERTIES EXPORT_NAME semantics)
target_compile_features(rpr3_semantics INTERFACE cxx_std_23)
target_include_directories(rpr3_semantics INTERFACE
  $<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}/include>
  $<BUILD_INTERFACE:${CMAKE_CURRENT_BINARY_DIR}/generated>
  $<INSTALL_INTERFACE:${CMAKE_INSTALL_INCLUDEDIR}>)

add_library(rpr3_cabi SHARED cpp/cabi.cpp cpp/cabi_records.cpp cpp/cabi_composite_records.cpp cpp/cabi_array_records.cpp cpp/catalog_cabi.cpp)
add_library(rpr3::cabi ALIAS rpr3_cabi)
set_target_properties(rpr3_cabi PROPERTIES EXPORT_NAME cabi CXX_VISIBILITY_PRESET hidden VISIBILITY_INLINES_HIDDEN ON)
target_compile_definitions(rpr3_cabi PRIVATE RPR3_CABI_BUILD)
target_link_libraries(rpr3_cabi PRIVATE rpr3::semantics)
target_include_directories(rpr3_cabi PUBLIC
  $<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}/include>
  $<INSTALL_INTERFACE:${CMAKE_INSTALL_INCLUDEDIR}>)

install(TARGETS rpr3_semantics rpr3_cabi EXPORT rpr3_semantics_targets)
install(FILES LICENSE SISO-DATA-NOTICE.txt
  DESTINATION "${CMAKE_INSTALL_DATADIR}/licenses/${PROJECT_NAME}")
install(DIRECTORY include/ DESTINATION ${CMAKE_INSTALL_INCLUDEDIR})
install(FILES "${CMAKE_CURRENT_BINARY_DIR}/generated/rpr3/version.hpp"
  DESTINATION "${CMAKE_INSTALL_INCLUDEDIR}/rpr3")
set(_rpr_config_dir "${CMAKE_INSTALL_LIBDIR}/cmake/rpr3_semantics")
install(EXPORT rpr3_semantics_targets FILE rpr3_semanticsTargets.cmake
  NAMESPACE rpr3:: DESTINATION "${_rpr_config_dir}")
configure_package_config_file(cmake/rpr3_semanticsConfig.cmake.in
  rpr3_semanticsConfig.cmake INSTALL_DESTINATION "${_rpr_config_dir}")
if(RPR3_SEMANTICS_FULL_VERSION STREQUAL RPR3_SEMANTICS_CORE_VERSION)
  write_basic_package_version_file(rpr3_semanticsConfigVersion.cmake
    VERSION "${RPR3_SEMANTICS_CORE_VERSION}" COMPATIBILITY ExactVersion)
else()
  configure_file(cmake/UnversionedPrerelease.cmake.in rpr3_semanticsConfigVersion.cmake @ONLY)
endif()
install(FILES
  "${CMAKE_CURRENT_BINARY_DIR}/rpr3_semanticsConfig.cmake"
  "${CMAKE_CURRENT_BINARY_DIR}/rpr3_semanticsConfigVersion.cmake"
  DESTINATION "${_rpr_config_dir}")

if(BUILD_TESTING)
  add_executable(rpr3_named_enums tests/enums.cpp)
  target_link_libraries(rpr3_named_enums PRIVATE rpr3::semantics)
  add_test(NAME rpr3_named_enums COMMAND rpr3_named_enums)
  add_executable(rpr3_catalog_cabicheck tests/catalog_cabi.c)
  target_compile_features(rpr3_catalog_cabicheck PRIVATE c_std_11)
  target_link_libraries(rpr3_catalog_cabicheck PRIVATE rpr3::cabi)
  add_test(NAME rpr3_catalog_cabicheck COMMAND rpr3_catalog_cabicheck)
  add_executable(rpr3_dynamic tests/dynamic.cpp)
  target_link_libraries(rpr3_dynamic PRIVATE rpr3::semantics)
  add_test(NAME rpr3_dynamic COMMAND rpr3_dynamic "${CMAKE_CURRENT_SOURCE_DIR}/tests/dynamic_vectors.tsv" "${CMAKE_CURRENT_SOURCE_DIR}/tests/rpr_extended_vectors.tsv")
  add_executable(rpr3_static_record_arrays tests/static_record_arrays.cpp)
  target_link_libraries(rpr3_static_record_arrays PRIVATE rpr3::semantics)
  add_test(NAME rpr3_static_record_arrays COMMAND rpr3_static_record_arrays)
  add_executable(rpr3_static_records tests/static_records.cpp)
  target_link_libraries(rpr3_static_records PRIVATE rpr3::semantics)
  add_test(NAME rpr3_static_records COMMAND rpr3_static_records)
  add_executable(rpr3_scalar_arrays tests/scalar_arrays.cpp)
  target_link_libraries(rpr3_scalar_arrays PRIVATE rpr3::semantics)
  add_test(NAME rpr3_scalar_arrays COMMAND rpr3_scalar_arrays)
  add_executable(rpr3_scalars tests/scalars.cpp)
  target_link_libraries(rpr3_scalars PRIVATE rpr3::semantics)
  add_test(NAME rpr3_scalars COMMAND rpr3_scalars)
  add_executable(rpr3_projection tests/projection.cpp)
  target_link_libraries(rpr3_projection PRIVATE rpr3::semantics)
  add_test(NAME rpr3_projection COMMAND rpr3_projection)
  add_executable(rpr3_registry tests/registry.cpp)
  target_link_libraries(rpr3_registry PRIVATE rpr3::semantics)
  add_test(NAME rpr3_registry COMMAND "${CMAKE_COMMAND}"
    "-DEXE=$<TARGET_FILE:rpr3_registry>"
    -DEXPECTED=de7799db110883ac32d5d0c6fbc92d90b5e0e185b0c2e7297a8671b879cbafc6
    -P "${CMAKE_CURRENT_SOURCE_DIR}/tests/check_rows.cmake")
  add_executable(rpr3_composite_array tests/composite_array.cpp)
  target_link_libraries(rpr3_composite_array PRIVATE rpr3::semantics)
  add_test(NAME rpr3_composite_array COMMAND rpr3_composite_array)
  add_executable(rpr3_generated_records tests/generated_records.c)
  target_compile_features(rpr3_generated_records PRIVATE c_std_11)
  target_link_libraries(rpr3_generated_records PRIVATE rpr3::cabi)
  add_test(NAME rpr3_generated_records COMMAND rpr3_generated_records)
  add_executable(rpr3_cabicheck tests/cabi.c)
  target_compile_features(rpr3_cabicheck PRIVATE c_std_11)
  target_link_libraries(rpr3_cabicheck PRIVATE rpr3::cabi)
  add_test(NAME rpr3_cabicheck COMMAND rpr3_cabicheck)
  add_executable(rpr3_golden tests/golden.cpp)
  target_link_libraries(rpr3_golden PRIVATE rpr3::semantics)
  add_test(NAME rpr3_golden COMMAND rpr3_golden "${CMAKE_CURRENT_SOURCE_DIR}/tests/golden.txt")
  add_executable(rpr3_catalog tests/catalog.cpp)
  target_link_libraries(rpr3_catalog PRIVATE rpr3::semantics)
  add_test(NAME rpr3_catalog COMMAND "${CMAKE_COMMAND}"
    "-DEXE=$<TARGET_FILE:rpr3_catalog>"
    -DEXPECTED=ce435a5183a060478238e0656c4f3c7d223c1bb88c6dcfee41252869587b0d08
    -P "${CMAKE_CURRENT_SOURCE_DIR}/tests/check_rows.cmake")
endif()
