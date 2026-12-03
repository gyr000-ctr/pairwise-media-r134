"""threatfocus 核心 API（初始未实现，仅标准库）。"""


class ThreatFocus:
    def __init__(self, window, hyst):
        """构造"""
        raise NotImplementedError

    def update(self, t, name, v):
        """更新"""
        raise NotImplementedError

    def target(self):
        """当前目标"""
        raise NotImplementedError
