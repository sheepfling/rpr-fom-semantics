# Pin every field and row in declaration order without shipping duplicate tables.
execute_process(COMMAND "${EXE}" OUTPUT_VARIABLE rows COMMAND_ERROR_IS_FATAL ANY)
string(SHA256 actual "${rows}")
if(NOT actual STREQUAL EXPECTED)
  message(FATAL_ERROR "Declaration digest ${actual} differs from ${EXPECTED}")
endif()
