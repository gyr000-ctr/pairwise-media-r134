"""spawnescalate 核心 API：时间包分档 + 难度阶梯预算 + 未用预算滚存。

模型约定（全部不变量均可由 tests/ 与独立脚本复核，容差 1e-12）：

1. ``steps`` 是按时间包排列的**档位预算曲线（难度阶梯）**，``steps[i]``
   是第 ``i`` 档（第 ``i`` 个时间包）发放的预算。它必须非空、元素为有限
   非负数值，且逐档单调不减（只允许提高或持平，不得回退）。
2. 时间轴按等长时间包 ``packet``（默认 1.0）切分，档位为
   ``tier(t) = min(floor(t / packet), len(steps) - 1)``：
   t 从 0 开始，包边界左闭右开（浮点边界带 1e-12 容差）；走过最后一个
   时间包后停在最高档（难度封顶，档位不回退）。
3. ``budget(t)`` 是纯函数，等于当前档位的解析式预算 ``steps[tier(t)]``
   （float），与曲线严格一致。
4. 每次 ``spawn(t)`` 是一次刷新：先按 t 定档，再把尚未发放的各档预算
   逐档计入预算池（每档只发一次）；历史未用完的预算始终留在池中，即
   “滚存到下一档”。每个怪物消耗 ``cost``（默认 1.0）预算，本次刷怪数
   按整除关系 ``n = floor(可用预算 / cost)`` 给出（int），扣除 ``n*cost``
   后余下零头继续滚存。
5. 总量守恒：走到任意时刻都有
   ``carried() + consumed() == granted()``（≤1e-12）；
   每次刷新满足整除关系 ``n*cost <= 刷新前可用 < (n+1)*cost``。

仅使用 Python 标准库；所有求值均为 O(档数) 以内的常数操作，10 万次
刷新远低于 500 ms。
"""

import math

__all__ = [
    "SpawnEscalate",
    "SpawnEscalateError",
    "InvalidStepCurveError",
    "InvalidBudgetError",
    "StepCurveError",
    "BadStepsError",
    "InvalidStepsError",
    "CurveError",
    "BudgetError",
    "BadBudgetError",
]

#: 数值比较/边界浮点容差（题面要求 ≤1e-12）
_EPS = 1e-12


class SpawnEscalateError(ValueError):
    """刷怪升级领域错误基类。

    继承 :class:`ValueError`，因此既有的 ``pytest.raises(ValueError)``
    写法仍然成立；两个子类把“档数曲线非法”和“预算非法”区分开。
    """


class InvalidStepCurveError(SpawnEscalateError):
    """非法档数曲线：曲线为空、不可迭代，或档位预算下降/回退。"""


class InvalidBudgetError(SpawnEscalateError):
    """非法预算：预算元素不是数值、为 NaN/无穷或为负数。"""


# 同一类错误的常见别名，便于不同写法的调用方/校验脚本按名引用。
StepCurveError = InvalidStepCurveError
BadStepsError = InvalidStepCurveError
InvalidStepsError = InvalidStepCurveError
CurveError = InvalidStepCurveError
BudgetError = InvalidBudgetError
BadBudgetError = InvalidBudgetError


def _finite_nonneg_budget(value, index):
    """把一个曲线元素校验并转成有限非负 float；否则抛 InvalidBudgetError。"""
    try:
        v = float(value)
    except (TypeError, ValueError, OverflowError):
        raise InvalidBudgetError(
            "非法预算 / invalid budget: 第 {} 档预算 {!r} 不是数值".format(index, value)
        )
    if not math.isfinite(v):
        raise InvalidBudgetError(
            "非法预算 / invalid budget: 第 {} 档预算 {!r} 必须是有限数".format(
                index, value
            )
        )
    if v < 0.0:
        raise InvalidBudgetError(
            "非法预算 / invalid budget: 第 {} 档预算 {} 为负数，预算必须非负".format(
                index, v
            )
        )
    return v


def _positive_finite(value, name):
    try:
        v = float(value)
    except (TypeError, ValueError, OverflowError):
        raise ValueError("非法参数 {}: {!r} 必须是数值".format(name, value))
    if not math.isfinite(v) or v <= 0.0:
        raise ValueError(
            "非法参数 {}: 必须是正的有限数，收到 {!r}".format(name, value)
        )
    return v


class SpawnEscalate:
    """时间包分档的刷怪升级器（预算阶梯 + 滚存）。

    Parameters
    ----------
    steps:
        档位预算曲线，如 ``[10, 20, 40]``。必须非空、有限、非负且单调
        不减。曲线本身的结构性问题抛 :class:`InvalidStepCurveError`，
        某个预算值非法抛 :class:`InvalidBudgetError`，二者可区分。
    packet:
        每个时间包的时长（默认 1.0）。
    cost:
        每刷出一个怪物消耗的预算（默认 1.0），用于整除关系。
    """

    def __init__(self, steps, packet=1.0, cost=1.0):
        # ---- 第一层：档数曲线结构校验（与预算值错误区分）----
        if steps is None or isinstance(steps, (str, bytes, bytearray)):
            raise InvalidStepCurveError(
                "非法档数曲线 / invalid step curve: steps 必须是非空的数值序列，"
                "收到 {!r}".format(steps)
            )
        try:
            raw_steps = list(steps)
        except TypeError:
            raise InvalidStepCurveError(
                "非法档数曲线 / invalid step curve: steps 必须是可迭代的档位预算"
                "序列，收到 {!r}".format(steps)
            )
        if len(raw_steps) == 0:
            raise InvalidStepCurveError(
                "非法档数曲线 / invalid step curve: 档位曲线为空，至少需要一个"
                "时间包/档位"
            )

        # ---- 第二层：逐个预算值校验（负数/NaN/非数值归入非法预算）----
        budgets = [_finite_nonneg_budget(item, i) for i, item in enumerate(raw_steps)]

        # ---- 第三层：阶梯必须单调不减，不得回退 ----
        for i in range(len(budgets) - 1):
            if budgets[i] > budgets[i + 1]:
                raise InvalidStepCurveError(
                    "非法档数曲线 / invalid step curve: 档位预算必须逐档单调不减、"
                    "不得回退，第 {} 档预算 {} 大于第 {} 档预算 {}".format(
                        i, budgets[i], i + 1, budgets[i + 1]
                    )
                )

        self._budgets = tuple(budgets)
        self._tier_count = len(budgets)
        self._packet = _positive_finite(packet, "packet")
        self._cost = _positive_finite(cost, "cost")

        # ---- 运行时台账（确定性、无随机、无时钟）----
        self._granted = 0.0      # 已逐档发放的预算总量
        self._consumed = 0.0     # 刷怪累计消耗预算
        self._spawned = 0        # 累计刷怪数（int）
        self._grant_upto = -1    # 已发放到的最高档下标
        self._peak_tier = 0      # 刷新过程中到达过的最高档（高水位，不回退）

    # ------------------------------------------------------------------
    # 时间与分档（纯函数部分）
    # ------------------------------------------------------------------
    @staticmethod
    def _valid_time(t):
        try:
            tv = float(t)
        except (TypeError, ValueError, OverflowError):
            raise ValueError("非法时间 t: {!r} 不是数值".format(t))
        if not math.isfinite(tv):
            raise ValueError("非法时间 t: {!r} 必须是有限数（NaN/无穷不可）".format(t))
        if tv < 0.0:
            raise ValueError("非法时间 t: 时间不能为负，收到 {}".format(tv))
        return tv

    def _tier_index(self, tv):
        """已校验时间 -> 档位下标；单调不减，末档封顶。"""
        scaled = tv / self._packet
        k = int(math.floor(scaled + _EPS))
        if k < 0:
            return 0
        if k >= self._tier_count:
            return self._tier_count - 1
        return k

    def tier(self, t):
        """返回时刻 ``t`` 所在时间包的档位（``int``）。

        对 t 单调不减；曲线有 n 档时取值范围为 ``0..n-1``，越过最后一个
        时间包后停在最高档。
        """
        return int(self._tier_index(self._valid_time(t)))

    def budget(self, t):
        """返回时刻 ``t`` 所在档位的解析式预算（``float``）。

        即曲线值 ``steps[tier(t)]``，不依赖任何刷新状态，与解析式严格
        一致（误差 0）。
        """
        return float(self._budgets[self._tier_index(self._valid_time(t))])

    # ------------------------------------------------------------------
    # 刷新 / 刷怪 / 滚存台账
    # ------------------------------------------------------------------
    def spawn(self, t):
        """在时刻 ``t`` 执行一次刷新，返回本次刷怪数（``int``）。

        刷新会把时间推进到 ``t`` 所覆盖的各档预算逐档入账；预算池中的
        全部可用预算（含此前滚存的零头）按每怪 ``cost`` 做整除分配，
        商为刷怪数，余数继续滚存。同一调用序列在全新实例上结果确定。
        """
        tv = self._valid_time(t)
        k = self._tier_index(tv)

        # 逐档发放尚未入账的预算（每档恰好一次）；跨档时旧池余额即滚存。
        while self._grant_upto < k:
            self._grant_upto += 1
            self._granted += self._budgets[self._grant_upto]

        if k > self._peak_tier:
            self._peak_tier = k

        # 可用预算 = 已发放 - 已消耗（台账单一恒等式，保证总量守恒）。
        available = self._granted - self._consumed
        if available < 0.0:
            # 仅可能来自浮点舍入；题面容差 1e-12，归零处理。
            if available > -_EPS:
                available = 0.0
            else:
                raise RuntimeError("预算台账出现负余额: {}".format(available))

        # 整除关系：n = floor(available / cost)。
        n = int(math.floor(available / self._cost + _EPS))
        if n < 0:
            n = 0
        # 浮点舍入防护：扣除额不得明显超过可用预算。
        while n > 0 and n * self._cost > available + _EPS:
            n -= 1

        self._consumed += n * self._cost
        self._spawned += n
        return int(n)

    def carried(self):
        """当前滚存/未用完的预算（``float``）。

        恒等于 ``granted() - consumed()``；未执行过刷新的新实例为 0.0。
        """
        return float(self._granted - self._consumed)

    # ------------------------------------------------------------------
    # 可观测性 / 复核辅助方法（供严格校验与外部探针使用）
    # ------------------------------------------------------------------
    def ladder(self):
        """返回档位预算曲线（tuple[float, ...]）。"""
        return self._budgets

    def packet(self):
        """返回时间包时长（float）。"""
        return float(self._packet)

    def unit_cost(self):
        """返回单个怪物的预算消耗（float），即整除关系中的除数。"""
        return float(self._cost)

    def granted(self):
        """已发放预算总量（float）。"""
        return float(self._granted)

    def consumed(self):
        """刷怪累计消耗预算总量（float）。"""
        return float(self._consumed)

    def spawned_total(self):
        """累计刷怪总数（int）。"""
        return int(self._spawned)

    def peak_tier(self):
        """刷新过程中到达过的最高档位高水位（int，只增不减）。"""
        return int(self._peak_tier)

    def reset(self):
        """清空刷新台账，回到构造后的初始状态（曲线配置保留）。"""
        self._granted = 0.0
        self._consumed = 0.0
        self._spawned = 0
        self._grant_upto = -1
        self._peak_tier = 0
        return self

    # “刷新”是 spawn 的同义入口（题面“10 万次刷新”）。
    refresh = spawn

    def __repr__(self):
        return "SpawnEscalate(steps={!r}, packet={!r}, cost={!r})".format(
            list(self._budgets), self._packet, self._cost
        )
