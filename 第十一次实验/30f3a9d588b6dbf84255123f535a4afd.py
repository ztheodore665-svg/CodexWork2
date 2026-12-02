"""
ethConsensusSim.py —— 第 11 次实验课《模拟实现以太坊共识机制》基础代码

本实验包含两个必做环节:
  [1] GHOST 分叉选择
  [2] 叔块筛选与奖励

直接运行:
    python ethConsensusSim.py

代码中已用 TODO 标注需要你完成的扩展点,搜索 TODO 即可定位。
本文件可以直接运行;你会看到若干 [错误] 提示,它们对应待补齐的逻辑。

背景知识:
  - 以太坊 PoW 的出块间隔约 12–15 秒,传播延迟与出块间隔同一量级,分叉是常态。
  - GHOST 选择「最重子树」,权重是子树中的区块数,而不是链高。
  - 叔块必须是当前块前 2–7 层祖先的直接子块(高度差 d=1..6),每块最多收录 2 个;
    叔块矿工拿 R_base × (1 − d/8),收录者拿 R_base/32。
"""

from typing import List


# ==================== 0. 基础工具 ====================

class Block:
    """区块树中的一个区块(简化:只保留父指针与高度)。"""

    def __init__(self, name: str, parent: "Block" = None):
        self.name = name
        self.parent = parent
        self.height = 0 if parent is None else parent.height + 1
        self.children: List["Block"] = []
        if parent is not None:
            parent.children.append(self)


def chain_to_root(block: Block) -> List[Block]:
    """返回从根到 block 的路径(含两端)。"""
    path = []
    while block is not None:
        path.append(block)
        block = block.parent
    return list(reversed(path))


# ==================== 1. GHOST 分叉选择 ====================

def subtree_weight(block: Block) -> int:
    """
    返回以 block 为根的子树中的区块总数(含 block 自己)。

    GHOST 的权重不是「链高」,而是「子树里一共有多少个块」。

    TODO(实验任务1·必做):当前只数了 block 自己,返回值恒为 1。
      正确做法:1 + 所有孩子的子树权重之和。
      这样 GHOST 才能把侧枝计入权重,而不是只看链高。
    """
    return 1 + sum(subtree_weight(child) for child in block.children)


def build_ghost_tree() -> Block:
    """
    构造理论课课件第 6 页的分叉场景:

        P
        ├── A ── A1 ── A2 ── A3        A 链:4 个块,最高高度 4
        └── B ── B1
             ├── B2
             ├── B3
             └── B4                    B 子树:5 个块,最高高度 2

    最长链规则只看高度,会选 A3;
    GHOST 看子树权重(B=5 > A=4),会选 B 子树。
    """
    p = Block("P")
    a = Block("A", p)
    a1 = Block("A1", a)
    a2 = Block("A2", a1)
    Block("A3", a2)

    b = Block("B", p)
    for name in ("B1", "B2", "B3", "B4"):
        Block(name, b)
    return p


def longest_chain_tip(root: Block) -> Block:
    """最长链规则:从根开始,每层选高度最大的孩子(只看高度)。"""
    node = root
    while node.children:
        node = max(node.children, key=lambda child: child.height)
    return node


def ghost_head(root: Block) -> Block:
    """
    GHOST 规则:从根开始,每层选「子树权重」最大的孩子,直到叶子。
    权重相同时,按孩子加入顺序取第一个(本场景中 B1..B4 权重相同,取 B1)。
    """
    node = root
    while node.children:
        node = max(node.children, key=subtree_weight)
    return node


def print_block_tree(block: Block, indent: str = "") -> None:
    """打印区块树、高度与子树权重,便于对照 GHOST 的选择过程。"""
    print(f"{indent}{block.name}(h={block.height}, 子树权重={subtree_weight(block)})")
    for child in block.children:
        print_block_tree(child, indent + "  ")


# ==================== 2. 叔块筛选与奖励 ====================

def build_uncle_scenario():
    """
    构造叔块场景:

        P ── M1 ── ... ── M8 ── C(当前块,高度 9)
                    │
                    ├── U2(父块 M6,d=2)
                    ├── U3(父块 M4,d=4)
                    ├── U4(父块 M2,d=6)
                    └── ...

    候选叔块故意包含:
      - U1:合法,d=1
      - X :父块 U1 不在主链,且与当前块同高,非法
      - U2:合法,d=2
      - U3:合法,d=4
      - U4:合法,d=6
      - U1 重复提交
      - U5:父块 M1 距当前块 8 层,超出 1..6 的合法窗口
      - S :侧链第一块,父块 M5 在主链,d=3,合法
      - S1、S2:S 的后代,父块不在主链,非法(只奖励分叉第一块)
    """
    p = Block("P")
    main = [p]
    for i in range(1, 9):
        main.append(Block(f"M{i}", main[-1]))
    current = Block("C", main[-1])          # 当前正在出的块,高度 9

    u1 = Block("U1", main[7])               # 父块 M7,高度 8,d=1
    x = Block("X", u1)                      # 父块 U1 不在主链,高度 9,非法
    u2 = Block("U2", main[6])               # 父块 M6,高度 7,d=2
    u3 = Block("U3", main[4])               # 父块 M4,高度 5,d=4
    u4 = Block("U4", main[2])               # 父块 M2,高度 3,d=6
    u5 = Block("U5", main[1])               # 父块 M1,高度 2,d=7(超出窗口)

    s = Block("S", main[5])                 # 侧链第一块,父块 M5,高度 6,d=3,合法
    s1 = Block("S1", s)                     # 父块 S 不在主链,非法
    s2 = Block("S2", s1)                    # 更远的侧链后代,非法

    candidates = [u1, x, u4, u1, u2, u3, u5, s, s1, s2]
    return main, current, candidates


def uncle_distance(current: Block, uncle: Block) -> int:
    """叔块与当前块的高度差 d。"""
    return current.height - uncle.height


def select_uncles(current: Block, candidates: List[Block],
                  max_uncles: int = 2) -> List[Block]:
    """
    筛选当前块可以收录的合法叔块:

      1. 父块必须在当前块所在的主链上(不能是另一个叔块的后代);
      2. 父块必须是当前块前 2..7 层祖先,即叔块高度差 d = 1..6;
      3. 同一个叔块只能收录一次;
      4. 每块最多收录 2 个。

    矿工优先收录距离最近的叔块(给叔块矿工的补偿最高,也最快合并分叉)。

    TODO(实验任务2·必做):下面直接取前 2 个候选,既没有筛选合法性,
      也没有去重和按距离排序,会把非法叔块 X 选进来。
      正确做法:先筛选,再按高度从高到低排序,最后取前 max_uncles 个。
    """
    main_chain = set(chain_to_root(current))
    eligible = []
    seen = set()
    for uncle in candidates:
        if uncle in seen:
            continue
        seen.add(uncle)
        distance = uncle_distance(current, uncle)
        if uncle.parent in main_chain and 1 <= distance <= 6:
            eligible.append(uncle)

    eligible.sort(key=lambda uncle: uncle.height, reverse=True)
    return eligible[:max(0, max_uncles)]


def uncle_reward(base_reward: float, d: int) -> float:
    """
    叔块矿工的奖励:R_base × (1 − d/8)。

    TODO(实验任务2·必做):当前没有检查 d 是否在 1..6。
      d=0(与当前块同高)会算出 R_base,d=7 会算出负奖励;非法叔块不应发奖。
      正确做法:先判断 1 <= d <= 6,否则返回 0.0。
    """
    if not 1 <= d <= 6:
        return 0.0
    return base_reward * (1 - d / 8)


def inclusion_reward(base_reward: float, n_uncles: int) -> float:
    """
    收录叔块的矿工奖励:每收录 1 个叔块,获得 R_base / 32。
    这笔奖励由协议增发,不从当前块的手续费中扣除。

    TODO(实验任务2·必做):当前恒返回 0,收录者拿不到任何奖励。
      正确做法:return base_reward * n_uncles / 32。
    """
    return base_reward * n_uncles / 32


# ==================== 3. 演示场景 ====================

def main() -> None:
    print("=" * 72)
    print("第 11 次实验课:模拟实现以太坊共识机制")
    print("=" * 72)

    # ---------- [1] GHOST ----------
    print("\n[1] GHOST 分叉选择(PoW)")
    root = build_ghost_tree()
    print("    区块树(名称 / 高度 / 子树权重):")
    print_block_tree(root, "      ")

    if subtree_weight(root) == 10:
        print("    [正确] 子树权重统计了整棵子树(根节点权重 = 10)")
    else:
        print("    [错误] 子树权重应等于 1 + 所有孩子的子树权重之和")

    tip = longest_chain_tip(root)
    head = ghost_head(root)
    print(f"    最长链规则(只比高度)   -> {tip.name} (高度 {tip.height})")
    print(f"    GHOST 规则(比子树权重) -> {head.name} (高度 {head.height})")
    if head.name == "B1":
        print("    [正确] GHOST 选中了更重的 B 子树(B 子树 5 > A 链 4)")
    else:
        print("    [错误] GHOST 与最长链给出了同一个链头;B 子树有 5 个块,应胜出")

    # ---------- [2] 叔块 ----------
    print("\n[2] 叔块筛选与奖励(PoW,R_base = 3 ETH)")
    main_chain, current, candidates = build_uncle_scenario()
    main_set = set(main_chain)
    print(f"    当前块 C 高度 {current.height},主链: "
          f"{' -> '.join(b.name for b in main_chain)}")
    print("    候选叔块:")
    seen = set()
    for uncle in candidates:
        d = uncle_distance(current, uncle)
        parent_on_main = uncle.parent in main_set
        dup = "  <- 重复提交" if uncle.name in seen else ""
        seen.add(uncle.name)
        print(f"      {uncle.name:<3} h={uncle.height:<2} parent={uncle.parent.name:<3} "
              f"d={d:<2} 父块在主链={'是' if parent_on_main else '否'}{dup}")

    selected = select_uncles(current, candidates)
    print(f"    选中叔块: {', '.join(u.name for u in selected)}")
    total_uncle = 0.0
    for uncle in selected:
        d = uncle_distance(current, uncle)
        reward = uncle_reward(3.0, d)
        total_uncle += reward
        print(f"      {uncle.name}: d={d}, 叔块奖励 = 3 × (1 - {d}/8) = {reward:.3f} ETH")
    print(f"    叔块奖励合计 = {total_uncle:.3f} ETH")
    if abs(total_uncle - 4.875) < 1e-9:
        print("    [正确] 叔块奖励按 R_base × (1 - d/8) 计算")
    else:
        print("    [错误] 叔块奖励公式或 d 的取值不对,应得到 4.875 ETH")

    inclusion = inclusion_reward(3.0, len(selected))
    print(f"    收录奖励 = {len(selected)} × 3/32 = {inclusion:.3f} ETH")
    print(f"    本块矿工合计 = 3.000 + {inclusion:.3f} = {3.0 + inclusion:.3f} ETH")

    expected_inclusion = 3.0 * len(selected) / 32
    if abs(inclusion - expected_inclusion) < 1e-9:
        print("    [正确] 收录奖励按 R_base/32 计算")
    else:
        print("    [错误] 收录奖励没有按 R_base/32 计算")

    illegal = [u for u in selected
               if not (1 <= uncle_distance(current, u) <= 6 and u.parent in main_set)]
    unique = len({u.name for u in selected}) == len(selected)
    if selected and not illegal and unique and len(selected) <= 2:
        print("    [正确] 选中的都是 1..6 代内、父块在主链的合法叔块,且没有重复")
    else:
        bad = ", ".join(u.name for u in illegal) if illegal else "数量或重复性"
        print(f"    [错误] 选中列表包含非法叔块或数量/重复性不对:{bad}")


if __name__ == "__main__":
    main()
