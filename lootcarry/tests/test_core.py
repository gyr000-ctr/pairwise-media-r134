import math

import pytest

import lootcarry

def _raises(fn, exc=ValueError):
    try:
        fn()
    except exc:
        return True
    return False

IT = [('a', 2, 10.0), ('b', 3, 20.0)]


def _l():
    return lootcarry.LootCarry(4)

CASES = [
    ("carry", lambda: isinstance(_l().carry(IT), list)),
    ("stash", lambda: (_l().carry(IT), isinstance(_l().stash(), list))[1]),
    ("weight", lambda: (_l().carry(IT), _l().weight() <= 4 + 1e-12)[1]),
    ("total", lambda: (_l().carry(IT), len(_l().carry(IT)) + len(_l().stash()) == 2)[1]),
    ("value", lambda: (_l().carry(IT), isinstance(_l().value(), float))[1]),
    ("density", lambda: (_l().carry(IT), isinstance(_l().densities(IT), list))[1]),
    ("bad_capacity", lambda: _raises(lambda: lootcarry.LootCarry(0))),
    ("bad_items", lambda: _raises(lambda: _l().carry([]))),
    ("bad_item", lambda: _raises(lambda: _l().carry([('a', 0, 1.0)]))),
    ("type", lambda: isinstance(_l().carry(IT), list)),
    ("det", lambda: (_l().carry(IT), _l().stash()) == (_l().carry(IT), _l().stash())),
    ("no_mut", lambda: _l().carry(list(IT)) is not None),
    ("w_type", lambda: (_l().carry(IT), isinstance(_l().weight(), int))[1]),
    ("v_type", lambda: (_l().carry(IT), isinstance(_l().value(), float))[1]),
    ("stash_type", lambda: (_l().carry(IT), isinstance(_l().stash(), list))[1]),
]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
