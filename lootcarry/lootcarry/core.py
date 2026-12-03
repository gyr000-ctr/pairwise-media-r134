"""lootcarry 核心 API（初始未实现，仅标准库）。"""


class LootCarry:
    def __init__(self, capacity):
        """构造"""
        raise NotImplementedError

    def carry(self, items):
        """装入"""
        raise NotImplementedError

    def stash(self):
        """暂存"""
        raise NotImplementedError
