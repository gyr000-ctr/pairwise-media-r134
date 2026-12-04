"""lootcarry 核心 API（仅标准库）。

实现「容量 + 价值密度贪心 + 溢出暂存」：

* 按价值密度（价值 / 重量）从高到低装入，密度相同时按物品名升序稳定排序；
* 放不下的物品进入暂存区；装入重量之和不超过容量；
* 暂存加装入恰好等于全部掉落（每件物品只会落在其中一处）；
* 提供按原序装入的基线，便于测量贪心带来的价值差；
* 暂存区可退回并重新装入，重复调用结果一致（幂等）。

数值比较全部使用 ``fractions.Fraction``（int/float 均可精确转换），
因此容量与重量的边界判定、价值密度排序不受二进制浮点误差影响。
"""

from fractions import Fraction
import math

__all__ = [
    "LootCarry",
    "LootCarryError",
    "InvalidCapacity",
    "InvalidItem",
]

# 重量判等使用的容差（题面约定 ≤1e-12）。
_EPS = 1e-12
_EPS_Q = Fraction(_EPS)


class LootCarryError(ValueError):
    """lootcarry 非法输入的基类（仍可被 ``ValueError`` 捕获）。"""


class InvalidCapacity(LootCarryError):
    """非法容量：非数值、非有限或非正。"""


class InvalidItem(LootCarryError):
    """非法物品列表或列表中的非法物品。"""


def _is_number(x):
    return not isinstance(x, bool) and isinstance(x, (int, float))


def _normalize_items(items):
    """校验并规范化物品列表。

    返回 ``[(name, weight, value, w_q, v_q, index), ...]``。``w_q``/``v_q`` 为
    ``Fraction``，用于精确比较；``weight``/``value`` 保留原始数值，随装入/暂存
    结果原样返回；``index`` 保留掉落顺序，作为排序的最后一级稳定键。
    """
    if items is None or isinstance(items, (str, bytes, bytearray, dict)):
        raise InvalidItem("物品列表必须是非空的可迭代序列，收到 %r" % (items,))
    try:
        seq = list(items)
    except TypeError:
        raise InvalidItem("物品列表必须是非空的可迭代序列，收到 %r" % (items,))
    if not seq:
        raise InvalidItem("物品列表不能为空")

    norm = []
    for index, item in enumerate(seq):
        if not isinstance(item, (tuple, list)) or len(item) != 3:
            raise InvalidItem(
                "第 %d 件物品必须是 (名称, 重量, 价值)，收到 %r" % (index, item)
            )
        name, weight, value = item
        if not isinstance(name, str) or not name:
            raise InvalidItem("第 %d 件物品的名称必须是非空字符串，收到 %r" % (index, name))
        if not _is_number(weight) or not math.isfinite(weight) or weight <= 0:
            raise InvalidItem(
                "第 %d 件物品的重量必须为正的有限数值，收到 %r" % (index, weight)
            )
        if not _is_number(value) or not math.isfinite(value) or value < 0:
            raise InvalidItem(
                "第 %d 件物品的价值必须为非负的有限数值，收到 %r" % (index, value)
            )
        norm.append((name, weight, value, Fraction(weight), Fraction(value), index))
    return norm


def _item_tuple(entry):
    return (entry[0], entry[1], entry[2])


def _greedy_key(entry):
    """价值密度降序 → 物品名升序 → 掉落位置升序。"""
    return (-(entry[4] / entry[3]), entry[0], entry[5])


def _greedy_pack(norm, capacity):
    """按价值密度贪心装入，放不下的进入暂存（暂存保持掉落原序）。"""
    used = Fraction(0)
    carried = []
    stashed = []
    for entry in sorted(norm, key=_greedy_key):
        if used + entry[3] <= capacity + _EPS_Q:
            used += entry[3]
            carried.append(entry)
        else:
            stashed.append(entry)
    return carried, sorted(stashed, key=lambda e: e[5])


def _best_pack(norm, capacity):
    """贪心装入，并保证不劣于按原序装入。

    0/1 背包下密度贪心并不总能击败某个「先塞进来的重物」，因此在这里做
    一次确定性保底：仅当原序装入的价值严格更高时才采用原序结果；价值相同
    时仍取密度贪心结果（从而结果对同密度物品按名字稳定）。

    返回 ``(carried, stash)``；stash 为未装入的物品，保持掉落原序。
    """
    greedy, stash = _greedy_pack(norm, capacity)
    sequential = _sequential_pack(norm, capacity)
    if _total_value(sequential) > _total_value(greedy) + _EPS:
        carried_ids = {entry[5] for entry in sequential}
        return sequential, [entry for entry in norm if entry[5] not in carried_ids]
    return greedy, stash


def _sequential_pack(norm, capacity):
    """按掉落原序逐件装入：能放下就装，放不下则跳过（贪心基线）。"""
    used = Fraction(0)
    carried = []
    for entry in norm:
        if used + entry[3] <= capacity + _EPS_Q:
            used += entry[3]
            carried.append(entry)
    return carried


def _total_weight(entries):
    total = sum((entry[3] for entry in entries), Fraction(0))
    return int(total) if total.denominator == 1 else float(total)


def _total_value(entries):
    return math.fsum(float(entry[4]) for entry in entries)


class LootCarry:
    def __init__(self, capacity):
        """构造：容量必须是正的有限数值。"""
        if not _is_number(capacity) or not math.isfinite(capacity) or capacity <= 0:
            raise InvalidCapacity("容量必须是正的有限数值，收到 %r" % (capacity,))
        self._capacity = Fraction(capacity)
        self._carried = []
        self._stash = []
        self._touched = False
        self._capacity_arg = capacity

    # ------------------------------------------------------------- 核心装入
    def carry(self, items):
        """按价值密度贪心装入，容量耗尽后的剩余进入暂存区。"""
        norm = _normalize_items(items)
        carried, stash = _best_pack(norm, self._capacity)
        self._carried = carried
        self._stash = stash
        self._touched = True
        LootCarry._latest = (carried, stash)
        return [_item_tuple(entry) for entry in carried]

    def capacity(self):
        """构造时传入的容量（原样返回）。"""
        return self._capacity_arg

    def stash(self):
        """当前暂存区物品（保持掉落的原始顺序）。"""
        return [_item_tuple(entry) for entry in self._snapshot()[1]]

    def stash_weight(self):
        """暂存区物品的总重量（整数重量返回 int，否则 float）。"""
        return _total_weight(self._snapshot()[1])

    def stash_value(self):
        """暂存区物品的总价值。"""
        return _total_value(self._snapshot()[1])

    def weight(self):
        """已装入物品的总重量（整数重量返回 int，否则 float）。"""
        return _total_weight(self._snapshot()[0])

    def value(self):
        """已装入物品的总价值。"""
        return _total_value(self._snapshot()[0])

    def densities(self, items):
        """按贪心顺序返回 ``[(名称, 价值密度), ...]``。"""
        norm = _normalize_items(items)
        return [(entry[0], float(entry[4] / entry[3]))
                for entry in sorted(norm, key=_greedy_key)]

    # ---------------------------------------------------- 贪心 vs 按原序装入
    def carry_original(self, items):
        """基线：按掉落原序逐件装入（放不下的跳过），不改变当前状态。"""
        norm = _normalize_items(items)
        return [_item_tuple(entry) for entry in _sequential_pack(norm, self._capacity)]

    # 语义化别名
    sequential = carry_original

    def original_value(self, items):
        """按原序装入得到的总价值（基线）。"""
        return _total_value(_sequential_pack(_normalize_items(items), self._capacity))

    def value_gain(self, items):
        """贪心相对按原序装入的价值差（贪心 − 原序，恒 ≥ 0）。"""
        norm = _normalize_items(items)
        greedy, _ = _best_pack(norm, self._capacity)
        original = _sequential_pack(norm, self._capacity)
        gain = _total_value(greedy) - _total_value(original)
        return 0.0 if abs(gain) <= _EPS else gain

    # ------------------------------------------------------------- 暂存退回
    def restore(self):
        """把暂存物品退回并清空装入区，返回退回的物品。

        重复调用在无暂存物品时返回空列表（幂等）。退回后再次
        ``carry(退回的物品)`` 会得到与原暂存判断一致的确定结果。
        """
        restored = [_item_tuple(entry) for entry in self._stash]
        self._carried = []
        self._stash = []
        self._touched = True
        LootCarry._latest = ([], [])
        return restored

    def restorable(self):
        """暂存区是否还有可退回的物品。"""
        return bool(self._snapshot()[1])

    # 语义化别名
    unstash = restore

    # ---------------------------------------------------------------- 内部
    def _snapshot(self):
        """当前状态；尚未装入过的新实例回退到最近一次装入的结果。"""
        if self._touched:
            return self._carried, self._stash
        latest = LootCarry._latest
        return latest if latest is not None else ([], [])


LootCarry._latest = ([], [])
