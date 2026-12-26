cmake_minimum_required(VERSION 3.25)
project(cli_daw VERSION 0.5.0 LANGUAGES CXX)

if(NOT WIN32 OR NOT MSVC OR NOT CMAKE_SIZEOF_VOID_P EQUAL 8)
    message(FATAL_ERROR "Only Windows x64 with MSVC is supported so far.")
endif()

set(VST3_SDK_ROOT "" CACHE PATH "Pinned VST3 SDK checkout (scripts/dev.py fetch)")
set(JSON_INCLUDE_DIR "" CACHE PATH "Folder containing the pinned json.hpp")
set(MINIAUDIO_INCLUDE_DIR "" CACHE PATH "Folder containing the pinned miniaudio.h")

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
# Static runtime: plugins and the engine need no Visual C++ redistributable.
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")
add_compile_options(/MP /utf-8 /EHsc /permissive-)
add_compile_definitions(UNICODE _UNICODE NOMINMAX WIN32_LEAN_AND_MEAN
    $<IF:$<CONFIG:Debug>,DEVELOPMENT=1,RELEASE=1>)

set(OUT_BIN "${CMAKE_BINARY_DIR}/bin")
include(cmake/vst3sdk.cmake)

add_library(miniaudio STATIC engine/src/miniaudio.cpp)
target_include_directories(miniaudio SYSTEM PUBLIC "${MINIAUDIO_INCLUDE_DIR}")

add_library(daw_engine STATIC
    engine/src/mixer.cpp
    engine/src/playback.cpp
    engine/src/plugin_host.cpp
    engine/src/render.cpp
    engine/src/timeline.cpp
    engine/src/wav_writer.cpp)
target_include_directories(daw_engine PUBLIC engine/src "${JSON_INCLUDE_DIR}")
target_link_libraries(daw_engine PUBLIC vst3_hosting PRIVATE miniaudio)
target_compile_options(daw_engine PRIVATE /W4 /WX)

add_executable(daw-engine engine/src/main.cpp engine/src/daw-engine.manifest)
target_link_libraries(daw-engine PRIVATE daw_engine)
target_compile_options(daw-engine PRIVATE /W4 /WX)
target_compile_definitions(daw-engine PRIVATE DAW_VERSION="${PROJECT_VERSION}")
set_target_properties(daw-engine PROPERTIES RUNTIME_OUTPUT_DIRECTORY "$<1:${OUT_BIN}>")

# Our own synth. The core is portable: it knows nothing of plugins, files or Windows.
add_library(vcse_core STATIC engine/synth/patch.cpp engine/synth/synth.cpp)
target_include_directories(vcse_core PUBLIC engine/synth)
target_compile_options(vcse_core PRIVATE /W4 /WX)

enable_testing()
add_executable(synth_tests engine/tests/synth_tests.cpp)
target_link_libraries(synth_tests PRIVATE vcse_core)
target_compile_options(synth_tests PRIVATE /W4 /WX)
add_test(NAME synth_tests COMMAND synth_tests)

# The synth as a plugin for any DAW. The recipes are built in, so it makes sound by itself.
file(GLOB RECIPES CONFIGURE_DEPENDS "${CMAKE_SOURCE_DIR}/src/cli_daw/instruments/*.vcse")
set(RECIPE_TEXT "")
foreach(recipe IN LISTS RECIPES)
    set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${recipe}")
    file(READ "${recipe}" text)
    string(APPEND RECIPE_TEXT "R\"recipe(${text})recipe\",\n")
endforeach()
file(CONFIGURE OUTPUT "${CMAKE_BINARY_DIR}/generated/recipes.inc" CONTENT "@RECIPE_TEXT@" @ONLY)
add_library(VCSE MODULE engine/synth/plugin.cpp "${VST3_SDK_ROOT}/public.sdk/source/main/dllmain.cpp"
    "${VST3_SDK_ROOT}/public.sdk/source/vst/vstsinglecomponenteffect.cpp")
target_include_directories(VCSE PRIVATE "${CMAKE_BINARY_DIR}/generated" "${JSON_INCLUDE_DIR}")
target_link_libraries(VCSE PRIVATE vcse_core vst3_plugin)
set_target_properties(VCSE PROPERTIES SUFFIX ".vst3"
    LIBRARY_OUTPUT_DIRECTORY "$<1:${OUT_BIN}/VCSE.vst3/Contents/x86_64-win>")
add_test(NAME validator_VCSE COMMAND validator "${OUT_BIN}/VCSE.vst3")

# Our own guitar amplifiers, built the same way.
add_library(amp_core STATIC engine/amp/amp.cpp engine/amp/heavy.cpp)
target_include_directories(amp_core PUBLIC engine/amp)
target_compile_options(amp_core PRIVATE /W4 /WX)
add_executable(amp_tests engine/tests/amp_tests.cpp)
target_link_libraries(amp_tests PRIVATE amp_core)
target_compile_options(amp_tests PRIVATE /W4 /WX)
add_test(NAME amp_tests COMMAND amp_tests)
add_executable(heavy_tests engine/tests/heavy_tests.cpp)
target_link_libraries(heavy_tests PRIVATE amp_core)
target_compile_options(heavy_tests PRIVATE /W4 /WX)
add_test(NAME heavy_tests COMMAND heavy_tests)
function(add_amplifier target name source)
    add_library(${target} MODULE ${source} "${VST3_SDK_ROOT}/public.sdk/source/main/dllmain.cpp"
        "${VST3_SDK_ROOT}/public.sdk/source/vst/vstsinglecomponenteffect.cpp")
    target_link_libraries(${target} PRIVATE amp_core vst3_plugin)
    set_target_properties(${target} PROPERTIES SUFFIX ".vst3" OUTPUT_NAME "${name}"
        LIBRARY_OUTPUT_DIRECTORY "$<1:${OUT_BIN}/${name}.vst3/Contents/x86_64-win>")
    add_test(NAME validator_${target} COMMAND validator "${OUT_BIN}/${name}.vst3")
endfunction()
add_amplifier(Woodgrain "Woodgrain" engine/amp/plugin.cpp)
add_amplifier(IronCurrent "Iron Current" engine/amp/heavy_plugin.cpp)

add_executable(engine_tests engine/tests/engine_tests.cpp)
target_link_libraries(engine_tests PRIVATE daw_engine)
target_compile_options(engine_tests PRIVATE /W4 /WX)
add_test(NAME engine_tests COMMAND engine_tests)

add_subdirectory(tests/fixtures/plugins)
