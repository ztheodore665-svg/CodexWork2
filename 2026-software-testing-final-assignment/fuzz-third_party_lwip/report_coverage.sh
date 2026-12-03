#!/usr/bin/env bash
set -euo pipefail
root=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)
[ "$#" -le 1 ] || { printf 'Usage: %s [run-directory]\n' "$0" >&2; exit 2; }
out=${1:-"$root/fuzz/run"}
out=$(CDPATH= cd -- "$out" && pwd -P)
report_dir="$root/reports/${out##*/}"
mkdir -p -- "$report_dir"
suffix=
source_root=$root; native_out=$out; native_report=$report_dir
case "$(uname -s)" in
    MINGW*|MSYS*)
        suffix=.exe; source_root=$(CDPATH= cd -- "$root" && pwd -W)
        native_out=$(CDPATH= cd -- "$out" && pwd -W)
        native_report=$(CDPATH= cd -- "$report_dir" && pwd -W) ;;
esac
binary="$native_out/bin/third_party_lwip-fuzz$suffix"
[ -s "$out/fuzz.profraw" ] && [ -f "$binary" ] || { printf 'Matching binary and fuzz.profraw are required.\n' >&2; exit 1; }
profdata=${LLVM_PROFDATA:-llvm-profdata}; cov=${LLVM_COV:-llvm-cov}
"$profdata" merge -sparse "$native_out/fuzz.profraw" -o "$native_out/fuzz.profdata"
cd -- "$root"
for scope in targets core; do
    if [ "$scope" = targets ]; then manifest=coverage-files.txt; else manifest=coverage-core-files.txt; fi
    files=()
    while IFS= read -r source || [ -n "$source" ]; do
        source=${source%$'\r'}
        [ -n "$source" ] || continue
        [ -f "$root/$source" ] || { printf 'Coverage source is missing: %s\n' "$source" >&2; exit 1; }
        files+=("$source_root/$source")
    done < "$root/fuzz/$manifest"
    [ "${#files[@]}" -gt 0 ] || { printf 'Empty coverage manifest.\n' >&2; exit 1; }
    cp -- "$root/fuzz/$manifest" "$report_dir/$scope-files.txt"
    "$cov" report "$binary" "-instr-profile=$native_out/fuzz.profdata" \
        "-compilation-dir=$source_root" "${files[@]}" > "$report_dir/$scope-coverage.txt"
    "$cov" export "$binary" "-instr-profile=$native_out/fuzz.profdata" -summary-only \
        "-compilation-dir=$source_root" "${files[@]}" > "$report_dir/$scope-coverage.json"
    "$cov" show "$binary" "-instr-profile=$native_out/fuzz.profdata" \
        "-compilation-dir=$source_root" -format=html "-output-dir=$native_report/$scope-html" \
        -show-branches=count "${files[@]}"
done
cat "$report_dir/targets-coverage.txt"
printf 'Target HTML: %s/targets-html/index.html\nCore HTML: %s/core-html/index.html\n' "$report_dir" "$report_dir"
