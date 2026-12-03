# threatfocus

## 题面（可直接粘贴）

仇恨聚焦（时间窗滑动 + 峰值保持 + 切换迟滞）。约束：必须用滑动窗口维护仇恨峰值并在迟滞带内不切换，切换事件与逐帧暴力判定一致（≤1e-12）；峰值必须随时间窗滑动过期（可测）；迟滞带宽度可配且带宽增大时切换次数单调不增（可测）；空窗口必须保持当前目标；10 万次更新不超过 400 ms；非法窗口长度与非法迟滞带宽可区分报错。 工作目录为仓库内的 threatfocus/。 验收：cd threatfocus && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd threatfocus && python -m pytest tests -q
```

初始 15 failed（实现前）。仅使用 Python 标准库。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：游戏开发
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
