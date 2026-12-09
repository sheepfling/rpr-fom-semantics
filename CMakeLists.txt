cmake_minimum_required(VERSION 3.25)
project(rpr3_semantics VERSION 0.1.0 LANGUAGES CXX)

include(CTest)
include(GNUInstallDirs)
add_library(rpr3_semantics INTERFACE)
add_library(rpr3::semantics ALIAS rpr3_semantics)
set_target_properties(rpr3_semantics PROPERTIES EXPORT_NAME semantics)
target_compile_features(rpr3_semantics INTERFACE cxx_std_23)
target_include_directories(rpr3_semantics INTERFACE
  $<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}/include>
  $<INSTALL_INTERFACE:${CMAKE_INSTALL_INCLUDEDIR}>)

install(TARGETS rpr3_semantics EXPORT rpr3_semantics_targets)
install(DIRECTORY include/ DESTINATION ${CMAKE_INSTALL_INCLUDEDIR})
install(EXPORT rpr3_semantics_targets FILE rpr3_semanticsConfig.cmake
  NAMESPACE rpr3:: DESTINATION ${CMAKE_INSTALL_LIBDIR}/cmake/rpr3_semantics)

if(BUILD_TESTING)
  add_executable(rpr3_golden tests/golden.cpp)
  target_link_libraries(rpr3_golden PRIVATE rpr3::semantics)
  add_test(NAME rpr3_golden COMMAND rpr3_golden "${CMAKE_CURRENT_SOURCE_DIR}/tests/golden.txt")
  add_executable(rpr3_catalog tests/catalog.cpp)
  target_link_libraries(rpr3_catalog PRIVATE rpr3::semantics)
  add_test(NAME rpr3_catalog COMMAND rpr3_catalog "${CMAKE_CURRENT_SOURCE_DIR}/src/rpr3_semantics/catalog.tsv")
endif()
