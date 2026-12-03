import math

import pytest

import pathreplan

def _raises(fn, exc=ValueError):
    try:
        fn()
    except exc:
        return True
    return False

def _p():
    return pathreplan.PathReplan(8, 8)

CASES = [
    ("block", lambda: isinstance(_p().block([(1, 1)]), bool)),
    ("replan", lambda: (_p().block([(1, 1)]), isinstance(_p().replan((0, 0), (7, 7)), list))[1]),
    ("cost", lambda: (_p().block([(1, 1)]), _p().replan((0, 0), (7, 7)), isinstance(_p().cost(), float))[2]),
    ("expanded", lambda: (_p().block([(1, 1)]), _p().replan((0, 0), (7, 7)), isinstance(_p().expanded(), int))[2]),
    ("unreachable", lambda: (_p().block([(1, 0), (0, 1)]), _p().replan((0, 0), (7, 7)))[1] is None),
    ("bad_size", lambda: _raises(lambda: pathreplan.PathReplan(0, 8))),
    ("bad_cell", lambda: _raises(lambda: _p().block([(99, 99)]))),
    ("bad_start", lambda: _raises(lambda: _p().replan((99, 99), (0, 0)))),
    ("type", lambda: isinstance(_p().block([(1, 1)]), bool)),
    ("det", lambda: (_p().block([(1, 1)]), _p().replan((0, 0), (7, 7))) == (_p().block([(1, 1)]), _p().replan((0, 0), (7, 7)))),
    ("no_mut", lambda: _p().block([(1, 1)]) is not None),
    ("cost_type", lambda: (_p().block([(1, 1)]), _p().replan((0, 0), (7, 7)), isinstance(_p().cost(), float))[2]),
    ("exp_type", lambda: (_p().block([(1, 1)]), _p().replan((0, 0), (7, 7)), isinstance(_p().expanded(), int))[2]),
    ("dirty", lambda: isinstance(_p().dirty(), list)),
    ("float", lambda: (_p().block([(1, 1)]), _p().replan((0, 0), (7, 7)), isinstance(_p().cost(), float))[2]),
]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
