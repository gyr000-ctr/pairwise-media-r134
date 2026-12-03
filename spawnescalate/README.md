# spawnescalate

## 题面（可直接粘贴）

刷怪升级（时间包 + 难度阶梯 + 预算滚存）。约束：必须按时间包分档并逐档提高预算，档位预算与解析式 ≤1e-12；未用完预算必须滚存到下一档（总量守恒 ≤1e-12）；档位必须单调不减且不得回退（可测）；刷怪数与预算整除关系一致（≤1e-12）；10 万次刷新不超过 500 ms；非法档数曲线与非法预算可区分报错。 工作目录为仓库内的 spawnescalate/。 验收：cd spawnescalate && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd spawnescalate && python -m pytest tests -q
```

初始 15 failed（实现前）。仅使用 Python 标准库。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：游戏开发
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
