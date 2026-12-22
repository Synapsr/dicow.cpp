# The DiCoW worker: Sondine's sources (sondine/) on whisper.cpp with the patch
# applied. ./dicow runs this; it fetches and patches whisper.cpp first.
cmake_minimum_required(VERSION 3.16)
project(dicow C CXX)

set(WHISPER_DIR "${CMAKE_SOURCE_DIR}/build/whisper.cpp" CACHE PATH "whisper.cpp, patched")
set(WHISPER_REVISION "unknown" CACHE STRING "whisper.cpp's revision")
set(PATCH_SHA256 "unknown" CACHE STRING "the patch's sha256")

if(NOT CMAKE_BUILD_TYPE)
  set(CMAKE_BUILD_TYPE Release)
endif()
set(CMAKE_C_STANDARD 17)
set(CMAKE_CXX_STANDARD 17)

set(BUILD_SHARED_LIBS OFF CACHE BOOL "" FORCE)
set(WHISPER_BUILD_TESTS OFF CACHE BOOL "" FORCE)
set(WHISPER_BUILD_EXAMPLES OFF CACHE BOOL "" FORCE)
set(WHISPER_BUILD_SERVER OFF CACHE BOOL "" FORCE)
set(GGML_OPENMP OFF CACHE BOOL "" FORCE)
# The Metal kernels go in as source, compiled by macOS at the first run: the
# Command Line Tools are enough, no Xcode and no Metal toolchain.
set(GGML_METAL_EMBED_LIBRARY ON CACHE BOOL "" FORCE)
add_subdirectory("${WHISPER_DIR}" whisper EXCLUDE_FROM_ALL)

find_package(Threads REQUIRED)
add_executable(dicow-worker
  sondine/sondine-dicow-worker.cpp sondine/dicow-turns.c sondine/worker-io.c)
target_compile_definitions(dicow-worker PRIVATE
  WHISPER_SOURCE_REVISION="${WHISPER_REVISION}" DICOW_PATCH_SHA256="${PATCH_SHA256}")
target_link_libraries(dicow-worker PRIVATE whisper Threads::Threads)
