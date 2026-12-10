#!/usr/bin/env python3
"""A bounded, auditable coverage-guided fuzzing agent for the lwIP lab target.

The language model may select only a named seed focus. It never supplies shell
commands, file paths, source edits, or arbitrary arguments. All execution is
performed by this program through fixed argv lists and the existing LLVM tools.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

AGENT_DIR = Path(__file__).resolve().parent
PACKAGE_ROOT = AGENT_DIR.parent
DEFAULT_PROJECT = PACKAGE_ROOT / "target" / "fuzz-third_party_lwip"
FOCI = ("all", "ipv4", "ipv6", "control", "boundary")
FIXED_BASELINE = ("all", "ipv4", "ipv6", "control", "boundary")
FOCUS_RULES = {
    "all": lambda name: True,
    "ipv4": lambda name: name.startswith("ipv4-") or name == "ethernet-vlan-ipv4.bin",
    "ipv6": lambda name: name.startswith("ipv6-"),
    "control": lambda name: name.startswith(("arp-", "ipv4-igmp-", "ipv6-neighbor-", "ipv6-router-", "ipv6-mld-")),
    "boundary": lambda name: (
        name.startswith("truncated-") or name.startswith("unknown-")
        or "fragment" in name or "empty" in name or "options" in name
    ),
}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def tree_fingerprint(project: Path) -> str:
    """Fingerprint the source/config files that can affect this experiment."""
    paths: list[Path] = []
    for relative in ("fuzz", "third_party_lwip/src"):
        root = project / relative
        if root.exists():
            paths.extend(p for p in root.rglob("*") if p.is_file() and not any(
                part in {"build", "bin", "runs", "coverage-20261203T155435Z"}
                for part in p.parts
            ))
    for relative in ("config_fuzzing.sh", "report_coverage.sh"):
        candidate = project / relative
        if candidate.is_file():
            paths.append(candidate)
    digest = hashlib.sha256()
    for path in sorted(set(paths), key=lambda p: p.relative_to(project).as_posix()):
        rel = path.relative_to(project).as_posix().encode("utf-8")
        digest.update(len(rel).to_bytes(4, "big"))
        digest.update(rel)
        digest.update(bytes.fromhex(sha256_file(path)))
    return digest.hexdigest()


def run_logged(
    argv: list[str], *, cwd: Path, log_path: Path, env: dict[str, str] | None = None,
    timeout: int | None = None,
) -> tuple[int, float]:
    """Run a fixed command without a shell, preserving all output in a log."""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    start = time.monotonic()
    try:
        with log_path.open("wb") as log:
            result = subprocess.run(
                argv, cwd=cwd, env=env, stdout=log, stderr=subprocess.STDOUT,
                timeout=timeout, check=False,
            )
        code = result.returncode
    except subprocess.TimeoutExpired:
        code = 124
        with log_path.open("ab") as log:
            log.write(b"\nAGENT_TIMEOUT: subprocess exceeded the configured timeout.\n")
    return code, time.monotonic() - start


def read_text(path: Path, limit: int = 16_000) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")[-limit:]
    except OSError:
        return ""


def safe_focus_files(project: Path, focus: str) -> list[Path]:
    corpus = project / "fuzz" / "corpus"
    if focus not in FOCI or not corpus.is_dir():
        raise ValueError(f"Unknown focus or missing corpus: {focus}")
    files = sorted(p for p in corpus.iterdir() if p.is_file() and FOCUS_RULES[focus](p.name))
    if not files:
        raise RuntimeError(f"Focus {focus!r} selected no corpus inputs")
    return files


def summarize_seed_context(project: Path) -> dict[str, Any]:
    names = sorted(p.name for p in (project / "fuzz" / "corpus").iterdir() if p.is_file())
    by_focus = {focus: sum(FOCUS_RULES[focus](name) for name in names) for focus in FOCI}
    manifest = project / "fuzz" / "corpus-manifest.json"
    return {
        "seed_count": len(names),
        "focus_counts": by_focus,
        "manifest_sha256": sha256_file(manifest) if manifest.is_file() else None,
        "driver": "fuzz/myfuzzer.cpp: LLVMFuzzerTestOneInput -> ethernet_input",
        "input_limit_bytes": 4096,
        "network_io": "disabled; the driver uses an in-memory netif and discards output",
    }


def parse_fuzzer_log(log_path: Path, requested_runs: int) -> dict[str, Any]:
    text = read_text(log_path, 300_000)
    done = re.findall(r"#\d+\s+DONE\s+cov:\s*(\d+)\s+ft:\s*(\d+).*?rss:\s*(\d+)Mb", text)
    stats_runs = re.findall(r"stat::number_of_executed_units:\s*(\d+)", text)
    stats_new = re.findall(r"stat::new_units_added:\s*(\d+)", text)
    stats_rss = re.findall(r"stat::peak_rss_mb:\s*(\d+)", text)
    done_seconds = re.findall(r"Done\s+(\d+)\s+runs\s+in\s+(\d+)\s+second\(s\)", text)
    if done:
        cov, features, rss = map(int, done[-1])
    else:
        cov = features = rss = None
    return {
        "runs_requested": requested_runs,
        "runs_executed": int(stats_runs[-1]) if stats_runs else (int(done_seconds[-1][0]) if done_seconds else None),
        "libfuzzer_cov": cov,
        "libfuzzer_ft": features,
        "peak_rss_mb": int(stats_rss[-1]) if stats_rss else rss,
        "new_units_added": int(stats_new[-1]) if stats_new else None,
        "asan_report": "AddressSanitizer:" in text,
        "ubsan_report": "runtime error:" in text,
        "log_tail": text[-5000:],
    }


def parse_coverage_report(text: str) -> dict[str, Any]:
    for line in text.splitlines():
        if line.startswith("TOTAL"):
            # LLVM's report order is Regions, Functions, Lines, Branches.
            # Coverage grading uses source lines, so use the third metric group.
            fields = line.split()
            if len(fields) >= 10:
                total, missed = int(fields[7]), int(fields[8])
                reported_percent = float(fields[9].rstrip("%"))
                covered = total - missed
                computed_percent = round(covered * 100.0 / total, 2) if total else 0.0
                if abs(reported_percent - computed_percent) > 0.02:
                    raise ValueError("llvm-cov reported line percentage is inconsistent with its line totals")
                return {
                    "total_lines": total,
                    "missed_lines": missed,
                    "covered_lines": covered,
                    "line_percent": reported_percent,
                    "total_row": line.strip(),
                }
    raise ValueError("llvm-cov report did not contain a parseable TOTAL line")


def get_coverage(
    binary: Path, profiles: list[Path], project: Path, output_dir: Path,
    profdata_tool: str, cov_tool: str,
) -> dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    merged = output_dir / "merged.profdata"
    code, _ = run_logged(
        [profdata_tool, "merge", "-sparse", *[str(p) for p in profiles], "-o", str(merged)],
        cwd=project, log_path=output_dir / "llvm-profdata.log",
    )
    if code != 0:
        raise RuntimeError(f"llvm-profdata merge failed; see {output_dir / 'llvm-profdata.log'}")
    results: dict[str, Any] = {}
    for scope, manifest_name in (("targets", "coverage-files.txt"), ("core", "coverage-core-files.txt")):
        manifest = project / "fuzz" / manifest_name
        sources = [project / line.strip() for line in manifest.read_text(encoding="utf-8").splitlines() if line.strip()]
        if not sources or any(not source.is_file() for source in sources):
            raise RuntimeError(f"Coverage manifest {manifest} is empty or references missing sources")
        command = [
            cov_tool, "report", str(binary), f"-instr-profile={merged}",
            f"-compilation-dir={project}", *[str(p) for p in sources],
        ]
        code, _ = run_logged(command, cwd=project, log_path=output_dir / f"{scope}-coverage.log")
        if code != 0:
            raise RuntimeError(f"llvm-cov report failed for {scope}; see {output_dir / f'{scope}-coverage.log'}")
        results[scope] = parse_coverage_report(read_text(output_dir / f"{scope}-coverage.log", 200_000))
        (output_dir / f"{scope}-coverage.txt").write_text(
            read_text(output_dir / f"{scope}-coverage.log", 200_000), encoding="utf-8"
        )
    return results


def rule_plan(round_index: int, observations: list[dict[str, Any]]) -> dict[str, str]:
    """Deterministic offline adaptive policy; useful as a no-network ablation."""
    if not observations:
        return {"focus": "all", "rationale": "开始阶段先用完整确定性语料建立广覆盖基线。"}
    last = observations[-1]
    coverage = last.get("coverage_after", {})
    prior = observations[-2].get("coverage_after", {}) if len(observations) > 1 else {}
    covered_delta = coverage.get("core", {}).get("covered_lines", 0) - prior.get("core", {}).get("covered_lines", 0)
    recent_foci = [row.get("focus") for row in observations[-3:]]
    candidates = [focus for focus in FOCI[1:] if focus not in recent_foci]
    if not candidates:
        candidates = list(FOCI[1:])
    # A small last-round gain triggers boundary-focused testing; otherwise rotate
    # protocol areas to avoid repeatedly spending budget on one seed family.
    if covered_delta <= 2 and "boundary" not in recent_foci:
        chosen = "boundary"
        reason = f"上一轮核心行覆盖只增加 {covered_delta} 行，改测截断、选项和分片边界帧。"
    else:
        chosen = candidates[0]
        reason = f"上一轮核心行覆盖增加 {covered_delta} 行，选择尚未覆盖的协议语料组 {chosen}。"
    return {"focus": chosen, "rationale": reason}


def extract_json_object(text: str) -> dict[str, Any]:
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = re.sub(r"^```(?:json)?\s*|\s*```$", "", stripped, flags=re.I | re.S)
    start, end = stripped.find("{"), stripped.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("Planner response does not contain a JSON object")
    value = json.loads(stripped[start : end + 1])
    if not isinstance(value, dict):
        raise ValueError("Planner JSON must be an object")
    return value


def validate_plan_object(parsed: dict[str, Any]) -> dict[str, str]:
    if set(parsed) - {"focus", "rationale"}:
        raise ValueError("Planner JSON may contain only focus and rationale")
    focus, rationale = parsed.get("focus"), parsed.get("rationale")
    if focus not in FOCI:
        raise ValueError(f"Planner returned disallowed focus {focus!r}; allowed: {FOCI}")
    if not isinstance(rationale, str) or not rationale.strip() or len(rationale) > 500:
        raise ValueError("Planner rationale must be a non-empty string of at most 500 characters")
    return {"focus": focus, "rationale": rationale.strip()}


def llm_plan(
    *, round_index: int, rounds: int, observations: list[dict[str, Any]],
    context: dict[str, Any], endpoint: str, api_key: str, model: str,
    prompt_path: Path, timeout_seconds: int, diagnostics_dir: Path,
) -> tuple[dict[str, str], dict[str, Any]]:
    system_prompt = prompt_path.read_text(encoding="utf-8")
    user_payload = {
        "round_index": round_index + 1,
        "rounds_total": rounds,
        "remaining_rounds_after_this": rounds - round_index - 1,
        "allowed_foci": list(FOCI),
        "project_context": context,
        "previous_observations": [
            {
                "round": row["round"], "focus": row["focus"],
                "coverage_after": row.get("coverage_after"),
                "coverage_delta": row.get("coverage_delta"),
                "fuzzer": {k: row.get("fuzzer", {}).get(k) for k in (
                    "runs_executed", "libfuzzer_cov", "libfuzzer_ft", "asan_report", "ubsan_report"
                )},
            }
            for row in observations
        ],
    }
    user_prompt = json.dumps(user_payload, ensure_ascii=False, sort_keys=True)
    response_format = {
        "type": "json_schema",
        "json_schema": {
            "name": "lwip_fuzz_plan",
            "strict": True,
            "schema": {
                "type": "object",
                "properties": {
                    "focus": {"type": "string", "enum": list(FOCI)},
                    "rationale": {"type": "string", "minLength": 1, "maxLength": 500},
                },
                "required": ["focus", "rationale"],
                "additionalProperties": False,
            },
        },
    }
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]
    request_payload = {
        "model": model,
        "temperature": 0,
        "reasoning_effort": "none",
        "max_tokens": 512,
        "response_format": response_format,
        "messages": messages,
    }
    prompt_sha256 = hashlib.sha256((system_prompt + "\n" + user_prompt).encode("utf-8")).hexdigest()
    request_data = json.dumps(request_payload, ensure_ascii=False).encode("utf-8")
    write_json(diagnostics_dir / f"planner-request-round-{round_index + 1:02d}.json", {
        "round": round_index + 1,
        "model": model,
        "endpoint": endpoint,
        "request_timeout_seconds": timeout_seconds,
        "reasoning_effort": request_payload["reasoning_effort"],
        "response_format": response_format,
        "prompt_sha256": prompt_sha256,
        "messages": messages,
    })
    request = urllib.request.Request(
        endpoint.rstrip("/") + "/chat/completions", data=request_data,
        headers={
            "Content-Type": "application/json",
            **({"Authorization": f"Bearer {api_key}"} if api_key else {}),
        }, method="POST",
    )
    start = time.monotonic()
    try:
        with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
            response_data = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"LLM planner request failed: {exc}") from exc
    elapsed = time.monotonic() - start
    try:
        content = response_data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise RuntimeError("OpenAI-compatible response is missing choices[0].message.content") from exc
    raw_content = str(content)
    try:
        parsed = extract_json_object(raw_content)
        plan = validate_plan_object(parsed)
    except ValueError as exc:
        diagnostic_path = diagnostics_dir / f"planner-invalid-response-round-{round_index + 1:02d}.json"
        choices = response_data.get("choices")
        finish_reason = (
            choices[0].get("finish_reason")
            if isinstance(choices, list) and choices and isinstance(choices[0], dict)
            else None
        )
        write_json(diagnostic_path, {
            "round": round_index + 1,
            "model": model,
            "endpoint": endpoint,
            "request_timeout_seconds": timeout_seconds,
            "prompt_sha256": prompt_sha256,
            "response_sha256": hashlib.sha256(raw_content.encode("utf-8")).hexdigest(),
            "finish_reason": finish_reason,
            "usage": response_data.get("usage"),
            "error": str(exc),
            "content": raw_content[:12000],
            "content_truncated": len(raw_content) > 12000,
        })
        raise RuntimeError(f"Planner response could not be validated; see {diagnostic_path}") from exc
    return plan, {
        "provider_endpoint": endpoint,
        "model": model,
        "request_timeout_seconds": timeout_seconds,
        "latency_seconds": round(elapsed, 3),
        "prompt_sha256": prompt_sha256,
        "response_sha256": hashlib.sha256(raw_content.encode("utf-8")).hexdigest(),
        "usage": response_data.get("usage"),
        "raw_response": raw_content,
    }


def protocol_context(project: Path) -> dict[str, Any]:
    readme = read_text(project / "README.md", 5000)
    driver = read_text(project / "fuzz" / "myfuzzer.cpp", 5000)
    return {
        **summarize_seed_context(project),
        "project_readme_excerpt": readme,
        "driver_excerpt": driver,
        "target_sources": [
            line.strip() for line in (project / "fuzz" / "coverage-files.txt").read_text(encoding="utf-8").splitlines()
            if line.strip()
        ],
    }


def validate_project(project: Path) -> None:
    required = (
        project / "fuzz" / "CMakeLists.txt",
        project / "fuzz" / "myfuzzer.cpp",
        project / "fuzz" / "make_corpus.py",
        project / "fuzz" / "corpus",
        project / "third_party_lwip" / "src" / "netif" / "ethernet.c",
    )
    missing = [str(path) for path in required if not path.exists()]
    if missing:
        raise FileNotFoundError("Incomplete target project; missing: " + ", ".join(missing))
    if os.name != "posix":
        raise RuntimeError("Run this experiment in Linux or WSL2. The supplied build is Clang/LLVM based.")


def compiler_identity(compiler: str) -> str:
    path = shutil.which(compiler) or compiler
    result = subprocess.run([path, "--version"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False)
    return result.stdout.decode("utf-8", "replace").splitlines()[0] if result.stdout else path


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def safe_write_csv(path: Path, row: dict[str, Any]) -> None:
    with path.open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(row.keys()))
        writer.writeheader()
        writer.writerow({k: json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v for k, v in row.items()})


def run_experiment(args: argparse.Namespace) -> int:
    project = args.project_dir.resolve()
    out = args.out_dir.resolve()
    validate_project(project)
    if out.exists():
        raise FileExistsError(f"Output directory already exists; choose a fresh path: {out}")
    if out == project or project in out.parents:
        raise ValueError("Experiment output must not be placed inside the target project")
    if args.runs_total <= 0 or args.rounds <= 0 or args.runs_total % args.rounds:
        raise ValueError("runs-total must be a positive multiple of rounds")
    if args.replicate < 1:
        raise ValueError("replicate must be >= 1")
    if args.llm_timeout <= 0:
        raise ValueError("llm-timeout must be positive")
    if args.mode == "baseline" and args.planner == "openai-compatible":
        raise ValueError("Baseline mode uses its fixed schedule and does not call an LLM")
    out.mkdir(parents=True, exist_ok=False)
    trace_path = out / "agent-trace.jsonl"
    context = protocol_context(project)
    input_hashes = {path.name: sha256_file(path) for path in sorted((project / "fuzz" / "corpus").iterdir()) if path.is_file()}
    write_json(out / "initial-context.json", context)
    write_json(out / "initial-corpus-sha256.json", input_hashes)
    (project / "fuzz" / "make_corpus.py")
    check_code, check_seconds = run_logged(
        [sys.executable, "fuzz/make_corpus.py", "--check"], cwd=project,
        log_path=out / "corpus-check.log", timeout=60,
    )
    if check_code != 0:
        raise RuntimeError(f"Deterministic corpus check failed; see {out / 'corpus-check.log'}")

    cc = os.environ.get("CC", "clang-18")
    cxx = os.environ.get("CXX", "clang++-18")
    build_root = args.build_dir.resolve() if args.build_dir else out / "build"
    if build_root == project or project in build_root.parents:
        raise ValueError("Build output must be placed outside the target project")
    build_root.parent.mkdir(parents=True, exist_ok=True)
    build_log = out / "build.log"
    cmake_cmd = [
        "cmake", "-S", str(project / "fuzz"), "-B", str(build_root), "-G", "Ninja",
        f"-DCMAKE_C_COMPILER={cc}", f"-DCMAKE_CXX_COMPILER={cxx}",
        "-DCMAKE_BUILD_TYPE=RelWithDebInfo", "-DCMAKE_EXPORT_COMPILE_COMMANDS=ON",
    ]
    code, cmake_seconds = run_logged(cmake_cmd, cwd=project, log_path=out / "configure.log", timeout=180)
    if code != 0:
        raise RuntimeError(f"CMake configure failed; see {build_log}")
    code, build_seconds = run_logged(
        ["cmake", "--build", str(build_root), "--target", "myfuzzer", "--parallel", str(args.jobs)],
        cwd=project, log_path=build_log, timeout=600,
    )
    if code != 0:
        raise RuntimeError(f"Fuzzer build failed; see {build_log}")
    binary = build_root.parent / "bin" / "third_party_lwip-fuzz"
    if not binary.is_file():
        raise FileNotFoundError(f"Expected fuzzer binary was not produced: {binary}")
    profdata_tool = os.environ.get("LLVM_PROFDATA", "llvm-profdata-18" if shutil.which("llvm-profdata-18") else "llvm-profdata")
    cov_tool = os.environ.get("LLVM_COV", "llvm-cov-18" if shutil.which("llvm-cov-18") else "llvm-cov")
    seed_value = args.seed + args.replicate - 1
    budget = args.runs_total // args.rounds
    observations: list[dict[str, Any]] = []
    profiles: list[Path] = []
    started = time.monotonic()
    run_env = os.environ.copy()
    run_env["ASAN_OPTIONS"] = run_env.get("ASAN_OPTIONS", "abort_on_error=1:symbolize=1")
    prompt_path = args.prompt.resolve()

    for round_index in range(args.rounds):
        planner_meta: dict[str, Any] = {"planner": args.planner}
        if args.mode == "baseline":
            schedule = tuple(FIXED_BASELINE[i % len(FIXED_BASELINE)] for i in range(args.rounds))
            plan = {"focus": schedule[round_index], "rationale": "预注册固定顺序基线；每组按预设轮次执行。"}
            planner_meta["planner"] = "fixed-schedule"
        elif args.planner == "rule":
            plan = rule_plan(round_index, observations)
            planner_meta["planner"] = "adaptive-rule"
        else:
            endpoint = os.environ.get("OPENAI_BASE_URL", "").strip()
            model = args.model or os.environ.get("OPENAI_MODEL", "").strip()
            api_key = os.environ.get("OPENAI_API_KEY", "")
            if not endpoint or not model:
                raise RuntimeError("Set OPENAI_BASE_URL and OPENAI_MODEL for --planner openai-compatible")
            plan, planner_meta = llm_plan(
                round_index=round_index, rounds=args.rounds, observations=observations,
                context=context, endpoint=endpoint, api_key=api_key, model=model,
                prompt_path=prompt_path, timeout_seconds=args.llm_timeout, diagnostics_dir=out,
            )
            write_json(out / f"planner-response-round-{round_index + 1:02d}.json", {
                "model": planner_meta["model"],
                "response_sha256": planner_meta["response_sha256"],
                "content": planner_meta.pop("raw_response"),
                "validated_plan": plan,
                "usage": planner_meta.get("usage"),
                "latency_seconds": planner_meta.get("latency_seconds"),
                "request_timeout_seconds": planner_meta.get("request_timeout_seconds"),
            })
            planner_meta["planner"] = "openai-compatible"

        focus = plan["focus"]
        source_files = safe_focus_files(project, focus)
        round_dir = out / f"round-{round_index + 1:02d}"
        corpus_dir = round_dir / "corpus"
        artifacts_dir = round_dir / "artifacts"
        corpus_dir.mkdir(parents=True)
        artifacts_dir.mkdir()
        for source in source_files:
            shutil.copy2(source, corpus_dir / source.name)
        shutil.copy2(project / "fuzz" / "target.dict", round_dir / "target.dict")
        profile = round_dir / "fuzz.profraw"
        profiles.append(profile)
        fuzzer_env = run_env.copy()
        fuzzer_env["LLVM_PROFILE_FILE"] = str(profile)
        command = [
            str(binary), f"-runs={budget}", f"-seed={seed_value * 100 + round_index}",
            "-max_len=4096", "-timeout=10", "-rss_limit_mb=1024", "-print_final_stats=1",
            "-artifact_prefix=artifacts/", "-dict=target.dict", "corpus",
        ]
        command_code, elapsed = run_logged(
            command, cwd=round_dir, log_path=round_dir / "fuzz.log", env=fuzzer_env,
            timeout=args.round_timeout,
        )
        fuzzer = parse_fuzzer_log(round_dir / "fuzz.log", budget)
        fuzzer.update({"exit_code": command_code, "wall_seconds": round(elapsed, 3)})
        coverage_after: dict[str, Any] | None = None
        coverage_delta: dict[str, int] | None = None
        if any(p.is_file() and p.stat().st_size > 0 for p in profiles):
            available = [p for p in profiles if p.is_file() and p.stat().st_size > 0]
            coverage_after = get_coverage(
                binary, available, project, round_dir / "coverage", profdata_tool, cov_tool,
            )
            if observations:
                coverage_delta = {
                    scope: coverage_after[scope]["covered_lines"] - observations[-1]["coverage_after"][scope]["covered_lines"]
                    for scope in ("targets", "core")
                }
            else:
                coverage_delta = {scope: coverage_after[scope]["covered_lines"] for scope in ("targets", "core")}
        observation = {
            "round": round_index + 1,
            "focus": focus,
            "rationale": plan["rationale"],
            "planner": planner_meta,
            "selected_seed_count": len(source_files),
            "selected_seed_names": [p.name for p in source_files],
            "selected_seed_sha256": {p.name: sha256_file(p) for p in source_files},
            "command": command,
            "fuzzer": fuzzer,
            "coverage_after": coverage_after,
            "coverage_delta": coverage_delta,
            "timestamp_utc": utc_now(),
        }
        observations.append(observation)
        with trace_path.open("a", encoding="utf-8") as trace:
            trace.write(json.dumps({"event": "round_result", **observation}, ensure_ascii=False) + "\n")
        print(
            f"round {round_index + 1}/{args.rounds}: focus={focus}, seeds={len(source_files)}, "
            f"runs={fuzzer.get('runs_executed')}, target_lines="
            f"{(coverage_after or {}).get('targets', {}).get('covered_lines', 'n/a')}, "
            f"core_lines={(coverage_after or {}).get('core', {}).get('covered_lines', 'n/a')}, exit={command_code}",
            flush=True,
        )
        if command_code != 0 or fuzzer["asan_report"] or fuzzer["ubsan_report"]:
            observation["termination_reason"] = "sanitizer_or_process_failure"
            break

    total_elapsed = time.monotonic() - started
    completed_runs = sum(row["fuzzer"].get("runs_executed") or 0 for row in observations)
    last_coverage = observations[-1].get("coverage_after") if observations else None
    crash_count = sum(1 for row in observations if row["fuzzer"]["asan_report"] or row["fuzzer"]["ubsan_report"])
    summary = {
        "schema_version": 1,
        "created_at_utc": utc_now(),
        "mode": args.mode,
        "planner": "fixed-schedule" if args.mode == "baseline" else args.planner,
        "model": (args.model or os.environ.get("OPENAI_MODEL")) if args.planner == "openai-compatible" else None,
        "replicate": args.replicate,
        "seed": seed_value,
        "project_dir": str(project),
        "project_fingerprint_sha256": tree_fingerprint(project),
        "corpus_check_seconds": round(check_seconds, 3),
        "compiler_c": compiler_identity(cc),
        "compiler_cxx": compiler_identity(cxx),
        "llvm_profdata": profdata_tool,
        "llvm_cov": cov_tool,
        "runs_requested": args.runs_total,
        "runs_completed": completed_runs,
        "rounds_requested": args.rounds,
        "rounds_completed": len(observations),
        "planned_runs_per_round": budget,
        "max_input_length_bytes": 4096,
        "input_timeout_seconds": 10,
        "process_timeout_seconds_per_round": args.round_timeout,
        "libfuzzer_memory_limit_mb": 1024,
        "run_wall_seconds": round(total_elapsed, 3),
        "build_seconds": round(cmake_seconds + build_seconds, 3),
        "crash_count": crash_count,
        "unexpected_exit": any(row["fuzzer"]["exit_code"] != 0 for row in observations),
        "final_coverage": last_coverage,
        "final_coverage_delta": observations[-1].get("coverage_delta") if observations else None,
        "focus_sequence": [row["focus"] for row in observations],
        "llm_call_count": sum(1 for row in observations if row["planner"].get("planner") == "openai-compatible"),
        "llm_latency_seconds": round(sum(row["planner"].get("latency_seconds", 0) for row in observations), 3),
        "observations": observations,
        "termination_reason": observations[-1].get("termination_reason", "budget_exhausted") if observations else "no_rounds_completed",
        "artifacts": {
            "trace": "agent-trace.jsonl", "configure_log": "configure.log", "build_log": "build.log",
            "corpus_check_log": "corpus-check.log", "round_logs": [f"round-{i+1:02d}/fuzz.log" for i in range(len(observations))],
        },
    }
    write_json(out / "summary.json", summary)
    flat = {
        k: summary[k] for k in (
            "mode", "planner", "model", "replicate", "seed", "runs_requested", "runs_completed",
            "rounds_completed", "run_wall_seconds", "crash_count", "unexpected_exit", "focus_sequence",
        )
    }
    if last_coverage:
        for scope in ("targets", "core"):
            flat[f"{scope}_lines_covered"] = last_coverage[scope]["covered_lines"]
            flat[f"{scope}_lines_total"] = last_coverage[scope]["total_lines"]
            flat[f"{scope}_line_percent"] = last_coverage[scope]["line_percent"]
    if observations:
        flat["last_round_libfuzzer_cov"] = observations[-1]["fuzzer"].get("libfuzzer_cov")
        flat["last_round_libfuzzer_ft"] = observations[-1]["fuzzer"].get("libfuzzer_ft")
        flat["peak_rss_mb"] = max((row["fuzzer"].get("peak_rss_mb") or 0) for row in observations)
    safe_write_csv(out / "summary.csv", flat)
    print(f"Summary: {out / 'summary.json'}")
    return 0 if not summary["unexpected_exit"] and completed_runs == args.runs_total else 1


def make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-dir", type=Path, default=DEFAULT_PROJECT)
    parser.add_argument("--out-dir", type=Path, required=True, help="Must be a fresh directory outside the target tree")
    parser.add_argument("--mode", choices=("baseline", "agent"), required=True)
    parser.add_argument("--planner", choices=("openai-compatible", "rule"), default="openai-compatible")
    parser.add_argument("--model", help="Overrides OPENAI_MODEL; no API key is written to logs")
    parser.add_argument("--prompt", type=Path, default=AGENT_DIR / "prompts" / "planner_system.md")
    parser.add_argument("--runs-total", type=int, default=20_000)
    parser.add_argument("--rounds", type=int, default=5)
    parser.add_argument("--seed", type=int, default=17)
    parser.add_argument("--replicate", type=int, default=1)
    parser.add_argument("--round-timeout", type=int, default=180)
    parser.add_argument(
        "--llm-timeout", type=int, default=600,
        help="Maximum seconds to wait for one OpenAI-compatible planner response",
    )
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--build-dir", type=Path, help="Optional reusable build dir outside the target tree")
    return parser


def main() -> int:
    args = make_parser().parse_args()
    try:
        return run_experiment(args)
    except Exception as exc:  # Keep a clean CLI error; detailed failures remain in the run logs.
        try:
            out = args.out_dir.resolve()
            if out.is_dir():
                write_json(out / "failure.json", {
                    "created_at_utc": utc_now(),
                    "error_type": type(exc).__name__,
                    "error": str(exc),
                })
        except OSError:
            pass
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
