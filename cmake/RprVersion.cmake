# Keep the Git describe mode and accepted tag format aligned with pyproject.toml.
set(_rpr_base "(0|[1-9][0-9]*)\\.(0|[1-9][0-9]*)\\.(0|[1-9][0-9]*)")
set(_rpr_release "${_rpr_base}((a|b|rc)(0|[1-9][0-9]*))?")
set(_rpr_tag_glob "v[0-9]*.[0-9]*.[0-9]*")
set(_rpr_full "0.0.0.dev0")
set(_rpr_describe "")
if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/.git")
  find_package(Git QUIET)
  if(Git_FOUND)
    execute_process(
      COMMAND "${GIT_EXECUTABLE}" describe --dirty --tags --long --match "${_rpr_tag_glob}"
      WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}"
      RESULT_VARIABLE _rpr_git_result OUTPUT_VARIABLE _rpr_describe
      ERROR_QUIET OUTPUT_STRIP_TRAILING_WHITESPACE)
    if(NOT _rpr_git_result EQUAL 0)
      set(_rpr_describe "")
      execute_process(
        COMMAND "${GIT_EXECUTABLE}" rev-list --count HEAD
        WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}"
        RESULT_VARIABLE _rpr_count_result OUTPUT_VARIABLE _rpr_count
        ERROR_QUIET OUTPUT_STRIP_TRAILING_WHITESPACE)
      if(_rpr_count_result EQUAL 0 AND _rpr_count MATCHES "^[0-9]+$")
        set(_rpr_full "0.0.0.dev${_rpr_count}")
      endif()
    endif()
  endif()
elseif(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/PKG-INFO")
  # setuptools-scm stamps the sdist so it can be built with no Git checkout.
  file(STRINGS "${CMAKE_CURRENT_SOURCE_DIR}/PKG-INFO" _rpr_version_line
    REGEX "^Version: " LIMIT_COUNT 1 ENCODING UTF-8)
  if(NOT _rpr_version_line MATCHES "^Version: (${_rpr_release}(\\.post[0-9]+)?(\\.dev[0-9]+)?)$")
    message(FATAL_ERROR "Invalid RPR package version in PKG-INFO")
  endif()
  set(_rpr_full "${CMAKE_MATCH_1}")
elseif(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/.git_archival.txt")
  # An exported archive knows its exact tag, not a reliable Git commit distance.
  file(STRINGS "${CMAKE_CURRENT_SOURCE_DIR}/.git_archival.txt" _rpr_refs
    REGEX "^ref-names: " LIMIT_COUNT 1 ENCODING UTF-8)
  if(_rpr_refs MATCHES "(^|[, ])tag: v(${_rpr_release})(,|$)")
    set(_rpr_full "${CMAKE_MATCH_2}")
  endif()
endif()

if(_rpr_describe MATCHES "^v(${_rpr_release})-([0-9]+)-g[0-9a-f]+(-dirty)?$")
  set(_rpr_tag "${CMAKE_MATCH_1}")
  string(REGEX MATCH "-([0-9]+)-g[0-9a-f]+(-dirty)?$" _rpr_tail "${_rpr_describe}")
  set(_rpr_distance "${CMAKE_MATCH_1}")
  set(_rpr_dirty "${CMAKE_MATCH_2}")
  if(_rpr_distance STREQUAL "0" AND _rpr_dirty STREQUAL "")
    set(_rpr_full "${_rpr_tag}")
  else()
    set(_rpr_full "${_rpr_tag}.post1.dev${_rpr_distance}")
  endif()
elseif(_rpr_describe MATCHES "^v(${_rpr_release})$")
  set(_rpr_full "${CMAKE_MATCH_1}")
elseif(NOT _rpr_describe STREQUAL "")
  message(FATAL_ERROR "Invalid RPR version tag in Git description: ${_rpr_describe}")
endif()

string(REGEX MATCH "^${_rpr_base}" RPR3_SEMANTICS_CORE_VERSION "${_rpr_full}")
set(RPR3_SEMANTICS_FULL_VERSION "${_rpr_full}")
