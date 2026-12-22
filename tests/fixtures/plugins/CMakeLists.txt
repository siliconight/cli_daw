# Our own small plugins with predictable behavior. FIXTURE_KIND selects one.
set(kinds Synth Gain Latency CrashOnLoad HangOnLoad CrashOnRender BadAudio Probe)
set(index 0)
foreach(kind IN LISTS kinds)
    set(target "DawFixture${kind}")
    add_library(${target} MODULE fixture.cpp "${VST3_SDK_ROOT}/public.sdk/source/main/dllmain.cpp"
        "${VST3_SDK_ROOT}/public.sdk/source/vst/vstsinglecomponenteffect.cpp")
    target_compile_definitions(${target} PRIVATE FIXTURE_KIND=${index} FIXTURE_NAME="${target}")
    target_link_libraries(${target} PRIVATE vst3_plugin ws2_32)
    set_target_properties(${target} PROPERTIES CXX_STANDARD 17 SUFFIX ".vst3"
        LIBRARY_OUTPUT_DIRECTORY "$<1:${OUT_BIN}/fixtures/${target}.vst3/Contents/x86_64-win>")
    if(index LESS 3)
        add_test(NAME validator_${target}
            COMMAND validator "${OUT_BIN}/fixtures/${target}.vst3")
    endif()
    math(EXPR index "${index} + 1")
endforeach()
