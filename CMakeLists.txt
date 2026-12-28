cmake_minimum_required(VERSION 3.20)
project(SEEK_Diagnostics VERSION 2.0.0 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

add_executable(seek-diagnostics main.cpp)
target_compile_options(seek-diagnostics PRIVATE
  $<$<CXX_COMPILER_ID:GNU,Clang>:-Wall;-Wextra;-Wpedantic;-Wconversion>
  $<$<CXX_COMPILER_ID:MSVC>:/W4;/permissive->
)

include(CTest)
if(BUILD_TESTING)
  add_test(NAME diagnostics-self-test COMMAND seek-diagnostics --self-test)
endif()
