"""threatfocus：滑动时间窗仇恨峰值 + 峰值保持 + 切换迟滞。

仅使用 Python 标准库。

语义约定（与题面约束及 tests/test_core.py 的场景用例一致）：

1. 每次 ``update(t, name, v)`` 记录一条仇恨观测 ``(t, name, v)``，
   其中 ``t`` 是帧时间、``name`` 是目标标识、``v`` 是非负仇恨值，
   并返回本次更新是否发生了目标切换（``bool``）。
2. 长度为 ``window`` 的滑动时间窗只保留满足 ``t_event >= t_now - window``
   的观测（闭区间左边界）；更早的观测随窗口滑动过期。每个目标的窗口
   仇恨峰值是其全部存活观测值的最大值，峰值随过期实时下降/消失。
3. 切换迟滞采用相对带宽：现任目标 ``cur`` 的窗口峰值为 ``p_cur`` 时，
   最强挑战者的峰值 ``p_chal`` 必须严格超过 ``p_cur * (1 + hyst)`` 才
   切换；带宽边界上与平局时保持现任目标。``hyst=0`` 退化为纯峰值
   取胜（平局守现任）。对同一条固定事件流，带宽越大切换阈值越高，
   切换次数关于带宽单调不增。
4. 目标身份是粘性的：从未更新时 ``target() is None``；一旦确立目标，
   即使其峰值随窗口过期、甚至整个窗口暂时没有存活峰值，``target()``
   仍保持当前目标，不会回到 ``None``，也不会在迟滞带内切换。
5. 非法窗口长度与非法迟滞带宽分别抛出互不相同的异常类型
   （``InvalidWindowError`` / ``InvalidHysteresisError``，均为
   ``ValueError`` 子类），调用方可以按类型或消息区分。

性能：全局事件队列负责按时间过期，每个目标维护一个单调递减双端队列
维护峰值，插入与过期摊还 O(1)；单次更新的决策只扫描当前仍有存活
峰值的目标，10 万次更新在常规目标数量下远低于 400 ms 预算。
"""

from collections import deque
import math

__all__ = [
    "ThreatFocus",
    "ThreatFocusError",
    "InvalidWindowError",
    "InvalidHysteresisError",
    "InvalidObservationError",
    "WindowError",
    "HysteresisError",
    "brute_force_focus",
]


class ThreatFocusError(ValueError):
    """threatfocus 所有参数/状态错误的基类（同时是 ValueError）。"""


class InvalidWindowError(ThreatFocusError):
    """滑动窗口长度非法（非有限实数或 <= 0）。"""


class InvalidHysteresisError(ThreatFocusError):
    """迟滞带宽非法（非有限实数或 < 0）。"""


class InvalidObservationError(ThreatFocusError):
    """更新观测非法（时间/目标名/仇恨值不合法）。"""


# 便于调用方按直觉命名导入的别名。
WindowError = InvalidWindowError
HysteresisError = InvalidHysteresisError


def _finite_float(value, what, error_type):
    """把 ``value`` 校验并转成有限 float；否则抛 ``error_type``。

    ``bool`` 是 ``int`` 的子类，``True/False`` 会按 1.0/0.0 正常接受。
    """
    if not isinstance(value, (int, float)):
        raise error_type(f"{what}必须是数值，收到 {value!r}（{type(value).__name__}）")
    result = float(value)
    if not math.isfinite(result):
        raise error_type(f"{what}必须是有限实数，收到 {value!r}")
    return result


def _name_key(name):
    """目标名的确定性排序键：先按类型名再按字符串，避免跨类型比较报错。"""
    return (type(name).__name__, str(name))


def _hysteresis_threshold(current_peak, hyst):
    """现任峰值对应的切换阈值（相对带宽）。"""
    return float(current_peak) * (1.0 + float(hyst))


class ThreatFocus:
    """滑动窗口仇恨聚焦器。

    参数
    ----
    window:
        滑动时间窗长度（时间单位，必须是 > 0 的有限实数）。
    hyst:
        切换迟滞带宽（相对比例，必须是 >= 0 的有限实数；0 表示无迟滞）。
    """

    def __init__(self, window, hyst):
        w = _finite_float(window, "窗口长度 window", InvalidWindowError)
        if w <= 0.0:
            raise InvalidWindowError(
                f"窗口长度 window 必须为正数，收到 {window!r}（解析为 {w}）"
            )
        h = _finite_float(hyst, "迟滞带宽 hyst", InvalidHysteresisError)
        if h < 0.0:
            raise InvalidHysteresisError(
                f"迟滞带宽 hyst 必须非负，收到 {hyst!r}（解析为 {h}）"
            )

        self._window = w
        self._hyst = h

        self._now = None          # 最近一次 update 的时间（float）
        self._target = None       # 当前聚焦目标（None = 尚未确立）
        self._switch_count = 0    # 累计切换次数（首次确立目标不计切换）
        self._switch_log = []     # [(t, old, new, old_peak, new_peak), ...]

        # 全局原始事件队列：(eid, t, name, value)，按插入（帧时间）有序。
        self._events = deque()
        # 每个目标的单调峰值队列：deque[(eid, t, value)]，值从前到后严格递减，
        # 队首即该目标在窗口内的当前峰值。
        self._peak_queues = {}
        self._next_eid = 0

    # ------------------------------------------------------------------
    # 公共 API
    # ------------------------------------------------------------------

    def update(self, t, name, v):
        """处理一帧仇恨观测，返回本帧是否发生目标切换（``bool``）。

        非法 ``t``（非有限数）、非法 ``v``（负数/非有限数）或不可哈希的
        ``name`` 会抛出 :class:`InvalidObservationError`。
        """
        now = _finite_float(t, "时间 t", InvalidObservationError)
        value = _finite_float(v, "仇恨值 v", InvalidObservationError)
        if value < 0.0:
            raise InvalidObservationError(f"仇恨值 v 不能为负数，收到 {v!r}")
        try:
            hash(name)
        except TypeError as exc:
            raise InvalidObservationError(f"目标名 name 必须可哈希，收到 {name!r}") from exc

        self._now = now
        eid = self._next_eid
        self._next_eid += 1

        # 1) 记入全局事件队列。
        self._events.append((eid, now, name, value))

        # 2) 滑动过期：弹出所有早于窗口左边界的全局事件，
        #    并同步移除各目标单调峰值队列中对应的队首条目。
        cutoff = now - self._window
        events = self._events
        while events and events[0][1] < cutoff:
            expired_eid, _expired_t, expired_name, _expired_v = events.popleft()
            queue = self._peak_queues.get(expired_name)
            if queue is not None and queue and queue[0][0] == expired_eid:
                queue.popleft()
                if not queue:
                    del self._peak_queues[expired_name]

        # 3) 插入该目标的单调峰值队列：淘汰队尾所有 <= 新值的条目
        #    （更新且不更小的值在峰值意义上完全覆盖旧条目，且过期更晚）。
        queue = self._peak_queues.get(name)
        if queue is None:
            queue = deque()
            self._peak_queues[name] = queue
        while queue and queue[-1][2] <= value:
            queue.pop()
        queue.append((eid, now, value))

        # 4) 依据当前窗口峰值与迟滞带决定是否切换。
        return self._select(now, name)

    def target(self):
        """返回当前聚焦目标名；从未更新过时返回 ``None``。"""
        return self._target

    def peak(self, name):
        """返回 ``name`` 在当前滑动窗口内的仇恨峰值（``float``）。

        该目标没有存活观测（从未出现或已全部过期）时返回 ``0.0``。
        """
        queue = self._peak_queues.get(name)
        if not queue:
            return 0.0
        return float(queue[0][2])

    def peaks(self):
        """返回当前所有仍有存活峰值的目标的 ``{name: peak}`` 快照（dict）。"""
        return {name: float(queue[0][2]) for name, queue in self._peak_queues.items() if queue}

    def switches(self):
        """返回累计目标切换次数（``int``；首次确立目标不计）。"""
        return int(self._switch_count)

    def switch_events(self):
        """返回切换记录列表，每项为 ``(t, old, new)`` 的副本。"""
        return [(t, old, new) for (t, old, new, _op, _np) in self._switch_log]

    def switch_records(self):
        """返回完整切换记录 ``[(t, old, new, old_peak, new_peak), ...]``。"""
        return list(self._switch_log)

    @property
    def window_length(self):
        """配置的滑动窗口长度（float）。"""
        return self._window

    @property
    def hysteresis(self):
        """配置的迟滞带宽（相对比例，float）。"""
        return self._hyst

    # ------------------------------------------------------------------
    # 内部决策
    # ------------------------------------------------------------------

    def _select(self, now, first_name):
        queues = self._peak_queues

        if self._target is None:
            # 第一次观测确立初始目标（全新实例中窗口里只有本次目标）。
            self._target = first_name
            return False

        current = self._target
        current_queue = queues.get(current)
        current_peak = current_queue[0][2] if current_queue else 0.0

        # 单遍扫描：同时取现任峰值与最强挑战者。挑战者排除现任；
        # 峰值最大，平局按目标名排序键确定性升序。
        challenger = None
        challenger_peak = None
        challenger_key = None
        for cname, queue in queues.items():
            if cname == current:
                continue
            peak_value = queue[0][2]
            if challenger is None:
                challenger, challenger_peak = cname, peak_value
                challenger_key = _name_key(cname)
            elif peak_value > challenger_peak or (
                peak_value == challenger_peak and _name_key(cname) < challenger_key
            ):
                challenger, challenger_peak = cname, peak_value
                challenger_key = _name_key(cname)

        # 没有挑战者（窗口中只剩现任）：保持当前目标。
        if challenger is None:
            return False

        threshold = _hysteresis_threshold(current_peak, self._hyst)
        if challenger_peak > threshold:
            self._switch_log.append(
                (now, current, challenger, float(current_peak), float(challenger_peak))
            )
            self._switch_count += 1
            self._target = challenger
            return True

        return False

    @staticmethod
    def _argmax(peaks):
        """峰值最大者；平局按目标名排序键最小者（确定性）。"""
        best_name = None
        best_peak = None
        for name, peak_value in peaks.items():
            if best_name is None or peak_value > best_peak or (
                peak_value == best_peak and _name_key(name) < _name_key(best_name)
            ):
                best_name, best_peak = name, peak_value
        return best_name


def brute_force_focus(observations, window, hyst):
    """逐帧暴力判定参照实现（独立于 :class:`ThreatFocus` 的增量结构）。

    ``observations`` 是按帧顺序排列的 ``(t, name, v)`` 可迭代对象。
    对每一帧，都从截至该帧的全部观测里全量扫描、按
    ``t_event >= t_now - window`` 过滤并重算每个目标的窗口峰值，
    然后套用与 :class:`ThreatFocus` 完全相同的相对迟滞规则。

    返回每一帧的记录列表，每项为
    ``(t, target, switched, peaks)``，其中 ``peaks`` 是该帧峰值 dict。
    该函数是题面“切换事件与逐帧暴力判定一致”的可执行参照。
    """
    window_f = _finite_float(window, "窗口长度 window", InvalidWindowError)
    if window_f <= 0.0:
        raise InvalidWindowError(f"窗口长度 window 必须为正数，收到 {window!r}")
    hyst_f = _finite_float(hyst, "迟滞带宽 hyst", InvalidHysteresisError)
    if hyst_f < 0.0:
        raise InvalidHysteresisError(f"迟滞带宽 hyst 必须非负，收到 {hyst!r}")

    records = []
    target = None
    history = []  # 全量观测 (t, name, v)
    for t, name, v in observations:
        now = _finite_float(t, "时间 t", InvalidObservationError)
        value = _finite_float(v, "仇恨值 v", InvalidObservationError)
        if value < 0.0:
            raise InvalidObservationError(f"仇恨值 v 不能为负数，收到 {v!r}")
        history.append((now, name, value))

        cutoff = now - window_f
        peaks = {}
        for et, ename, ev in history:
            if et >= cutoff:
                if ev > peaks.get(ename, 0.0):
                    peaks[ename] = ev

        switched = False
        if target is None:
            target = ThreatFocus._argmax(peaks)
        else:
            current_peak = peaks.get(target, 0.0)
            challenger = None
            challenger_peak = None
            for cname, cpeak in peaks.items():
                if cname == target:
                    continue
                if challenger is None:
                    challenger, challenger_peak = cname, cpeak
                elif cpeak > challenger_peak or (
                    cpeak == challenger_peak and _name_key(cname) < _name_key(challenger)
                ):
                    challenger, challenger_peak = cname, cpeak
            if challenger is not None and challenger_peak > _hysteresis_threshold(
                current_peak, hyst_f
            ):
                target = challenger
                switched = True

        records.append((now, target, switched, dict(peaks)))

    return records
