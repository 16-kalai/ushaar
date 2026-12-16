cmake_minimum_required(VERSION 3.31.6)
project("ushaar" VERSION 0.1.0 LANGUAGES C CXX)

set(CMAKE_C_STANDARD 11)
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

if(NOT DEFINED LLAMA_CPP_DIR)
    message(FATAL_ERROR "LLAMA_CPP_DIR is not set (see app/build.gradle.kts)")
endif()

if(ANDROID_ABI STREQUAL "arm64-v8a")
    set(GGML_SYSTEM_ARCH "ARM")
    set(GGML_CPU_KLEIDIAI ON)   # Arm-optimised matmul kernels
    set(GGML_OPENMP ON)
else()
    message(FATAL_ERROR "Only arm64-v8a is supported (got ${ANDROID_ABI})")
endif()

# As a subproject, llama.cpp builds only the libraries: no tools, tests or server.
add_subdirectory(${LLAMA_CPP_DIR} build-llama)

add_library(ushaar SHARED verdict_jni.cpp)
target_compile_options(ushaar PRIVATE -Wall -Wextra -Wno-deprecated-declarations)
target_include_directories(ushaar PRIVATE ${LLAMA_CPP_DIR}/include ${LLAMA_CPP_DIR}/ggml/include)
target_link_libraries(ushaar llama ggml android log)
