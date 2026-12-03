"""pathreplan 核心 API（初始未实现，仅标准库）。"""


class PathReplan:
    def __init__(self, w, h):
        """构造"""
        raise NotImplementedError

    def block(self, cells):
        """设障碍"""
        raise NotImplementedError

    def replan(self, s, t):
        """重规划"""
        raise NotImplementedError
