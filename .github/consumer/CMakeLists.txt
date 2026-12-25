cmake_minimum_required(VERSION 3.25)
project(rpr3_installed_consumers LANGUAGES C CXX)

find_package(rpr3_semantics CONFIG REQUIRED)
enable_testing()

# Reuse the wire checks, getting headers and libraries only from installed targets.
set(fixtures "${CMAKE_CURRENT_SOURCE_DIR}/../../tests")
foreach(name IN ITEMS cabi catalog_cabi generated_records)
  add_executable(${name} "${fixtures}/${name}.c")
  target_compile_features(${name} PRIVATE c_std_11)
  target_link_libraries(${name} PRIVATE rpr3::cabi)
  add_test(NAME ${name} COMMAND ${name})
  if(WIN32)
    set_tests_properties(${name} PROPERTIES ENVIRONMENT_MODIFICATION
      "PATH=path_list_prepend:$<TARGET_FILE_DIR:rpr3::cabi>")
  endif()
endforeach()

add_executable(dynamic "${fixtures}/dynamic.cpp")
target_link_libraries(dynamic PRIVATE rpr3::semantics)
add_test(NAME dynamic COMMAND dynamic
  "${fixtures}/dynamic_vectors.tsv" "${fixtures}/rpr_extended_vectors.tsv")
