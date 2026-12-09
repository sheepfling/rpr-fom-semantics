cmake_minimum_required(VERSION 3.25)
project(rpr3_semantics VERSION 0.1.0 LANGUAGES C CXX)

include(CTest)
include(GNUInstallDirs)
add_library(rpr3_semantics INTERFACE)
add_library(rpr3::semantics ALIAS rpr3_semantics)
set_target_properties(rpr3_semantics PROPERTIES EXPORT_NAME semantics)
target_compile_features(rpr3_semantics INTERFACE cxx_std_23)
target_include_directories(rpr3_semantics INTERFACE
  $<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}/include>
  $<INSTALL_INTERFACE:${CMAKE_INSTALL_INCLUDEDIR}>)

add_library(rpr3_cabi SHARED cpp/cabi.cpp cpp/cabi_records.cpp cpp/cabi_composite_records.cpp cpp/cabi_array_records.cpp)
add_library(rpr3::cabi ALIAS rpr3_cabi)
set_target_properties(rpr3_cabi PROPERTIES EXPORT_NAME cabi CXX_VISIBILITY_PRESET hidden VISIBILITY_INLINES_HIDDEN ON)
target_compile_definitions(rpr3_cabi PRIVATE RPR3_CABI_BUILD)
target_link_libraries(rpr3_cabi PRIVATE rpr3::semantics)
target_include_directories(rpr3_cabi PUBLIC
  $<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}/include>
  $<INSTALL_INTERFACE:${CMAKE_INSTALL_INCLUDEDIR}>)

install(TARGETS rpr3_semantics rpr3_cabi EXPORT rpr3_semantics_targets)
install(DIRECTORY include/ DESTINATION ${CMAKE_INSTALL_INCLUDEDIR})
install(EXPORT rpr3_semantics_targets FILE rpr3_semanticsConfig.cmake
  NAMESPACE rpr3:: DESTINATION ${CMAKE_INSTALL_LIBDIR}/cmake/rpr3_semantics)

if(BUILD_TESTING)
  add_executable(rpr3_registry tests/registry.cpp)
  target_link_libraries(rpr3_registry PRIVATE rpr3::semantics)
  add_test(NAME rpr3_registry COMMAND rpr3_registry "${CMAKE_CURRENT_SOURCE_DIR}/src/rpr3_semantics/registry.tsv")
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
  add_test(NAME rpr3_catalog COMMAND rpr3_catalog "${CMAKE_CURRENT_SOURCE_DIR}/src/rpr3_semantics/catalog.tsv")
endif()
