# 六小时模糊测试证据

## 运行信息

- 运行标识：`6h-20261203T160758Z`（UTC）
- 测试入口：`ethernet_input`，LibFuzzer，Clang 18
- 参数：`--seconds 21600`、随机种子 17、最大输入 4096 字节
- 开始：`2026-12-03T16:08:05Z`
- 结束：`2026-12-03T22:08:06Z`
- 实际运行：21,601 秒（6 小时 1 秒）
- Fuzzer 退出码：`0`

## 运行结果

- 执行 2,561,764,357 次，平均 118,594 exec/s。
- 新增 3,094 个语料单元；峰值 RSS 520 MB。
- `fuzz.log` 未发现 AddressSanitizer 或 runtime error 报告。
- 六小时 profile 合并后，`targets-coverage.txt` 的 `TOTAL` 为 3,932 行、1,796 行未覆盖，已覆盖 **2,136 行（54.32%）**。课程起点为严格超过 2,000 行，本次超过 136 行。

运行元数据、完整 fuzzer 日志、原始 profile 与构建日志保存在 `fuzz/runs/6h-20261203T160758Z/`；最终文本、JSON 和逐行 HTML 覆盖报告保存在本目录。关键日志、profile 与 `TOTAL` 报告的 SHA-256 见 `SHA256SUMS.txt`，从项目根目录运行 `sha256sum -c reports/6h-20261203T160758Z/SHA256SUMS.txt` 可校验。

## 重复运行

```bash
bash ./run_6h.sh
run="$(ls -td fuzz/runs/6h-* | head -n 1)"
bash ./report_coverage.sh "$run"
```

稳定性判定应同时确认实际 elapsed 至少 21,600 秒、`exit-code.txt` 为 0，并且 `fuzz.log` 无 sanitizer 错误。
