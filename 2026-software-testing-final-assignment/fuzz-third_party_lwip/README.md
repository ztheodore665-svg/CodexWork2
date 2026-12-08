# lwIP 模糊测试实验包

## 当前已验证的内容

- 课程起始 Driver 在 Windows x86-64 预编译版本上完成了 20,000 次基线和 20,000 次优化对照，随机种子为 17，其他预算参数一致。
- 语料从 10 个以太网帧扩展到 36 个确定性帧，加入 ARP 响应、IPv4 选项和分片、TCP 选项、ICMP 错误、IPv6 扩展头与邻居发现/组播监听报文，并针对 IGMP 组成员、UDP 动态端口与广播接收增加定向样本。
- 同预算下 LibFuzzer `cov` 从 766 增至 820（+7.1%），`ft` 从 909 增至 980（+7.8%）。这两个值是模糊测试反馈计数，不是源码行覆盖率。
- 优化语料短测运行 10,000,000 次，48 秒完成，峰值 RSS 526 MB，退出码 0，日志中无 AddressSanitizer 错误。
- 两个公开 CVE 已在 WSL、Clang 18 和 AddressSanitizer 下动态复现：mDNS 命中 `mdns_handle_response`，SNMPv3 命中 `snmp_parse_inbound_frame`，均报告 `stack-buffer-overflow`。ASan 中止被测进程，因此各自 `exit-code.txt` 为 1；验证脚本在确认报告和目标函数后返回成功。原始日志保存在 `reports/vulnerability-repro/20261203T142758Z/`。
- 当前 36 种子配置的 120 秒 WSL 预跑覆盖 2,123 / 3,932 行（53.99%），超过 2,000 行起点 123 行；完整 profile、文本报告和 HTML 保存在 `fuzz/coverage-20261203T155435Z/` 与 `reports/coverage-20261203T155435Z/`。
- 六小时主 fuzz 已完成：运行 21,601 秒，退出码 0，无 sanitizer 错误；执行 2,561,764,357 次，平均 118,594 exec/s，峰值 RSS 520 MB。长跑覆盖 2,136 / 3,932 行（54.32%），最终报告和日志见 `fuzz/runs/6h-20261203T160758Z/` 与 `reports/6h-20261203T160758Z/`。

## 目录

- `fuzz/myfuzzer.cpp`：课程 Ethernet 接收路径 Driver。
- `fuzz/make_corpus.py`：生成 36 个确定性种子；`--check` 校验文件集、字节和 SHA-256。
- `fuzz/target.dict`：以太网、IPv4/IPv6、TCP/ICMP 的结构关键字。
  - `fuzz/vuln_repro/`：启用 mDNS 搜索与 SNMPv3 的两个独立 ASan 回归目标及 PoC 生成器。该配置额外预留一个 netif client-data slot，并启用 SNMP MIB2 所需的 `MIB2_STATS`；SNMPv3 测试端提供匹配 PoC 的确定性引擎 ID 与 `lab` 用户回调。它们与 6 小时主目标分开，避免预期漏洞中断稳定性运行。
- `reports/baseline-20k/`、`reports/optimized-20k/`：相同预算对照日志。
- `reports/optimized-10m/`：10,000,000 次短时压力日志。
- `fuzz/coverage-20261203T155435Z/` 与 `reports/coverage-20261203T155435Z/`：36 种子配置的源码覆盖运行、profile 与 HTML 报告。
- `fuzz/runs/6h-20261203T160758Z/` 与 `reports/6h-20261203T160758Z/`：6 小时稳定性日志、原始 profile 与最终覆盖报告。
- `reports/vulnerability-repro/20261203T142758Z/`：两项公开 CVE 的 ASan 原始日志及被测进程退出码。

## 本地运行

在 Ubuntu 24.04 或 WSL2 Ubuntu 24.04 中安装课程依赖，并从本目录执行。Shell 脚本统一通过 `bash` 启动，避免 ZIP 解压或 NTFS 挂载未保留执行权限：

```bash
sudo apt update
sudo apt install -y build-essential clang-18 llvm-18 libclang-rt-18-dev cmake ninja-build
export CC=clang-18
export CXX=clang++-18
export PATH="/usr/lib/llvm-18/bin:$PATH"
python3 fuzz/make_corpus.py --check
bash ./config_fuzzing.sh --runs 20000 fuzz/verify-run
bash ./report_coverage.sh fuzz/verify-run
```

`report_coverage.sh` 会生成 `reports/verify-run/targets-coverage.txt`、`core-coverage.txt` 及 HTML。课程清单对 `third_party_lwip` 标注的行覆盖加分起点是 2,000 行；按 `targets-coverage.txt` 的 `TOTAL` 计算已覆盖行数，即 `Lines - Missed Lines`，必须严格大于 2,000 才达到起点。保留覆盖报告、HTML 和对应 profile 作为证据。

两个公开缺陷回归需要单独启用 app 模块，生成确定性 PoC 并执行 ASan：

```bash
python3 fuzz/vuln_repro/generate_cve_corpus.py --check
bash ./config_vuln_repros.sh
```

脚本仅在日志同时出现预期函数名和 `AddressSanitizer: stack-buffer-overflow` 时报告复现成功；复现日志保存在 `reports/vulnerability-repro/`。

完成上述回归且未出现 sanitizer 错误后，启动单进程 6 小时主 fuzz：

```bash
bash ./run_6h.sh
```

日志、参数、profile 和开始/结束时间保存在 `fuzz/runs/6h-<UTC 时间>/`。运行完成后执行：

```bash
bash ./report_coverage.sh fuzz/runs/6h-<UTC 时间>
```

## 范围说明

默认长稳目标使用课程选定的 `ethernet_input` 接收路径，配置固定在 `fuzz/lwipopts.h`。mDNS 与 SNMPv3 回归另行编译；本次已在 WSL/Clang 18 下分别于 `mdns_handle_response` 和 `snmp_parse_inbound_frame` 复现 ASan 栈越界。两者是 lwIP 2.2.1 源码中的已公开上游缺陷，复现日志按时间戳归档。36 种子配置的 120 秒预跑与六小时长跑均超过 2,000 行起点；六小时长跑退出码为 0，耗时超过 21,600 秒且无 sanitizer 错误。
