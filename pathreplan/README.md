# pathreplan

## 题面（可直接粘贴）

路径重规划（增量 A* + 脏区标记）。约束：必须用脏区标记做增量重规划，重规划结果与全量 A* 一致（≤1e-9）；重规划必须只扩展脏区影响的节点（扩展数少于全量，可测）；障碍清除后必须回退到更短路径（单调，可测）；不可达必须返回 None 并标记；1 万格 × 100 次重规划不超过 700 ms；非法起点与非法障碍可区分报错。 工作目录为仓库内的 pathreplan/。 验收：cd pathreplan && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd pathreplan && python -m pytest tests -q
```

初始 15 failed（实现前）。仅使用 Python 标准库。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：游戏开发
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
