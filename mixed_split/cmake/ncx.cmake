# The mixed split in the ncx builds (engine/src/nemochonk/CMakeLists.txt and hip/CMakeLists.txt).
# strata_mixed_split_ncx(<target>) links the seam library, sets the define and writes the build name both processes compare.
set(_strata_mixed_split_dir "${CMAKE_CURRENT_LIST_DIR}/..")
function(strata_mixed_split_ncx target)
  if(NOT TARGET strata_mixed_split)
    if(NOT DEFINED STRATA_MIXED_SPLIT_TESTS)
      set(STRATA_MIXED_SPLIT_TESTS OFF)
    endif()
    add_subdirectory("${_strata_mixed_split_dir}" "${CMAKE_BINARY_DIR}/mixed_split")
    set_target_properties(strata_mixed_split PROPERTIES POSITION_INDEPENDENT_CODE ON)
  endif()
  # checked at every build, not only at configure time: the header changes only when the commit does
  set(_gen "${CMAKE_BINARY_DIR}/mixed_split_generated")
  add_custom_target(${target}_build_id BYPRODUCTS "${_gen}/ncx_build_id.hpp"
    COMMAND "${CMAKE_COMMAND}" "-DOUT=${_gen}/ncx_build_id.hpp" "-DREPO=${_strata_mixed_split_dir}" -P "${_strata_mixed_split_dir}/cmake/build_id.cmake"
    VERBATIM)
  add_dependencies(${target} ${target}_build_id)
  target_include_directories(${target} PRIVATE "${_gen}")
  target_compile_definitions(${target} PRIVATE STRATA_MIXED_SPLIT=1)
  target_link_libraries(${target} PRIVATE strata_mixed_split)
endfunction()
