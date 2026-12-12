#!/usr/bin/env bash
set -euo pipefail

agent_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)
package_root=$(CDPATH= cd -- "$agent_dir/.." && pwd -P)
project_dir=${PROJECT_DIR:-"$package_root/target/fuzz-third_party_lwip"}
stamp=$(date -u '+%Y%m%dT%H%M%SZ')
study_root=${1:-"$package_root/results/study-$stamp"}
mkdir -- "$study_root"

export CC=${CC:-clang-18}
export CXX=${CXX:-clang++-18}
export LLVM_PROFDATA=${LLVM_PROFDATA:-llvm-profdata-18}
export LLVM_COV=${LLVM_COV:-llvm-cov-18}
export PATH="/usr/lib/llvm-18/bin:$PATH"

if [[ -z "${OPENAI_BASE_URL:-}" || -z "${OPENAI_MODEL:-}" ]]; then
    printf '%s\n' 'Set OPENAI_BASE_URL and OPENAI_MODEL to an Ollama or OpenAI-compatible endpoint.' >&2
    printf '%s\n' 'This script requires a real LLM planner; use run_agent.py --planner rule only for offline checks.' >&2
    exit 2
fi

build_dir=${AGENT_BUILD_DIR:-"$study_root/build-cache"}
: > "$study_root/run-status.tsv"
for replicate in 1 2 3; do
    if (( replicate % 2 == 1 )); then modes=(baseline agent); else modes=(agent baseline); fi
    for mode in "${modes[@]}"; do
        run_dir="$study_root/${mode}-rep${replicate}"
        if [[ "$mode" == agent ]]; then planner=openai-compatible; else planner=rule; fi
        printf 'Running %s replicate %d, seed %d -> %s\n' "$mode" "$replicate" "$((16 + replicate))" "$run_dir"
        run_status=0
        python3 "$agent_dir/run_agent.py" \
            --project-dir "$project_dir" \
            --out-dir "$run_dir" \
            --build-dir "$build_dir" \
            --mode "$mode" \
            --planner "$planner" \
            --runs-total 20000 \
            --rounds 5 \
            --seed 17 \
            --llm-timeout "${LLM_TIMEOUT_SECONDS:-600}" \
            --replicate "$replicate" || run_status=$?
        printf '%s\t%s\t%s\n' "$mode" "$replicate" "$run_status" >> "$study_root/run-status.tsv"
    done
done

analysis_status=0
python3 "$agent_dir/analyze_results.py" "$study_root" || analysis_status=$?
printf 'Study complete: %s\n' "$study_root"
exit "$analysis_status"
