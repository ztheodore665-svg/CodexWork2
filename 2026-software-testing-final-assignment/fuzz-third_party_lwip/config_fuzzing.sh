#!/usr/bin/env bash
set -euo pipefail
root=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)
usage() { printf 'Usage: %s [positive-runs [new-output-directory]] | [--runs N | --seconds N] [new-output-directory]\n' "$0" >&2; }
mode=--runs; budget=300
if [ "$#" -gt 0 ]; then
    case "$1" in
        --runs|--seconds)
            [ "$#" -ge 2 ] && [ "$#" -le 3 ] || { usage; exit 2; }
            mode=$1; budget=$2; shift 2 ;;
        *) [ "$#" -le 2 ] || { usage; exit 2; }; budget=$1; shift ;;
    esac
fi
case "$budget" in ''|0*|*[!0-9]*) printf 'Budget must be a positive decimal integer.\n' >&2; exit 2 ;; esac
[ -f "$root/fuzz/myfuzzer.cpp" ] && [ -d "$root/fuzz/corpus" ] || {
    printf 'Missing fuzz/myfuzzer.cpp or fuzz/corpus. Extract the complete package.\n' >&2; exit 1;
}
out=${1:-"$root/fuzz/run"}
if ! mkdir -- "$out"; then printf 'Choose a fresh output directory whose parent exists.\n' >&2; exit 1; fi
out=$(CDPATH= cd -- "$out" && pwd -P)
suffix=
case "$(uname -s)" in
    MINGW*|MSYS*) suffix=.exe; native_root=$(CDPATH= cd -- "$root" && pwd -W); native_out=$(CDPATH= cd -- "$out" && pwd -W) ;;
    *) native_root=$root; native_out=$out ;;
esac
if [ "${FUZZ_USE_PREBUILT:-0}" = 1 ]; then
    [ "$suffix" = .exe ] || { printf 'The bundled executable is for Windows x86-64.\n' >&2; exit 2; }
    mkdir -- "$out/bin"
    cp -- "$root/fuzz/bin/windows-x86_64/third_party_lwip-fuzz.exe" "$root/fuzz/bin/windows-x86_64/"*.dll "$out/bin/"
else
    cmake -S "$native_root/fuzz" -B "$native_out/build" -G Ninja \
        "-DCMAKE_C_COMPILER=${CC:-clang}" "-DCMAKE_CXX_COMPILER=${CXX:-clang++}" \
        -DCMAKE_BUILD_TYPE=RelWithDebInfo -DCMAKE_EXPORT_COMPILE_COMMANDS=ON > "$out/build.log" 2>&1 || { cat "$out/build.log"; exit 1; }
    cmake --build "$native_out/build" --target myfuzzer --parallel "${FUZZ_JOBS:-2}" >> "$out/build.log" 2>&1 || { cat "$out/build.log"; exit 1; }
fi
cp -R -- "$root/fuzz/corpus" "$out/corpus"
cp -- "$root/fuzz/target.dict" "$out/target.dict"
if [ "$mode" = --runs ]; then limit="-runs=$budget"; else limit="-max_total_time=$budget"; fi
cd -- "$out"
mkdir -- artifacts
date -u '+%Y-%m-%dT%H:%M:%SZ' > started-at.txt
printf 'mode=%s\nbudget=%s\nseed=%s\nmax_len=4096\n' "$mode" "$budget" "${FUZZ_SEED:-17}" > parameters.txt
status=0
LLVM_PROFILE_FILE=fuzz.profraw "./bin/third_party_lwip-fuzz$suffix" "$limit" \
    "-seed=${FUZZ_SEED:-17}" -max_len=4096 -timeout=10 -rss_limit_mb=1024 \
    -print_final_stats=1 -artifact_prefix=artifacts/ -dict=target.dict corpus > fuzz.log 2>&1 || status=$?
date -u '+%Y-%m-%dT%H:%M:%SZ' > finished-at.txt
printf '%s\n' "$status" > exit-code.txt
cat fuzz.log
printf 'Run directory: %s\n' "$out"
exit "$status"
