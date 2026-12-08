# 源码行覆盖证据

## 运行信息

- 运行标识：`20261203T155435Z`（UTC）
- 配置：36 个确定性 Ethernet 种子；Clang 18；120 秒 LibFuzzer 运行
- 开始：`2026-12-03T15:54:42Z`
- 结束：`2026-12-03T15:56:43Z`
- Fuzzer 退出码：`0`
- 原始 profile：`fuzz/coverage-20261203T155435Z/fuzz.profraw`（66,624 字节）

## 结果

`targets-coverage.txt` 的 `TOTAL` 行报告 3,932 行，未覆盖 1,809 行，因此已覆盖 **2,123 行**，行覆盖率 **53.99%**。课程加分起点为严格超过 2,000 行；本次预跑超过起点 123 行。覆盖率基于 `fuzz/coverage-files.txt` 列出的接收路径目标源文件。

对应 fuzz 运行目录保留构建日志、语料快照、`fuzz.log`、profile、开始/结束时间和退出码；本目录保留合并后的报告、JSON 摘要及逐行 HTML。

## 重复运行

```bash
run="fuzz/coverage-$(date -u +%Y%m%dT%H%M%SZ)"
bash ./config_fuzzing.sh --seconds 120 "$run"
bash ./report_coverage.sh "$run"
```

本结果证明当前配置达到行数起点，不替代最终 6 小时稳定性运行的覆盖率与退出证据。
