#!/usr/bin/env python3
"""Aggregate completed paired baseline/agent trials without significance claims."""
from __future__ import annotations

import csv
import json
import statistics
import sys
from pathlib import Path
from typing import Any


def load_runs(root: Path) -> list[dict[str, Any]]:
    rows = []
    for path in sorted(root.glob("*/summary.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        data["summary_path"] = str(path.relative_to(root))
        rows.append(data)
    return rows


def metric(row: dict[str, Any], scope: str, field: str) -> float:
    return float((row.get("final_coverage") or {}).get(scope, {}).get(field, 0))


def average(values: list[float]) -> str:
    if not values:
        return "n/a"
    mean = statistics.mean(values)
    sd = statistics.stdev(values) if len(values) > 1 else 0.0
    return f"{mean:.2f} ± {sd:.2f}"


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: analyze_results.py STUDY_DIRECTORY", file=sys.stderr)
        return 2
    root = Path(sys.argv[1]).resolve()
    rows = load_runs(root)
    complete = [
        r for r in rows
        if r.get("termination_reason") == "budget_exhausted"
        and r.get("runs_completed") == r.get("runs_requested")
    ]
    all_conditions = {mode: [r for r in rows if r.get("mode") == mode] for mode in ("baseline", "agent")}
    conditions = {mode: [r for r in complete if r.get("mode") == mode] for mode in ("baseline", "agent")}
    if not rows:
        print("No summary.json files found; failed-run failure.json files were left untouched.", file=sys.stderr)
        return 1
    result_rows = []
    for mode in ("baseline", "agent"):
        for row in sorted(all_conditions[mode], key=lambda r: r.get("replicate", 0)):
            result_rows.append({
                "condition": mode,
                "replicate": row.get("replicate"),
                "seed": row.get("seed"),
                "status": "complete" if row in complete else row.get("termination_reason", "incomplete"),
                "runs": row.get("runs_completed"),
                "rounds": row.get("rounds_completed"),
                "focus_sequence": ",".join(row.get("focus_sequence", [])),
                "target_lines_covered": metric(row, "targets", "covered_lines"),
                "target_lines_total": metric(row, "targets", "total_lines"),
                "target_line_percent": metric(row, "targets", "line_percent"),
                "core_lines_covered": metric(row, "core", "covered_lines"),
                "core_lines_total": metric(row, "core", "total_lines"),
                "core_line_percent": metric(row, "core", "line_percent"),
                "last_round_cov": (row.get("observations") or [{}])[-1].get("fuzzer", {}).get("libfuzzer_cov"),
                "last_round_ft": (row.get("observations") or [{}])[-1].get("fuzzer", {}).get("libfuzzer_ft"),
                "peak_rss_mb": max(((o.get("fuzzer", {}).get("peak_rss_mb") or 0) for o in row.get("observations", [])), default=0),
                "llm_calls": row.get("llm_call_count", 0),
                "llm_latency_seconds": row.get("llm_latency_seconds", 0),
                "sanitizer_error": row.get("crash_count", 0) > 0,
                "summary_path": row["summary_path"],
            })
    with (root / "paired-results.csv").open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(result_rows[0]))
        writer.writeheader()
        writer.writerows(result_rows)

    lines = [
        "# Agent 与固定计划基线对照",
        "",
        f"研究目录：`{root}`",
        f"已记录试验：基线 n={len(all_conditions['baseline'])}，Agent n={len(all_conditions['agent'])}；"
        f"达到完整预算的试验：基线 n={len(conditions['baseline'])}，Agent n={len(conditions['agent'])}。",
        "指标报告均值 ± 样本标准差；样本量较小，只作描述性比较，不作统计显著性结论。",
        "",
        "| 指标 | 固定计划基线 | Agent |",
        "|---|---:|---:|",
    ]
    for label, getter in (
        ("目标文件覆盖行数", lambda r: float(r["target_lines_covered"])),
        ("目标文件行覆盖率（%）", lambda r: float(r["target_line_percent"])),
        ("核心文件覆盖行数", lambda r: float(r["core_lines_covered"])),
        ("核心文件行覆盖率（%）", lambda r: float(r["core_line_percent"])),
        ("每次试验峰值 RSS（MB）", lambda r: float(r["peak_rss_mb"])),
    ):
        left = [getter(r) for r in result_rows if r["condition"] == "baseline" and r["status"] == "complete"]
        right = [getter(r) for r in result_rows if r["condition"] == "agent" and r["status"] == "complete"]
        lines.append(f"| {label} | {average(left)} | {average(right)} |")
    paired = []
    for baseline in conditions["baseline"]:
        match = next((r for r in conditions["agent"] if r.get("replicate") == baseline.get("replicate")), None)
        if match:
            paired.append(metric(match, "core", "covered_lines") - metric(baseline, "core", "covered_lines"))
    lines += [
        "",
        f"按相同随机种子配对的核心覆盖行数差（Agent - 基线）：{average(paired)} 行。",
        "",
        "## 原始试验",
        "",
        "| 条件 | 重复 | 状态 | 执行次数 | 随机种子 | 目标覆盖行数 | 目标覆盖率 | 核心覆盖行数 | 核心覆盖率 | Sanitizer | focus 顺序 |",
        "|---|---:|---|---:|---:|---:|---:|---:|---:|---|---|",
    ]
    for row in sorted(result_rows, key=lambda r: (r["replicate"], r["condition"])):
        lines.append(
            f"| {row['condition']} | {row['replicate']} | {row['status']} | {row['runs']} | {row['seed']} "
            f"| {row['target_lines_covered']:.0f}/{row['target_lines_total']:.0f} | {row['target_line_percent']:.2f}% "
            f"| {row['core_lines_covered']:.0f}/{row['core_lines_total']:.0f} | {row['core_line_percent']:.2f}% "
            f"| {'yes' if row['sanitizer_error'] else 'no'} | {row['focus_sequence']} |"
        )
    lines += [
        "",
        "各单次运行的命令、模型请求/响应、语料哈希、日志和 coverage profile 保存在相应的 baseline-repN 或 agent-repN 目录中。",
        "",
    ]
    (root / "analysis.md").write_text("\n".join(lines), encoding="utf-8")
    print(root / "analysis.md")
    return 0 if all(len(conditions[mode]) >= 3 for mode in conditions) else 1


if __name__ == "__main__":
    raise SystemExit(main())
