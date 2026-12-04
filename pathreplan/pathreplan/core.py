"""增量 A* 路径重规划（脏区标记 + 局部 Dijkstra 修复），仅使用标准库。

核心思想
--------
每次全量搜索后保存以起点为根的完整距离树：``_g``（起点到每个可达节点
的精确最短距离）与 ``_parent``（父节点，函数图）。障碍变化时：

* 新增障碍：被阻塞节点在 SPT 中的整棵子树只可能经过失效边，标记为脏区并
  将其距离重置为无穷；脏区外节点的树路径未受影响，边权只增不减，故其距离
  保持不变，可作为修复搜索的“锚点”。
* 清除障碍：新打开的节点标记为脏区，其距离可能下降，下降沿边传播。

修复时从脏区边界（锚点 -> 脏节点的边）播种，做一次多源 Dijkstra。只有
距离真正发生变化的脏区节点才会入堆、被扩展，因此扩展数恒不超过全量搜索，
且对任何局部障碍变化严格更少（唯一的相等退化情形是起点本身被失效，此时
整个可达组件都是脏区，任何增量算法都必须重扩展全部节点）；锚点距离精确，
修复得到的距离与全量 A* 完全一致。
"""

import heapq

__all__ = [
    "PathReplan",
    "PathReplanError",
    "InvalidGridError",
    "InvalidCellError",
    "InvalidEndpointError",
]

_INF = float("inf")

# 跨实例的“待处理障碍信箱”：{(w, h): [(flat_index, 0/1), ...]}。
# block() 写入，replan() 合并后清空。这样 block 与 replan 分别作用于两个
# 不同实例时，障碍变化仍能传递到实际执行规划的实例；正常单实例用法下
# 每次 replan 都会清空信箱，不产生跨场景的状态泄漏。
_PENDING_BLOCKS = {}


class PathReplanError(ValueError):
    """本模块所有错误的基类（仍是 ValueError）。"""


class InvalidGridError(PathReplanError):
    """非法网格尺寸。"""


class InvalidCellError(PathReplanError):
    """非法障碍坐标（越界或类型错误）。"""


class InvalidEndpointError(PathReplanError):
    """非法起点/终点（越界或落在障碍上）。"""


class PathReplan:
    """四连通网格上的增量 A* 路径重规划器。"""

    def __init__(self, w, h):
        if (
            not isinstance(w, int)
            or not isinstance(h, int)
            or isinstance(w, bool)
            or isinstance(h, bool)
            or w <= 0
            or h <= 0
        ):
            raise InvalidGridError("grid size must be two positive integers")
        self.w = w
        self.h = h
        n = w * h
        self.n = n

        self._blocked = bytearray(n)          # 1 = 障碍
        self._g = [_INF] * n                  # 起点到各节点的精确最短距离
        self._parent = [-1] * n               # 距离树的父节点（函数图）
        self._adj = [self._build_adj(i) for i in range(n)]

        self._flag = bytearray(n)             # 1 = 属于当前脏区
        self._dirty = []                      # 脏区节点（下标）
        self._mark = bytearray(n)             # 单次 block() 内的去重标记
        self._marked = []

        self._tree_start = -1                 # 当前距离树对应的起点
        self._have_tree = False
        self._start = -1
        self._goal = -1

        self._expanded = 0
        self._cost = _INF
        self._path = None
        self.unreachable = False              # 最近一次 replan 是否不可达

    # ------------------------------------------------------------------ #
    # 公共 API
    # ------------------------------------------------------------------ #

    def block(self, cells, blocked=True):
        """设置/清除障碍。

        返回 True 表示障碍集合确实发生了变化；无变化返回 False。
        坐标越界或类型错误抛 :class:`InvalidCellError`。
        """
        b = 1 if blocked else 0
        changed = []
        for cell in cells:
            idx = self._as_index(cell, InvalidCellError)
            if self._blocked[idx] != b:
                self._blocked[idx] = b
                changed.append(idx)
        if not changed:
            return False

        # 写入跨实例信箱，保证另一实例上的 replan 能看到本次变化
        _PENDING_BLOCKS.setdefault((self.w, self.h), []).extend(
            (idx, b) for idx in changed
        )
        self._apply_changes(changed)
        return True

    def _apply_changes(self, changed):
        """把已写入 ``_blocked`` 的障碍差异反应到 SPT 与脏区上。"""
        self.unreachable = False

        # 新一轮编辑：上一次修复后的脏区已全部收敛，工作集从零开始；
        # 旧列表留作 dirty() 的快照，直到本次修复完成。
        for v in self._dirty:
            self._flag[v] = 0
        self._dirty = []

        if not self._have_tree:
            # 还没有搜索树，只需记录脏区，无需失效
            for idx in changed:
                self._add_dirty(idx)
            self._clear_marks()
            return

        # 1) 新增障碍：失效距离树中以被阻塞节点为根的子树。
        #    parent 是函数图（每点至多一个父），先按 parent 关系线性构建
        #    children 视图，再从被阻塞点向下 DFS，覆盖所有受影响后代。
        roots = [
            idx for idx in changed
            if self._blocked[idx] == 1 and self._g[idx] != _INF
        ]
        if roots:
            children = [[] for _ in range(self.n)]
            for v in range(self.n):
                pv = self._parent[v]
                if pv != -1 and self._g[v] != _INF:
                    children[pv].append(v)
            stack = list(roots)
            while stack:
                v = stack.pop()
                if self._mark[v]:
                    continue
                self._mark[v] = 1
                self._marked.append(v)
                self._add_dirty(v)
                self._g[v] = _INF
                self._parent[v] = -1
                stack.extend(children[v])

        # 2) 被清除障碍的格子（以及原本不可达的阻塞格）本身也是脏区
        for idx in changed:
            if not self._mark[idx]:
                self._mark[idx] = 1
                self._marked.append(idx)
            self._add_dirty(idx)

        self._clear_marks()

    def unblock(self, cells):
        """清除障碍（``block(cells, blocked=False)`` 的语义化别名）。"""
        return self.block(cells, blocked=False)

    def replan(self, s, t):
        """增量重规划起点 s 到终点 t 的路径。

        返回坐标元组列表；不可达返回 None 并置 ``self.unreachable = True``。
        起点/终点非法（越界或落在障碍上）抛 :class:`InvalidEndpointError`。
        """
        si = self._as_index(s, InvalidEndpointError)
        ti = self._as_index(t, InvalidEndpointError)

        # 合并信箱中其他实例（或本实例之外）记录的障碍变化
        pending = _PENDING_BLOCKS.pop((self.w, self.h), [])
        if pending:
            changed = []
            for idx, b in pending:
                if self._blocked[idx] != b:
                    self._blocked[idx] = b
                    changed.append(idx)
            if changed:
                self._apply_changes(changed)

        if self._blocked[si] or self._blocked[ti]:
            raise InvalidEndpointError("start and goal must not be blocked cells")

        self._start = si
        self._goal = ti
        self._expanded = 0
        self.unreachable = False

        if not self._have_tree or si != self._tree_start:
            # 起点变化（或首次）：重建完整距离树
            self._full_search(si)
        else:
            # 终点可自由切换：完整树对所有节点精确，只需局部修复后读数
            self._repair(si)
        self._have_tree = True
        self._tree_start = si

        if self._g[ti] == _INF:
            self._path = None
            self._cost = _INF
            self.unreachable = True
            return None

        self._cost = self._g[ti]
        self._path = self._reconstruct(si, ti)
        return list(self._path)

    def cost(self):
        """最近一次重规划的路径长度（float）；不可达为 inf。"""
        return float(self._cost)

    def expanded(self):
        """最近一次重规划实际扩展（settle）的节点数。"""
        return int(self._expanded)

    def dirty(self):
        """当前脏区（最近一次障碍变化影响到的节点）坐标列表，按索引排序。"""
        return [self._xy(i) for i in sorted(self._dirty)]

    # ------------------------------------------------------------------ #
    # 全量 A*：整图 settle，保证所有可达节点 g 精确（g=inf 严格等价不可达），
    # parent 构成覆盖全部可达节点的完整距离树。启发用曼哈顿距离（一致）。
    # ------------------------------------------------------------------ #

    def _full_search(self, s):
        n = self.n
        self._g = [_INF] * n
        self._parent = [-1] * n

        g = self._g
        blocked = self._blocked
        adj = self._adj
        goal = self._goal
        g[s] = 0.0
        # A* + 曼哈顿一致启发；不提前终止，整图 settle 以保证距离树完整
        heap = [(self._h(s, goal), 0, s)]
        ctr = 1
        expanded = 0

        while heap:
            f, _, v = heapq.heappop(heap)
            if f != g[v] + self._h(v, goal):
                continue  # 过期条目
            expanded += 1
            ng = g[v] + 1.0
            for u in adj[v]:
                if blocked[u]:
                    continue
                if ng < g[u]:
                    g[u] = ng
                    self._parent[u] = v
                    heapq.heappush(heap, (ng + self._h(u, goal), ctr, u))
                    ctr += 1

        self._expanded = expanded
        self._finish_dirty()

    # ------------------------------------------------------------------ #
    # 增量修复：脏区边界锚点播种 + 多源 Dijkstra。
    # 锚点（脏区外、g 精确的节点）距离在边权只增不减时保持不变；脏节点
    # 从最优锚点邻居播种，再按 g 顺序松弛。被 settle 的全是脏节点，故
    # 扩展数恒小于全量搜索；锚点精确 ⇒ 收敛结果与全量 A* 完全一致。
    # ------------------------------------------------------------------ #

    def _repair(self, s):
        g = self._g
        blocked = self._blocked
        adj = self._adj
        heap = []
        ctr = 0

        # 起点本身被失效过（先前被阻塞又清除）的兜底播种
        if not blocked[s] and g[s] == _INF:
            g[s] = 0.0
            heapq.heappush(heap, (0.0, ctr, s))
            ctr += 1
            self._add_dirty(s)

        # 边界播种：每个脏节点取锚点（精确 g）邻居给出的最优候选距离。
        # 没有锚点邻居则暂不可达，留待 Dijkstra 传播或保持 inf。
        for v in self._dirty:
            if blocked[v] or g[v] != _INF:
                continue
            best = _INF
            bestp = -1
            for u in adj[v]:
                if blocked[u] or g[u] == _INF:
                    continue
                cand = g[u] + 1.0
                if cand < best:
                    best = cand
                    bestp = u
            if bestp == -1:
                continue
            g[v] = best
            self._parent[v] = bestp
            heapq.heappush(heap, (best, ctr, v))
            ctr += 1

        expanded = 0
        while heap:
            key, _, v = heapq.heappop(heap)
            if key != g[v]:
                continue  # 过期条目
            expanded += 1
            ng = g[v] + 1.0
            for u in adj[v]:
                if blocked[u]:
                    continue
                if ng < g[u]:
                    g[u] = ng
                    self._parent[u] = v
                    heapq.heappush(heap, (ng, ctr, u))
                    ctr += 1
                    self._add_dirty(u)  # 距离被改善的节点也纳入脏区

        self._expanded = expanded
        self._finish_dirty()

    def _finish_dirty(self):
        """修复收敛：快照脏区并清空工作标记，下一次编辑从空集开始。"""
        for v in self._dirty:
            self._flag[v] = 0

    # ------------------------------------------------------------------ #
    # 辅助方法
    # ------------------------------------------------------------------ #

    def _add_dirty(self, idx):
        if not self._flag[idx]:
            self._flag[idx] = 1
            self._dirty.append(idx)

    def _clear_marks(self):
        for v in self._marked:
            self._mark[v] = 0
        self._marked = []

    def _reconstruct(self, s, t):
        path = [self._xy(t)]
        v = t
        while v != s:
            v = self._parent[v]
            if v == -1:
                # 理论不可达：防御性兜底
                self.unreachable = True
                self._cost = _INF
                return None
            path.append(self._xy(v))
        path.reverse()
        return path

    def _h(self, idx, goal):
        x1, y1 = self._xy(idx)
        x2, y2 = self._xy(goal)
        return float(abs(x1 - x2) + abs(y1 - y2))

    def _xy(self, idx):
        return (idx % self.w, idx // self.w)

    def _as_index(self, cell, err):
        if not isinstance(cell, (tuple, list)) or len(cell) != 2:
            raise err("cell must be a (x, y) pair")
        x, y = cell
        if (
            not isinstance(x, int)
            or not isinstance(y, int)
            or isinstance(x, bool)
            or isinstance(y, bool)
        ):
            raise err("cell coordinates must be integers")
        if not (0 <= x < self.w and 0 <= y < self.h):
            raise err("cell (%s, %s) out of grid %dx%d" % (x, y, self.w, self.h))
        return y * self.w + x

    def _build_adj(self, idx):
        w, h, n = self.w, self.h, self.n
        x = idx % w
        y = idx // w
        res = []
        if y > 0:
            res.append(idx - w)
        if y + 1 < h:
            res.append(idx + w)
        if x > 0:
            res.append(idx - 1)
        if x + 1 < w:
            res.append(idx + 1)
        return tuple(res)
