# The SDK's own build pulls in GUI code we do not use, so compile the parts we need.
if(NOT EXISTS "${VST3_SDK_ROOT}/pluginterfaces/base/funknown.h")
    message(FATAL_ERROR "VST3_SDK_ROOT is not set. Run: python scripts/dev.py fetch")
endif()
set(S "${VST3_SDK_ROOT}")
file(GLOB SDK_BASE_SOURCES CONFIGURE_DEPENDS
    "${S}/base/source/*.cpp" "${S}/base/thread/source/*.cpp" "${S}/pluginterfaces/base/*.cpp")
set(V "${S}/public.sdk/source/vst")

add_library(vst3_base STATIC ${SDK_BASE_SOURCES}
    "${S}/public.sdk/source/common/commoniids.cpp"
    "${S}/public.sdk/source/common/commonstringconvert.cpp"
    "${S}/public.sdk/source/common/memorystream.cpp"
    "${S}/public.sdk/source/main/moduleinit.cpp"
    "${V}/utility/stringconvert.cpp"
    "${V}/vstinitiids.cpp"
    "${V}/vstpresetfile.cpp")
target_include_directories(vst3_base SYSTEM PUBLIC "${S}")

add_library(vst3_plugin STATIC
    "${S}/public.sdk/source/common/pluginview.cpp"
    "${S}/public.sdk/source/main/pluginfactory.cpp"
    "${V}/vstbus.cpp" "${V}/vstcomponentbase.cpp" "${V}/vsteditcontroller.cpp"
    "${V}/vstparameters.cpp")
target_link_libraries(vst3_plugin PUBLIC vst3_base)

add_library(vst3_hosting STATIC
    "${V}/hosting/connectionproxy.cpp" "${V}/hosting/eventlist.cpp"
    "${V}/hosting/hostclasses.cpp" "${V}/hosting/module.cpp"
    "${V}/hosting/module_win32.cpp" "${V}/hosting/parameterchanges.cpp"
    "${S}/public.sdk/source/common/threadchecker_win32.cpp"
    "${V}/hosting/pluginterfacesupport.cpp" "${V}/hosting/processdata.cpp")
target_link_libraries(vst3_hosting PUBLIC vst3_base ole32 shell32 user32)

# The SDK is written for C++17.
set_target_properties(vst3_base vst3_plugin vst3_hosting PROPERTIES CXX_STANDARD 17)

# Steinberg's conformance checker, used to test our own fixture plugins.
file(GLOB_RECURSE VALIDATOR_TESTS CONFIGURE_DEPENDS "${V}/testsuite/*.cpp" "${V}/hosting/test/*.cpp")
set(VAL "${S}/public.sdk/samples/vst-hosting/validator/source")
add_executable(validator EXCLUDE_FROM_ALL ${VALIDATOR_TESTS}
    "${VAL}/main.cpp" "${VAL}/usediids.cpp" "${VAL}/validator.cpp"
    "${V}/moduleinfo/moduleinfoparser.cpp" "${V}/hosting/plugprovider.cpp" "${V}/utility/testing.cpp")
set_target_properties(validator PROPERTIES CXX_STANDARD 17 EXCLUDE_FROM_ALL OFF
    RUNTIME_OUTPUT_DIRECTORY "$<1:${OUT_BIN}>")
target_link_libraries(validator PRIVATE vst3_hosting)
