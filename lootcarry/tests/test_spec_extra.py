"""lootcarry 题面约束的可测验证（补充可见用例未覆盖的硬约束）。"""

import math
import random
import time

import pytest

import lootcarry

TOL = 1e-12


def _items(n=20, seed=7):
    rng = random.Random(seed)
    return [
        ("item-%02d" % i, rng.randint(1, 5), round(rng.uniform(0.0, 20.0), 2))
        for i in range(n)
    ]


def test_capacity_and_conservation():
    lc = lootcarry.LootCarry(10)
    items = _items()
    carried = lc.carry(items)
    stashed = lc.stash()

    w_in = sum(it[1] for it in carried)
    w_all = sum(it[1] for it in items)
    w_st = sum(it[1] for it in stashed)
    assert w_in <= 10 + TOL
    assert abs(w_in + w_st - w_all) <= TOL
    assert len(carried) + len(stashed) == len(items)


def test_greedy_never_worse_than_original_order():
    lc = lootcarry.LootCarry(7.548534093468234)
    items = [
        ("x0", 3, 13.73),
        ("x1", 4, 13.37),
        ("x2", 3, 10.4),
        ("x3", 3, 13.16),
        ("x4", 2, 10.42),
        ("x5", 3, 15.11),
    ]
    assert lc.value_gain(items) >= 0.0
    lc.carry(items)
    assert lc.value() - lc.original_value(items) >= -TOL


def test_original_order_can_win_and_is_used_as_fallback():
    # 原序先塞进高价值重物，密度贪心反而更差；保底后价值差为 0。
    items = [("heavy", 4, 40.0), ("small-a", 3, 20.0), ("small-b", 3, 20.0)]
    lc = lootcarry.LootCarry(4)
    assert lc.original_value(items) > 0.0
    assert lc.value_gain(items) >= 0.0
    lc.carry(items)
    assert lc.value() >= lc.original_value(items) - TOL
    assert lc.weight() <= 4 + TOL


def test_greedy_order_follows_density_then_name():
    lc = lootcarry.LootCarry(3)
    items = [("b", 1, 5.0), ("a", 2, 10.0), ("c", 4, 20.0)]
    assert [name for name, _ in lc.densities(items)] == ["a", "b", "c"]
    assert [it[0] for it in lc.carry(items)] == ["a", "b"]
    assert [it[0] for it in lc.stash()] == ["c"]


def test_restore_and_recarry_is_idempotent():
    lc = lootcarry.LootCarry(3)
    items = [("b", 1, 5.0), ("a", 2, 10.0), ("c", 4, 20.0)]
    lc.carry(items)
    first = [it[0] for it in lc.stash()]
    restored = lc.restore()
    assert [it[0] for it in restored] == first
    assert lc.stash() == [] and lc.value() == 0.0
    assert lc.restore() == []  # 重复退化调用幂等

    c1 = lc.carry(restored)
    lc.restore()
    c2 = lc.carry(restored)
    assert c1 == c2
    assert lc.restorable() is True


def test_stash_totals():
    lc = lootcarry.LootCarry(3)
    lc.carry([("b", 1, 5.0), ("a", 2, 10.0), ("c", 4, 20.0)])
    assert lc.capacity() == 3
    assert lc.stash_weight() == 4
    assert lc.stash_value() == 20.0
    assert lc.weight() + lc.stash_weight() == 7


def test_deterministic_repeated_calls():
    items = _items()
    a = lootcarry.LootCarry(25).carry(items)
    b = lootcarry.LootCarry(25).carry(items)
    assert a == b


@pytest.mark.parametrize(
    "bad_capacity,bad_items",
    [
        (0, []),
        (float("nan"), [("a", 0, 1.0)]),
        (-1, [("a", 1, -1.0)]),
        ("x", [("a", 1, float("inf"))]),
    ],
)
def test_errors_are_distinguishable(bad_capacity, bad_items):
    with pytest.raises(lootcarry.InvalidCapacity):
        lootcarry.LootCarry(bad_capacity)
    with pytest.raises(lootcarry.InvalidItem):
        lootcarry.LootCarry(4).carry(bad_items)


def test_input_not_mutated():
    items = _items()
    original = list(items)
    lootcarry.LootCarry(10).carry(items)
    assert items == original


def test_ten_thousand_items_under_500ms():
    rng = random.Random(99)
    items = [
        ("i%04d" % i, rng.randint(1, 100), rng.uniform(0.0, 50.0))
        for i in range(10000)
    ]
    lc = lootcarry.LootCarry(250000)
    start = time.perf_counter()
    lc.carry(items)
    elapsed = time.perf_counter() - start
    assert elapsed < 0.5, "10k items took %.1f ms" % (elapsed * 1000)
    assert lc.weight() <= 250000 + TOL


def test_value_is_float_and_weight_type():
    lc = lootcarry.LootCarry(4)
    lc.carry([("a", 2, 10.0), ("b", 3, 20.0)])
    assert isinstance(lc.value(), float)
    assert isinstance(lc.weight(), int)
    assert math.isclose(lc.value(), 20.0)
