#!/usr/bin/env bash
set -euo pipefail

root=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)
vuln="$root/fuzz/vuln_repro"
build="$vuln/build"
results="$root/reports/vulnerability-repro/$(date -u '+%Y%m%dT%H%M%SZ')"

command -v cmake >/dev/null || { printf 'cmake is required.\n' >&2; exit 2; }
command -v ninja >/dev/null || { printf 'ninja is required.\n' >&2; exit 2; }
command -v python3 >/dev/null || { printf 'Python 3 is required.\n' >&2; exit 2; }
python3 "$vuln/generate_cve_corpus.py" --check

CC=${CC:-clang} CXX=${CXX:-clang++} cmake -S "$vuln" -B "$build" -G Ninja \
    "-DCMAKE_C_COMPILER=${CC:-clang}" "-DCMAKE_CXX_COMPILER=${CXX:-clang++}" \
    -DCMAKE_BUILD_TYPE=RelWithDebInfo -DCMAKE_EXPORT_COMPILE_COMMANDS=ON
cmake --build "$build" --target mdns_fuzzer snmpv3_fuzzer --parallel "${FUZZ_JOBS:-2}"
mkdir -p "$results/mdns/artifacts" "$results/snmpv3/artifacts"

run_case() {
    local name=$1 binary=$2 input=$3 expected_frame=$4 out="$results/$1"
    local status=0 symbol
    if [ "$name" = mdns ]; then symbol=mdns_handle_response; else symbol=snmp_parse_inbound_frame; fi
    LLVM_PROFILE_FILE="$out/$name.profraw" "$binary" -runs=1 -seed=17 -max_len=4096 \
        -timeout=10 -rss_limit_mb=1024 "-artifact_prefix=$out/artifacts/" "$input" \
        >"$out/$name.log" 2>&1 || status=$?
    printf '%s\n' "$status" >"$out/exit-code.txt"
    if grep -q 'AddressSanitizer: stack-buffer-overflow' "$out/$name.log" && grep -q "$symbol" "$out/$name.log"; then
        printf '%s: ASan reproduced the expected overflow in %s (exit %s).\n' "$expected_frame" "$symbol" "$status"
        return 0
    fi
    printf '%s: expected ASan stack-buffer-overflow in %s was not confirmed; inspect %s\n' \
        "$expected_frame" "$symbol" "$out/$name.log" >&2
    return 1
}

status=0
run_case mdns "$vuln/bin/mdns_fuzzer" \
    "$vuln/corpus/mdns/mdns-cve-2026-112062-srv-rdlen-zero.bin" CVE-2026-112062 || status=1
run_case snmpv3 "$vuln/bin/snmpv3_fuzzer" \
    "$vuln/corpus/snmpv3/snmpv3-cve-2026-8836-authparams-oversized.bin" CVE-2026-8836 || status=1
printf 'Reproduction logs: %s\n' "$results"
exit "$status"
