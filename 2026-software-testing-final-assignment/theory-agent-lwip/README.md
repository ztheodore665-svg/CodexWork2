# 《软件测试》理论课期末论文：测试 Agent

选题一，学生曾国财（24336008），被测目标为 `fuzz-third_party_lwip` 的 lwIP 2.2.1 Ethernet 接收路径。

## 当前状态

- Agent、固定计划基线、结果分析脚本、36 个种子对应的被测源码包和历史证据已整理。
- WSL 已通过 mirrored 网络访问 Ollama。前两次 Agent smoke 分别遇到请求超时和非 JSON 响应；加入 JSON Schema 约束与推理控制后，2026-12-12 的 100 次 smoke 已通过：`qwen3:8b` 完成 1 次规划，选择 `control`，执行 100 次，退出码 0。摘要位于 `results/agent-smoke-20261212T052602Z/summary.json`。该结果验证集成链路，不代表 Agent 相对基线的提升。
- 正式 3 组配对对照已完成：固定计划与 LLM Agent 各 3 次、每次 20,000 次输入，六次运行均为退出码 0。目标行覆盖率为 49.54% ± 0.64% 对 33.59% ± 2.68%，核心行覆盖率为 41.45% ± 0.28% 对 30.01% ± 2.48%；Agent 的 15 轮全部选中 control。结果不支持当前 Agent 提升覆盖的假设，报告已按负结果更新，不作统计显著性结论。
- 完整试验数据目前位于 WSL：`$HOME/lwip-theory-agent-20261210-074436/results/theory-agent-study-20261212T235231Z`。正式提交前，将该目录复制到本项目的 `results/`，保留逐轮模型请求/响应、日志、语料哈希和 coverage profile。
- Agent 源码归档：[CodexWork2 中的理论作业目录](https://github.com/ztheodore665-svg/CodexWork2/tree/workspace/2026-software-testing-final-assignment/2026-software-testing-final-assignment/theory-agent-lwip)。

## WSL 环境和被测项目

在 WSL Ubuntu 中进入本目录并解压随包源码：

```bash
cd '/mnt/d/大三作业/软件测试/理论大作业/测试Agent-lwIP'
mkdir -p target
unzip -oq target/fuzz-third_party_lwip-source.zip -d target
sudo apt update
sudo apt install -y build-essential clang-18 llvm-18 libclang-rt-18-dev cmake ninja-build python3
export CC=clang-18
export CXX=clang++-18
export LLVM_PROFDATA=llvm-profdata-18
export LLVM_COV=llvm-cov-18
export PATH="/usr/lib/llvm-18/bin:$PATH"
export PROJECT_DIR="$PWD/target/fuzz-third_party_lwip"
python3 -m unittest discover -s agent/tests -p 'test_*.py' -v
```

`unzip -t target/fuzz-third_party_lwip-source.zip` 可先检查源码包完整性。目标在内存中解析 Ethernet 帧，不访问物理网络接口。

## 接入本地 Ollama

Windows Ollama 需保持运行。该环境已验证 WSL mirrored 模式可通过 localhost 访问：

```bash
wslinfo --networking-mode
curl -fsS http://localhost:11434/api/tags
export OPENAI_BASE_URL=http://localhost:11434/v1
export OPENAI_MODEL=qwen3:8b
export OPENAI_API_KEY=ollama
```

`/api/tags` 应列出 `qwen3:8b`。本地 Ollama 忽略占位 API key；不要把真实密钥写进轨迹、报告或提交包。如果网络模式不是 `mirrored` 或 curl 失败，先恢复 WSL 到 Windows Ollama 的连接，再运行 Agent。

## 先做 100 次 smoke

```bash
SMOKE="$PWD/results/agent-smoke-$(date -u +%Y%m%dT%H%M%SZ)"
python3 agent/run_agent.py \
  --project-dir "$PROJECT_DIR" \
  --out-dir "$SMOKE" \
  --mode agent \
  --planner openai-compatible \
  --runs-total 100 \
  --rounds 1 \
  --llm-timeout 600 \
  --seed 17
```

Smoke 通过条件是 `$SMOKE/summary.json` 显示模型为 `qwen3:8b`、`llm_call_count=1`、`runs_completed=100` 且 `termination_reason=budget_exhausted`。本项目于 2026-12-12 达到该条件；运行摘要同时记录 `focus=control`、11 个种子、`target_lines=1009`、`core_lines=2437` 和退出码 0。若以后重跑时没有 `summary.json`，先运行 `cat "$SMOKE/failure.json"` 查看错误；如果错误指向无效响应，再检查 `$SMOKE/planner-invalid-response-round-01.json` 中模型返回的内容。

## 正式配对试验

```bash
STUDY="$PWD/results/theory-agent-study-$(date -u +%Y%m%dT%H%M%SZ)"
AGENT_BUILD_DIR="$HOME/lwip-theory-agent-build-cache" \
  LLM_TIMEOUT_SECONDS=600 bash agent/run_study.sh "$STUDY"
```

脚本对固定顺序基线和 LLM Agent 各运行 3 次，配对种子为 17、18、19；每次 20,000 个输入、5 轮、每轮 4,000 个输入。LLM 请求默认等待 600 秒，可通过 `LLM_TIMEOUT_SECONDS` 调整。`AGENT_BUILD_DIR` 将编译缓存放到结果目录之外，便于单独归档实验数据。脚本自动输出 `paired-results.csv` 和 `analysis.md`。预计会进行 15 次模型规划调用，并保留每轮请求、响应、日志、覆盖 profile 和命令轨迹。请等待命令完整退出，并检查 `run-status.tsv` 中六次运行都为 0。

本项目的正式结果目录为 `$HOME/lwip-theory-agent-20261210-074436/results/theory-agent-study-20261212T235231Z`。将其归档到 Windows 项目目录的命令如下：

```bash
RESULTS="$HOME/lwip-theory-agent-20261210-074436/results/theory-agent-study-20261212T235231Z"
DEST='/mnt/d/大三作业/软件测试/理论大作业/测试Agent-lwIP/results'
mkdir -p "$DEST"
cp -a "$RESULTS" "$DEST/"
```

历史的 6 小时运行、人工扩充语料对照与两个公开 CVE 回归仅作为背景证据；它们不是本 Agent 的对照结果，也不代表 Agent 新发现了漏洞。

## 完成报告

报告源稿已根据正式运行生成的 `analysis.md` 更新，统计与结论可在 `report/工作报告.md` 第 5.1 节查看。先按上文命令将完整 study 目录从 WSL 复制到项目的 `results/`，保留每次运行的轨迹和日志；再在 Windows PowerShell 中进入本目录并安装报告生成依赖：

```powershell
python -m pip install python-docx reportlab pillow
python report/build_docx.py --final
python report/build_report.py
```

生成 `report/工作报告.docx` 和 `report/工作报告.pdf`。构建脚本会拒绝含有待测占位符的最终版。DOCX 便于编辑，PDF 用于提交前检查。

## 文件说明

- `agent/run_agent.py`：受限规划器和确定性测试执行器。
- `agent/prompts/planner_system.md`：系统提示词。
- `agent/run_study.sh`、`agent/analyze_results.py`：配对实验和汇总。
- `agent/tests/test_agent.py`：Planner 校验、种子选择、结果解析等快速单元测试。
- `agent/workflow.mmd`：Mermaid 流程图源文件。
- `target/fuzz-third_party_lwip-source.zip`：可复现目标源码、驱动、36 个种子、配置与回归样例；不含编译产物和运行缓存。
- `evidence/lab-results/`：早期课程实验原始日志与覆盖率摘要。
- `report/工作报告.md`、`report/工作报告.docx`、`report/工作报告.pdf`：报告源稿和最终渲染文件。

