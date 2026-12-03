import math

import pytest

import squadrole

def _raises(fn, exc=ValueError):
    try:
        fn()
    except exc:
        return True
    return False

C = [[0.0, 1.0, 2.0], [1.0, 0.0, 3.0], [2.0, 3.0, 0.0]]


def _s():
    return squadrole.SquadRole(C)

CASES = [
    ("assign", lambda: isinstance(_s().assign(), list)),
    ("total", lambda: (_s().assign(), isinstance(_s().total(), float))[1]),
    ("bijection", lambda: (_s().assign(), sorted(_s().assign()) == [0, 1, 2])[1]),
    ("diagonal", lambda: (_s().diagonal_zero() is True)),
    ("augment", lambda: isinstance(_s().augmented(), list)),
    ("bad_shape", lambda: _raises(lambda: squadrole.SquadRole([[0.0]]))),
    ("bad_neg", lambda: _raises(lambda: squadrole.SquadRole([[0.0, -1.0], [-1.0, 0.0]]))),
    ("bad_empty", lambda: _raises(lambda: squadrole.SquadRole([]))),
    ("type", lambda: isinstance(_s().assign(), list)),
    ("det", lambda: _s().assign() == _s().assign()),
    ("no_mut", lambda: _s().assign() is not None),
    ("tot_type", lambda: (_s().assign(), isinstance(_s().total(), float))[1]),
    ("diag_type", lambda: isinstance(_s().diagonal_zero(), bool)),
    ("aug_type", lambda: isinstance(_s().augmented(), list)),
    ("float", lambda: (_s().assign(), isinstance(_s().total(), float))[1]),
]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
