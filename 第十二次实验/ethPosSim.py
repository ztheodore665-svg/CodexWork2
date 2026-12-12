"""
ethPosSim.py —— 第 12 次实验课《模拟 PoS 的分叉选择与罚没》基础代码
(含 2 个必做任务和 2 个选做任务)

本程序用一棵简化的信标区块树和一组 attestation 投票,模拟以太坊 PoS 共识的两个环节:
  [1] LMD-GHOST:按「最新一条投票」的质押计算子树权重,逐层选出链头
  [2] Slashing:识别双签与环绕投票这两类可被密码学证明的作恶
以及两个选做:proposer boost、空 slot 的检查点回退。

直接运行:
    python ethPosSim.py

本文件实现两个必做任务和两个选做任务,可直接运行查看结果。
本文件可以直接运行;你会看到若干 [错误] 提示,它们对应待补齐的逻辑。

背景知识:
  - PoS 不再比拼算力,而是按有效余额加权抽签;每个 slot 出一次块,每个 epoch 投一次票。
  - 一条 attestation 同时投两件事:链头(LMD-GHOST)与检查点(Casper FFG)。
  - LMD-GHOST 的权重是「最新投票的质押」:同一验证者的旧票被新票覆盖;
    权重统计该块及其所有子孙,而不是区块个数。
  - 双签(同一 target epoch 投两个不同区块)与环绕投票(后一次投票包住前一次)
    可以被密码学证明,直接罚没;掉线只扣 inactivity penalty,不罚没。
"""

from typing import Dict, List, Tuple


# ==================== 0. 基础工具 ====================

class Block:
    """区块树中的一个区块(简化:只保留父指针、高度和孩子列表)。"""

    def __init__(self, name: str, parent: "Block" = None):
        self.name = name
        self.parent = parent
        self.height = 0 if parent is None else parent.height + 1
        self.children: List["Block"] = []
        if parent is not None:
            parent.children.append(self)


# 20 个验证者,每人 32 ETH,总质押 640 ETH
VALIDATOR_STAKE = 32.0
VALIDATORS = [f"V{i}" for i in range(1, 21)]
TOTAL_STAKE = VALIDATOR_STAKE * len(VALIDATORS)


# ==================== 1. LMD-GHOST 分叉选择 ====================

def build_lmd_tree() -> Block:
    """
    构造理论课 Part 2 课件第 16 页的 LMD-GHOST 场景:

        P
        ├── A
        │   ├── A1
        │   │   ├── A1a
        │   │   └── A1b
        │   └── A2
        ├── B
        └── C

    全部验证者都投完票后,各子树的最新质押权重为:
        A = 288(45%)、B = 224(35%)、C = 128(20%)
        A1 = 192(30%)、A2 = 96(15%)
        A1a = 128(20%)、A1b = 64(10%)
    所以 LMD-GHOST 应沿 P -> A -> A1 -> A1a 找到链头。
    """
    p = Block("P")
    a = Block("A", p)
    a1 = Block("A1", a)
    Block("A1a", a1)
    Block("A1b", a1)
    Block("A2", a)
    Block("B", p)
    Block("C", p)
    return p


# 每条 attestation:(验证者, 投票的区块, slot)
# 同一个验证者可能投多次;LMD-GHOST 只认 slot 最大的那一条。
ATTESTATIONS: List[Tuple[str, str, int]] = [
    # 列表顺序不等于投票先后:必须以 slot 为准(LMD 的「最新」是 slot 最大)。
    ("V1", "A1a", 4),      # 新票
    ("V2", "A1a", 4),
    ("V3", "A1a", 4),
    ("V7", "B", 1),        # 旧票:V7 先投了 B
    ("V4", "A1a", 4),
    ("V5", "A1b", 4),
    ("V6", "A1b", 4),
    ("V17", "B", 1),       # 旧票:V17 先投了 B
    ("V7", "A2", 4),
    ("V8", "A2", 4),
    ("V9", "A2", 4),
    ("V10", "B", 4),
    ("V11", "B", 4),
    ("V12", "B", 4),
    ("V13", "B", 4),
    ("V14", "B", 4),
    ("V15", "B", 4),
    ("V16", "B", 4),
    ("V17", "C", 4),
    ("V18", "C", 4),
    ("V19", "C", 4),
    ("V20", "C", 4),
    ("V1", "B", 1),        # 旧票:列表里排在最后,但 slot 更小,不能覆盖新票
]



def latest_votes(attestations: List[Tuple[str, str, int]]) -> Dict[str, Tuple[str, int]]:
    """
    把 attestation 列表压成「每个验证者的最新一条投票」。

    返回 {验证者: (区块名, slot)},每个验证者只保留 slot 最大的那条。
    旧票会被同一验证者的新票覆盖,这就是 LMD(Latest Message Driven)的含义。

    按 slot 比较投票时间,只保留每个验证者 slot 最大的一条。
    """
    latest: Dict[str, Tuple[str, int]] = {}
    for validator, block_name, slot in attestations:
        if validator not in latest or slot > latest[validator][1]:
            latest[validator] = (block_name, slot)
    return latest


def vote_weight(block: Block, latest: Dict[str, Tuple[str, int]]) -> float:
    """
    LMD-GHOST 的权重:直接投给 block 的最新质押 + 投给它所有子孙的最新质押。

    注意与 PoW GHOST 的区别:权重是「质押」而不是「区块数」。

    递归计算自身直接质押与所有子节点的子树质押之和。
    """
    own_weight = sum(VALIDATOR_STAKE for name, _slot in latest.values()
                     if name == block.name)
    child_weight = sum(vote_weight(child, latest) for child in block.children)
    return own_weight + child_weight


def lmd_ghost_head(root: Block, latest: Dict[str, Tuple[str, int]]) -> Block:
    """从根开始,每层选最新投票权重最大的孩子,直到叶子。"""
    node = root
    while node.children:
        node = max(node.children, key=lambda child: vote_weight(child, latest))
    return node


def print_lmd_tree(block: Block, latest: Dict[str, Tuple[str, int]],
                   indent: str = "") -> None:
    """打印每个块的「直接投票质押」与「子树投票质押」。"""
    own = sum(VALIDATOR_STAKE for name, _slot in latest.values()
              if name == block.name)
    print(f"{indent}{block.name}(直接={own:g}, 子树={vote_weight(block, latest):g})")
    for child in block.children:
        print_lmd_tree(child, latest, indent + "  ")


# ==================== 2. Slashing 检测 ====================

# 每条投票:(验证者, source_epoch, target_epoch, 区块哈希)
SLASH_VOTES: List[Tuple[str, int, int, str]] = [
    ("V1", 1, 2, "0xA"),
    ("V1", 1, 2, "0xB"),   # 双签:同一 target epoch,两个不同区块
    ("V2", 1, 5, "0xC"),
    ("V2", 3, 4, "0xD"),   # 环绕投票:1 -> 5 包住 3 -> 4
    ("V3", 2, 3, "0xE"),
    ("V3", 2, 3, "0xE"),   # 同一条投票重复提交,不构成可罚没冲突
    ("V4", 2, 3, "0xF"),
    ("V4", 1, 4, "0x17"),  # 环绕投票:1 -> 4 包住 2 -> 3(后到的在外层)
    ("V5", 4, 5, "0x18"),
    ("V5", 5, 6, "0x19"),  # 相邻 epoch 的顺序投票,正常行为,不罚没
]


def detect_slashing(votes: List[Tuple[str, int, int, str]]):
    """
    检测两类可被密码学证明的作恶:

      1. 双签:同一验证者在同一 target epoch 投了两个不同区块;
      2. 环绕投票:一次投票的 (source, target) 完全包住另一次,
         即 source1 < source2 < target2 < target1(或反向包住)。

    重复提交同一条投票、以及按 epoch 顺序投票,都不构成可罚没冲突。

    返回 [(验证者, 类型, 说明), ...]。

    按验证者枚举不同投票对,检测双签及两个方向的环绕关系。
    """
    # 先按验证者分组，并折叠完全相同的重复记录，避免重复提交被误报。
    by_validator: Dict[str, List[Tuple[int, int, str]]] = {}
    for validator, source, target, block_hash in dict.fromkeys(votes):
        by_validator.setdefault(validator, []).append((source, target, block_hash))

    findings = []
    for validator, records in by_validator.items():
        for i, (source1, target1, hash1) in enumerate(records):
            for source2, target2, hash2 in records[i + 1:]:
                if target1 == target2 and hash1 != hash2:
                    findings.append((
                        validator,
                        "双签",
                        f"target {target1}: {hash1} 与 {hash2}",
                    ))
                elif (source1 < source2 < target2 < target1
                      or source2 < source1 < target1 < target2):
                    findings.append((
                        validator,
                        "环绕投票",
                        f"{source1}->{target1} 与 {source2}->{target2}",
                    ))
    return findings


# ==================== 3. 选做 1:proposer boost ====================

# 给新出块的临时加权:为演示方便取总质押的 40%
# (真实协议取当前 slot 委员会权重的 40%,占全网比例远小于此)
PROPOSER_BOOST = TOTAL_STAKE * 0.4


def head_with_boost(root: Block, latest: Dict[str, Tuple[str, int]],
                    boost_block: str, boost: float) -> Block:
    """
    带 proposer boost 的 LMD-GHOST:比较孩子权重时,给 boost_block 额外加 boost。

    proposer boost 只在「当前 slot 的新块」上生效,下一个 slot 就失效;
    它的作用是让刚出块的分支暂时占优,避免攻击者用延迟投票把链头拉回旧分支。

    比较每个候选子节点时,将 boost 加到指定的新块权重上。
    """
    node = root
    while node.children:
        node = max(
            node.children,
            key=lambda child: vote_weight(child, latest)
            + (boost if child.name == boost_block else 0.0),
        )
    return node


# ==================== 4. 选做 2:空 slot 的检查点回退 ====================

# 有区块的 slot(模拟信标链:部分 slot 为空)
BLOCK_AT_SLOT: Dict[int, str] = {
    0: "B0",
    32: "B32",
    64: "B64",
    128: "B128",
    180: "B180",
}


def checkpoint_block(epoch: int, blocks_by_slot: Dict[int, str]) -> str:
    """
    返回 epoch 的检查点区块:

      - 每个 epoch 的第一个 slot 是 epoch × 32;
      - 该 slot 有区块就用它;
      - 该 slot 为空,就向前找最近的区块(不越过创世区块)。

    1 epoch = 32 slot × 12 s = 6.4 min。

    从 epoch 首 slot 向前回退,选出不晚于该 slot 的最近区块。
    """
    first_slot = epoch * 32
    available_slots = [slot for slot in blocks_by_slot
                       if 0 <= slot <= first_slot]
    if not available_slots:
        return "无"
    return blocks_by_slot[max(available_slots)]


# ==================== 5. 演示场景 ====================

def main() -> None:
    print("=" * 72)
    print("第 12 次实验课:模拟 PoS 的分叉选择与罚没")
    print("=" * 72)

    # ---------- [1] LMD-GHOST ----------
    print("\n[1] LMD-GHOST:最新投票驱动的分叉选择")
    root = build_lmd_tree()
    latest = latest_votes(ATTESTATIONS)
    print(f"    {len(VALIDATORS)} 个验证者,每人 {VALIDATOR_STAKE:g} ETH,"
          f"总质押 {TOTAL_STAKE:g} ETH")
    print("    每个块的最新投票质押(直接 / 子树):")
    print_lmd_tree(root, latest, "      ")

    newest = {}
    for validator, _block_name, slot in ATTESTATIONS:
        newest[validator] = max(newest.get(validator, -1), slot)
    covered = sum(1 for validator, _block_name, slot in ATTESTATIONS
                  if slot < newest[validator])
    print(f"    有效投票 {len(latest)} 条,被覆盖的旧票 {covered} 条")
    latest_ok = (len(latest) == 20
                 and latest.get("V1") == ("A1a", 4)
                 and latest.get("V7") == ("A2", 4)
                 and latest.get("V17") == ("C", 4))
    if latest_ok:
        print("    [正确] 每个验证者只保留 slot 最大的那条投票")
    else:
        print("    [错误] 旧票没有被新票覆盖;应保留 20 条有效投票、覆盖 3 条旧票")

    child_weights = {child.name: vote_weight(child, latest) for child in root.children}
    expect = {"A": 288.0, "B": 224.0, "C": 128.0}
    if child_weights == expect:
        print("    [正确] 根的孩子权重为 A=288、B=224、C=128(最新质押的子树和)")
    else:
        shown = "、".join(f"{name}={weight:g}" for name, weight in child_weights.items())
        print(f"    [错误] 根的孩子权重不对:{shown};应为 A=288、B=224、C=128")

    head = lmd_ghost_head(root, latest)
    print(f"    LMD-GHOST 链头 -> {head.name}")
    if head.name == "A1a":
        print("    [正确] 沿 P -> A -> A1 -> A1a 找到链头")
    else:
        print("    [错误] 应沿 P -> A -> A1 -> A1a;检查旧票覆盖与子树累计")

    # ---------- [2] Slashing ----------
    print("\n[2] Slashing:双签与环绕投票")
    print("    投票记录(验证者, source, target, 区块):")
    for validator, source, target, block_hash in SLASH_VOTES:
        print(f"      {validator}: {source} -> {target}  {block_hash}")
    findings = detect_slashing(SLASH_VOTES)
    print(f"    检测到 {len(findings)} 项可罚没行为:")
    for validator, kind, detail in findings:
        print(f"      {validator}: {kind}({detail})")

    kinds = sorted((validator, kind) for validator, kind, _detail in findings)
    if kinds == [("V1", "双签"), ("V2", "环绕投票"), ("V4", "环绕投票")]:
        print("    [正确] 识别出 V1 双签、V2 与 V4 的环绕投票")
    else:
        print("    [错误] 应识别出 3 项:V1 双签、V2 环绕投票、V4 环绕投票")

    flagged = {validator for validator, _kind, _detail in findings}
    false_positives = {"V3", "V5"} & flagged
    if len(findings) == 3 and not false_positives:
        print("    [正确] 只命中 V1、V2、V4;V3 重复票与 V5 顺序票未被误报")
    elif false_positives:
        print(f"    [错误] 误报了 {'、'.join(sorted(false_positives))}:"
              "重复票与顺序票不构成可罚没冲突")
    else:
        print("    [错误] 检测不完整;双签与环绕投票的两个方向都要覆盖")

    # ---------- [3] 选做 1:proposer boost ----------
    print("\n[3] 选做 1:proposer boost(给新块临时加权)")
    boosted = head_with_boost(root, latest, "C", PROPOSER_BOOST)
    c_weight = vote_weight(next(c for c in root.children if c.name == "C"), latest)
    print(f"    给 C 加 {PROPOSER_BOOST:g} ETH(总质押的 40%):"
          f"C 权重 = {c_weight:g} + {PROPOSER_BOOST:g} = {c_weight + PROPOSER_BOOST:g}")
    print(f"    带 boost 的链头 -> {boosted.name}")
    if boosted.name == "C":
        print("    [正确] proposer boost 让刚出块的 C 暂时成为链头")
    else:
        print("    [错误] 加 boost 后链头应变为 C;检查 boost 是否加到了 C 上")

    # ---------- [4] 选做 2:检查点回退 ----------
    print("\n[4] 选做 2:空 slot 的检查点回退")
    compact = "、".join(f"slot {slot}={name}" for slot, name in sorted(BLOCK_AT_SLOT.items()))
    print(f"    有区块的 slot:{compact}")
    results = []
    for epoch in range(7):
        name = checkpoint_block(epoch, BLOCK_AT_SLOT)
        results.append(name)
        print(f"      epoch {epoch}: 首 slot {epoch * 32:>3} -> 检查点 {name}")
    expected = ["B0", "B32", "B64", "B64", "B128", "B128", "B180"]
    if results == expected:
        print("    [正确] 空 slot 的 epoch 回退到最近区块(E3->B64、E5->B128、E6->B180)")
    else:
        print("    [错误] 空 slot 应向前回退到最近区块,而不是当作「无」")


if __name__ == "__main__":
    main()
