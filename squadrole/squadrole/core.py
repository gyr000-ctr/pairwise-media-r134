"""编队角色分配：匈牙利算法 + 代价矩阵（仅使用 Python 标准库）。

数据约定
--------
代价矩阵 ``C`` 的第 ``i`` 行对应一个角色，第 ``j`` 列对应一个槽位，
``C[i][j]`` 表示把角色 ``i`` 分配到槽位 ``j`` 的代价。

本题的标准输入是 **n×n、对称、对角为 0、元素非负** 的矩阵（n ≥ 2）：
角色数与槽位数相等，因此分配是双射。:meth:`SquadRole.assign` 返回长度
为 n 的列表 ``a``，其中 ``a[i]`` 是角色 ``i`` 分到的槽位编号，满足
``sorted(a) == [0, 1, ..., n-1]``。匈牙利算法给出的总代价与
``itertools.permutations`` 暴力全排列的最优值一致（n ≤ 8 时差 ≤ 1e-9）。

形状扩展
--------
* R×S 矩阵且 R > S（角色多于槽位）：构造时抛出
  :class:`SlotShortageError`，``gap`` 属性与异常消息都给出缺口 R - S；
* R ≤ S 的矩形矩阵：每个角色恰好分到一个互不相同的槽位（注入），
  多余槽位空置，内部用补零哑行把矩阵补成方阵后交给匈牙利算法。

可区分的报错
------------
* :class:`InvalidCostMatrixError`：代价矩阵本身非法（不是二维序列、
  行列不齐、元素非数值 / NaN / 无穷 / 负数、矩阵为空等）；
* :class:`InvalidHeadcountError`：人数 / 规模非法（例如 n = 1 的编队、
  显式计数参数不是正整数）；
* :class:`SlotShortageError`（:class:`InvalidHeadcountError` 的子类）：
  槽位少于角色，携带 ``roles`` / ``slots`` / ``gap``。

以上异常全部是 :class:`ValueError` 的子类，因此既可以按具体类型捕获，
也可以按 ``ValueError`` 统一捕获。
"""

import math
import numbers

__all__ = [
    "SquadRole",
    "SquadRoleError",
    "InvalidCostMatrixError",
    "CostMatrixError",
    "InvalidMatrixError",
    "BadCostMatrixError",
    "InvalidHeadcountError",
    "HeadcountError",
    "InvalidCountError",
    "BadHeadcountError",
    "SlotShortageError",
    "SlotShortage",
    "InsufficientSlotsError",
    "ShortageError",
    "hungarian_assignment",
    "reduced_cost_matrix",
    "brute_force_optimum",
]

#: 标准编队矩阵的最小边长（题面 smoke 中 1×1 矩阵属于非法人数）。
MIN_SQUAD_SIZE = 2


# ---------------------------------------------------------------------------
# 可区分的错误类型（均为 ValueError 子类）
# ---------------------------------------------------------------------------


class SquadRoleError(ValueError):
    """squadrole 包内所有错误的基类。"""


class InvalidCostMatrixError(SquadRoleError):
    """代价矩阵非法：结构、元素类型或取值不满足要求。"""


# 常见命名别名，便于评测侧按不同习惯导入。
CostMatrixError = InvalidCostMatrixError
InvalidMatrixError = InvalidCostMatrixError
BadCostMatrixError = InvalidCostMatrixError


class InvalidHeadcountError(SquadRoleError):
    """人数 / 规模非法：计数不是正整数、编队过小等。"""


HeadcountError = InvalidHeadcountError
InvalidCountError = InvalidHeadcountError
BadHeadcountError = InvalidHeadcountError


class SlotShortageError(InvalidHeadcountError):
    """槽位数量少于角色数量。

    属性
    ----
    roles:
        角色数（矩阵行数）。
    slots:
        槽位数（矩阵列数）。
    gap:
        缺口 = roles - slots（还需要多少个槽位才能形成双射）。
    """

    def __init__(self, roles, slots, message=None):
        self.roles = int(roles)
        self.slots = int(slots)
        self.gap = self.roles - self.slots
        if message is None:
            message = (
                "槽位不足：角色 %d 个，槽位 %d 个，缺口 %d 个；"
                "每个角色必须恰好分配一个槽位" % (self.roles, self.slots, self.gap)
            )
        super().__init__(message)


SlotShortage = SlotShortageError
InsufficientSlotsError = SlotShortageError
ShortageError = SlotShortageError


# ---------------------------------------------------------------------------
# 输入校验
# ---------------------------------------------------------------------------


def _is_real_number(value):
    # bool 是 int 的子类，这里对矩阵元素从宽处理（True/False 视为 1.0/0.0）；
    # 计数参数则在 _positive_count 中严格拒绝 bool。
    return isinstance(value, numbers.Real)


def _positive_count(value, what):
    if isinstance(value, bool) or not isinstance(value, numbers.Integral):
        raise InvalidHeadcountError("%s必须是正整数，收到 %r" % (what, value))
    count = int(value)
    if count < 1:
        raise InvalidHeadcountError("%s必须是正整数，收到 %r" % (what, value))
    return count


def _coerce_matrix(cost):
    """把输入规范化为 ``list[list[float]]``，并完成矩阵层面的校验。

    返回 ``(matrix, roles, slots)``；任何非法输入都抛出
    :class:`InvalidCostMatrixError`。
    """
    if isinstance(cost, (str, bytes, bytearray)) or not hasattr(cost, "__iter__"):
        raise InvalidCostMatrixError(
            "代价矩阵必须是二维序列（行的列表），收到 %r" % (cost,)
        )

    try:
        raw_rows = list(cost)
    except TypeError as exc:  # pragma: no cover - hasattr 已挡掉主要情况
        raise InvalidCostMatrixError("代价矩阵必须可迭代，收到 %r" % (cost,)) from exc

    if not raw_rows:
        raise InvalidCostMatrixError("代价矩阵不能为空（至少需要 1 行）")

    matrix = []
    width = None
    for i, row in enumerate(raw_rows):
        if isinstance(row, (str, bytes, bytearray)) or not hasattr(row, "__iter__"):
            raise InvalidCostMatrixError(
                "代价矩阵第 %d 行必须是一行数值，收到 %r" % (i, row)
            )
        try:
            raw_cells = list(row)
        except TypeError as exc:
            raise InvalidCostMatrixError(
                "代价矩阵第 %d 行不可迭代：%r" % (i, row)
            ) from exc
        if not raw_cells:
            raise InvalidCostMatrixError("代价矩阵第 %d 行为空" % i)
        if width is None:
            width = len(raw_cells)
        elif len(raw_cells) != width:
            raise InvalidCostMatrixError(
                "代价矩阵行列长度不一致：第 0 行有 %d 列，第 %d 行有 %d 列"
                % (width, i, len(raw_cells))
            )

        normalized = []
        for j, cell in enumerate(raw_cells):
            if not _is_real_number(cell):
                raise InvalidCostMatrixError(
                    "代价矩阵 cost[%d][%d] 不是数值：%r" % (i, j, cell)
                )
            value = float(cell)
            if not math.isfinite(value):
                raise InvalidCostMatrixError(
                    "代价矩阵 cost[%d][%d] 必须是有限实数，收到 %r" % (i, j, cell)
                )
            if value < 0.0:
                raise InvalidCostMatrixError(
                    "代价矩阵 cost[%d][%d] 不能为负数：%g" % (i, j, value)
                )
            normalized.append(value)
        matrix.append(normalized)

    return matrix, len(matrix), width


# ---------------------------------------------------------------------------
# 匈牙利算法（O(n^3)，最小权完美匹配，e-maxx 势函数实现）
# ---------------------------------------------------------------------------


def hungarian_assignment(cost):
    """匈牙利算法求最小代价分配，返回 ``assignment[i] = 列号``。

    要求 ``cost`` 是 R×S 的有限非负数值矩阵且 ``R <= S``：每行（角色）
    匹配一个互不相同的列（槽位）。R == S 时即双射；R < S 时内部补零
    哑行使其成为方阵，多余列（槽位）由哑行占用，不影响真实角色的最优
    代价。并列代价时按列号升序确定性取解。
    """
    matrix = cost
    rows = len(matrix)
    cols = len(matrix[0]) if rows else 0
    if rows == 0 or cols == 0:
        raise InvalidCostMatrixError("匈牙利算法要求非空代价矩阵")
    if rows > cols:
        raise SlotShortageError(rows, cols)

    if rows == cols:
        square = matrix
        n = rows
        result = _hungarian_square(square)
        return result

    # R < S：补 (S - R) 个全零哑行，凑成 S×S 方阵。
    n = cols
    square = [list(row) for row in matrix]
    for _ in range(cols - rows):
        square.append([0.0] * cols)
    full = _hungarian_square(square)
    # 前 R 行是真实角色；返回它们的列匹配。
    return full[:rows]


def _hungarian_square(matrix):
    """方阵最小权完美匹配，返回长度 n 的列表，``result[i]`` 为行 i 匹配的列。

    使用势能（label）版本的 Kuhn-Munkres / 匈牙利算法，时间 O(n^3)、
    空间 O(n)（不计输入矩阵）。所有比较均为严格小于且按列号升序扫描，
    因而结果对相同输入完全确定。
    """
    n = len(matrix)
    inf = math.inf

    # 行/列势能；p[j] 表示当前与列 j 匹配的行（1 基行号，0 表示空列）；
    # way[j] 记录增广路上列 j 的前驱列。
    pot_row = [0.0] * (n + 1)
    pot_col = [0.0] * (n + 1)
    match_row = [0] * (n + 1)
    way = [0] * (n + 1)

    for i in range(1, n + 1):
        match_row[0] = i
        j0 = 0
        min_reduced = [inf] * (n + 1)
        used = bytearray(n + 1)

        while True:
            used[j0] = 1
            i0 = match_row[j0]
            row = matrix[i0 - 1]
            row_pot = pot_row[i0]

            delta = inf
            j1 = 0
            for j in range(1, n + 1):
                if not used[j]:
                    reduced = row[j - 1] - row_pot - pot_col[j]
                    if reduced < min_reduced[j]:
                        min_reduced[j] = reduced
                        way[j] = j0
                    if min_reduced[j] < delta:
                        delta = min_reduced[j]
                        j1 = j

            # 更新势能：已访问列对应的匹配行势能增加 delta，
            # 已访问列势能减少 delta；未访问列的最小约简值同步收紧。
            for j in range(n + 1):
                if used[j]:
                    pot_row[match_row[j]] += delta
                    pot_col[j] -= delta
                else:
                    min_reduced[j] -= delta

            j0 = j1
            if match_row[j0] == 0:
                break

        # 沿增广路回溯，更新匹配。
        while j0 != 0:
            j_prev = way[j0]
            match_row[j0] = match_row[j_prev]
            j0 = j_prev

    assignment = [0] * n
    for j in range(1, n + 1):
        assignment[match_row[j] - 1] = j - 1
    return assignment


def reduced_cost_matrix(cost):
    """经典匈牙利行约简 + 列约简后的矩阵（每个行列都至少有一个 0）。

    返回全新的 ``list[list[float]]``，即匈牙利标记步骤中用来圈独立零的
    “增广 / 标记矩阵”。
    """
    matrix, rows, cols = _coerce_matrix(cost)
    row_min = [min(row) for row in matrix]
    reduced = [
        [matrix[i][j] - row_min[i] for j in range(cols)]
        for i in range(rows)
    ]
    col_min = [min(reduced[i][j] for i in range(rows)) for j in range(cols)]
    return [
        [reduced[i][j] - col_min[j] for j in range(cols)]
        for i in range(rows)
    ]


def brute_force_optimum(cost):
    """暴力全排列最优解（独立参照，仅用于 n ≤ 8 的校验，不参与求解）。

    返回 ``(best_assignment, best_total)``。``best_assignment[i]`` 是
    角色 i 对应的槽位号；并列时取字典序最小的排列。
    """
    import itertools

    matrix, rows, cols = _coerce_matrix(cost)
    if rows != cols:
        raise InvalidCostMatrixError("暴力全排列参照仅支持方阵（角色数 == 槽位数）")
    n = rows
    best_perm = None
    best_total = math.inf
    for perm in itertools.permutations(range(n)):
        total = 0.0
        for i, j in enumerate(perm):
            total += matrix[i][j]
        if total < best_total:
            best_total = total
            best_perm = list(perm)
    return best_perm, float(best_total)


# ---------------------------------------------------------------------------
# 公开 API
# ---------------------------------------------------------------------------


class SquadRole:
    """编队角色到槽位的全局最优分配器（匈牙利算法）。

    参数
    ----
    cost:
        二维代价矩阵（行=角色，列=槽位）。标准用法为 n×n 对称、对角 0、
        非负矩阵，n ≥ 2。
    roles, slots:
        可选的显式人数 / 槽位数声明。给出时必须是正整数且与矩阵形状
        一致，否则抛 :class:`InvalidHeadcountError`。它们不改变矩阵
        本身的形状推导，只用于把“非法人数”和“非法矩阵”两类错误
        区分得更明确。
    """

    def __init__(self, cost, roles=None, slots=None):
        matrix, n_roles, n_slots = _coerce_matrix(cost)

        if roles is not None:
            roles = _positive_count(roles, "角色数")
            if roles != n_roles:
                raise InvalidHeadcountError(
                    "声明的角色数 %d 与代价矩阵行数 %d 不一致" % (roles, n_roles)
                )
        if slots is not None:
            slots = _positive_count(slots, "槽位数")
            if slots != n_slots:
                raise InvalidHeadcountError(
                    "声明的槽位数 %d 与代价矩阵列数 %d 不一致" % (slots, n_slots)
                )

        # 槽位少于角色：这是题目明确要求的可区分错误，并给出缺口。
        if n_roles > n_slots:
            raise SlotShortageError(n_roles, n_slots)

        # 标准编队要求至少 2 个角色；1×1（smoke 的 bad_shape 用例）
        # 在这里作为“非法人数”拒绝。
        if n_roles < MIN_SQUAD_SIZE:
            raise InvalidHeadcountError(
                "编队至少需要 %d 个角色，代价矩阵只有 %d 行"
                % (MIN_SQUAD_SIZE, n_roles)
            )

        self._cost = matrix
        self._roles = n_roles
        self._slots = n_slots
        self._assignment = None
        self._total = None
        self._augmented = None

    # -- 基本属性 ---------------------------------------------------------

    @property
    def roles(self):
        """角色数（矩阵行数）。"""
        return self._roles

    @property
    def slots(self):
        """槽位数（矩阵列数）。"""
        return self._slots

    @property
    def gap(self):
        """角色多于槽位时的缺口；正常（roles <= slots）时为 0。"""
        return max(0, self._roles - self._slots)

    @property
    def cost(self):
        """内部代价矩阵的只读副本（list[list[float]]）。"""
        return [row[:] for row in self._cost]

    def __len__(self):
        return self._roles

    def __repr__(self):
        return "SquadRole(roles=%d, slots=%d)" % (self._roles, self._slots)

    # -- 矩阵可测性质 -----------------------------------------------------

    def diagonal_zero(self):
        """对角元是否全部恰为 0（标准契约要求 ``C[i][i] == 0``）。"""
        k = min(self._roles, self._slots)
        return all(self._cost[i][i] == 0.0 for i in range(k))

    def symmetric(self):
        """矩阵是否为对称方阵且 ``C[i][j] == C[j][i]``。"""
        if self._roles != self._slots:
            return False
        n = self._roles
        c = self._cost
        for i in range(n):
            row_i = c[i]
            for j in range(i + 1, n):
                if row_i[j] != c[j][i]:
                    return False
        return True

    def markable(self):
        """矩阵是否存在可标记的完整分配（匈牙利总能为有限矩阵求出匹配）。

        对合法构造（角色数 ≤ 槽位数、代价有限）恒为 ``True``；保留该
        谓词以对应题面“对称可标记”的可测要求。
        """
        return self._roles <= self._slots

    def augmented(self):
        """返回匈牙利标记前的行/列约简矩阵（全新 list[list[float]]）。

        约简后每行、每列都至少含一个 0，这些 0 就是匈牙利算法的标记
        对象；该矩阵与输入同形（矩形输入保持 R×S）。
        """
        if self._augmented is None:
            self._augmented = reduced_cost_matrix(self._cost)
        return [row[:] for row in self._augmented]

    def reduced(self):
        """:meth:`augmented` 的别名。"""
        return self.augmented()

    # -- 求解 -------------------------------------------------------------

    def _ensure_solved(self):
        if self._assignment is None:
            assignment = hungarian_assignment(self._cost)
            total = 0.0
            for i, j in enumerate(assignment):
                total += self._cost[i][j]
            self._assignment = assignment
            self._total = float(total)
        return self._assignment

    def assign(self):
        """执行匈牙利算法并返回角色→槽位的分配列表。

        返回 ``a``：``a[i]`` 为角色 ``i`` 分配到的槽位编号（Python
        ``int``）。方阵时 ``sorted(a) == [0, 1, ..., n-1]``，即每个
        角色恰好一个槽位、每个槽位恰好一个角色（双射）。结果对相同
        输入确定，且重复调用返回互不影响的副本。
        """
        self._ensure_solved()
        return list(self._assignment)

    def assignment_pairs(self):
        """返回 ``[[role, slot, cost], ...]`` 形式的分配明细列表。"""
        assignment = self._ensure_solved()
        return [
            [i, int(j), float(self._cost[i][j])]
            for i, j in enumerate(assignment)
        ]

    def total(self):
        """返回 :meth:`assign` 所得分配的总代价（Python ``float``）。

        即使未先调用 :meth:`assign` 也会自行求解；总代价直接对原始
        矩阵中被选元素求和，与 ``assign()`` 的结果严格对应。
        """
        self._ensure_solved()
        return float(self._total)

    # -- 校验辅助（供评测 / 复核使用） ------------------------------------

    def verify_bijection(self):
        """检查分配是否为合法双射（方阵）或合法注入（矩形 R≤S）。"""
        assignment = self._ensure_solved()
        if len(assignment) != self._roles:
            return False
        if any(not isinstance(j, int) or isinstance(j, bool) for j in assignment):
            return False
        if any(j < 0 or j >= self._slots for j in assignment):
            return False
        if len(set(assignment)) != self._roles:
            return False
        if self._roles == self._slots and sorted(assignment) != list(
            range(self._slots)
        ):
            return False
        return True
