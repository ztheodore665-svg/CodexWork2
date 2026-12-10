# lwIP 覆盖反馈测试 Agent

本目录存放选题一的 Agent 实现、实验脚本和报告源码。被测项目在同分支的相邻目录 [fuzz-third_party_lwip](../fuzz-third_party_lwip/README.md)；本地离线成果包另含精简源码 ZIP 和已归档的实验日志。

## 运行

在 WSL2/Ubuntu 安装 Clang 18、LLVM 18、CMake、Ninja 与 Python。进入本目录后：

```bash
export PROJECT_DIR="$(cd ../fuzz-third_party_lwip && pwd)"
export CC=clang-18 CXX=clang++-18
export LLVM_PROFDATA=llvm-profdata-18 LLVM_COV=llvm-cov-18
export PATH="/usr/lib/llvm-18/bin:$PATH"
python3 -m unittest discover -s agent/tests -p 'test_*.py' -v
```

Windows Ollama 需运行 `qwen3:8b`，并让 WSL 通过 localhost 访问服务：

```bash
export OPENAI_BASE_URL=http://localhost:11434/v1
export OPENAI_MODEL=qwen3:8b
export OPENAI_API_KEY=ollama
SMOKE="$PWD/results/agent-smoke-$(date -u +%Y%m%dT%H%M%SZ)"
python3 agent/run_agent.py --project-dir "$PROJECT_DIR" --out-dir "$SMOKE" --mode agent --planner openai-compatible --runs-total 100 --rounds 1 --seed 17
bash agent/run_study.sh "$PWD/results/theory-agent-study"
```

先确认 smoke 的 summary.json 显示一次模型调用和 100 次执行，再启动正式试验。正式试验每个条件运行 3 次、每次 20,000 个输入。完整日志与覆盖结果保存在本地 results 目录，不纳入代码归档。

## 报告状态

报告源稿记录了模型接口 smoke 与既有课程实验，正式的 Agent/基线配对实验尚待运行。请勿把历史 CVE 回归或六小时测试写成 Agent 新发现；正式结果以每次运行的 summary、轨迹和 analysis.md 为准。

完整本地目录另含 `target/fuzz-third_party_lwip-source.zip`、`evidence/lab-results/`、可编辑 DOCX 草稿和 PDF 草稿。
