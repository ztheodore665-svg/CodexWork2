cmake_minimum_required(VERSION 3.22)
project(lwip_cve_repro LANGUAGES C CXX)

if(NOT CMAKE_C_COMPILER_ID STREQUAL "Clang" OR NOT CMAKE_CXX_COMPILER_ID STREQUAL "Clang")
    message(FATAL_ERROR "Use Clang and Clang++ from one LLVM toolchain.")
endif()

get_filename_component(package_root "${CMAKE_CURRENT_SOURCE_DIR}/../.." ABSOLUTE)
set(fuzz_dir "${package_root}/fuzz")
set(source_root "${package_root}/third_party_lwip")

file(STRINGS "${fuzz_dir}/coverage-core-files.txt" core_manifest)
set(lwip_sources)
foreach(source IN LISTS core_manifest)
    list(APPEND lwip_sources "${package_root}/${source}")
endforeach()

set(app_sources
    "${CMAKE_CURRENT_SOURCE_DIR}/snmpv3_fuzz_port.c"
    "${source_root}/src/apps/mdns/mdns.c"
    "${source_root}/src/apps/mdns/mdns_domain.c"
    "${source_root}/src/apps/mdns/mdns_out.c"
    "${source_root}/src/apps/snmp/snmp_asn1.c"
    "${source_root}/src/apps/snmp/snmp_core.c"
    "${source_root}/src/apps/snmp/snmp_mib2.c"
    "${source_root}/src/apps/snmp/snmp_mib2_icmp.c"
    "${source_root}/src/apps/snmp/snmp_mib2_interfaces.c"
    "${source_root}/src/apps/snmp/snmp_mib2_ip.c"
    "${source_root}/src/apps/snmp/snmp_mib2_snmp.c"
    "${source_root}/src/apps/snmp/snmp_mib2_system.c"
    "${source_root}/src/apps/snmp/snmp_mib2_tcp.c"
    "${source_root}/src/apps/snmp/snmp_mib2_udp.c"
    "${source_root}/src/apps/snmp/snmp_msg.c"
    "${source_root}/src/apps/snmp/snmp_netconn.c"
    "${source_root}/src/apps/snmp/snmp_pbuf_stream.c"
    "${source_root}/src/apps/snmp/snmp_raw.c"
    "${source_root}/src/apps/snmp/snmp_scalar.c"
    "${source_root}/src/apps/snmp/snmp_snmpv2_framework.c"
    "${source_root}/src/apps/snmp/snmp_snmpv2_usm.c"
    "${source_root}/src/apps/snmp/snmp_table.c"
    "${source_root}/src/apps/snmp/snmp_threadsync.c"
    "${source_root}/src/apps/snmp/snmp_traps.c"
    "${source_root}/src/apps/snmp/snmpv3.c"
    "${source_root}/src/apps/snmp/snmpv3_mbedtls.c")

set(compile_flags -fsanitize=fuzzer-no-link,address)
set(link_flags -fsanitize=fuzzer,address)
set(fuzzer_runtime)
if(WIN32)
    if(NOT MINGW OR NOT CMAKE_SIZEOF_VOID_P EQUAL 8)
        message(FATAL_ERROR "Windows requires x86-64 LLVM-MinGW UCRT.")
    endif()
    execute_process(COMMAND "${CMAKE_C_COMPILER}" --print-resource-dir
        OUTPUT_VARIABLE resources OUTPUT_STRIP_TRAILING_WHITESPACE COMMAND_ERROR_IS_FATAL ANY)
    get_filename_component(clang_bin "${CMAKE_C_COMPILER}" DIRECTORY)
    set(fuzzer_runtime "${resources}/lib/windows/libclang_rt.fuzzer-x86_64.a")
    if(NOT EXISTS "${fuzzer_runtime}")
        message(FATAL_ERROR "The LLVM-MinGW LibFuzzer runtime is missing.")
    endif()
    set(compile_flags -fsanitize=address -fsanitize-coverage=inline-8bit-counters,pc-table,trace-cmp,indirect-calls)
    set(link_flags -fsanitize=address -static-libstdc++ -static-libgcc)
endif()

add_library(lwip_vuln_core OBJECT ${lwip_sources} ${app_sources})
target_include_directories(lwip_vuln_core PUBLIC
    "${CMAKE_CURRENT_SOURCE_DIR}"
    "${fuzz_dir}"
    "${fuzz_dir}/port"
    "${source_root}/src/include")
target_compile_definitions(lwip_vuln_core PUBLIC LWIP_ENABLE_DISTRIBUTED_NET=0)
target_compile_options(lwip_vuln_core PRIVATE -O1 -g -fno-omit-frame-pointer ${compile_flags}
    -fprofile-instr-generate -fcoverage-mapping
    "-ffile-prefix-map=${package_root}=." -fcoverage-compilation-dir=.)

foreach(target mdns_fuzzer snmpv3_fuzzer)
    if(target STREQUAL "mdns_fuzzer")
        set(driver "${CMAKE_CURRENT_SOURCE_DIR}/mdns_fuzzer.cpp")
    else()
        set(driver "${CMAKE_CURRENT_SOURCE_DIR}/snmpv3_fuzzer.cpp")
    endif()
    add_executable(${target} "${driver}")
    target_link_libraries(${target} PRIVATE lwip_vuln_core ${fuzzer_runtime})
    target_compile_features(${target} PRIVATE cxx_std_11)
    target_compile_options(${target} PRIVATE -O1 -g -fno-omit-frame-pointer ${compile_flags}
        -fprofile-instr-generate -fcoverage-mapping
        "-ffile-prefix-map=${package_root}=." -fcoverage-compilation-dir=.)
    target_link_options(${target} PRIVATE ${link_flags} -fprofile-instr-generate)
    set_target_properties(${target} PROPERTIES RUNTIME_OUTPUT_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}/bin")
    if(WIN32)
        add_custom_command(TARGET ${target} POST_BUILD
            COMMAND "${CMAKE_COMMAND}" -E copy_if_different
                "${clang_bin}/libclang_rt.asan_dynamic-x86_64.dll"
                "${clang_bin}/libc++.dll" "${clang_bin}/libunwind.dll"
                "$<TARGET_FILE_DIR:${target}>")
    endif()
endforeach()
