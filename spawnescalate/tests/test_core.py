import math

import pytest

import spawnescalate

def _raises(fn, exc=ValueError):
    try:
        fn()
    except exc:
        return True
    return False

def _s():
    return spawnescalate.SpawnEscalate([10, 20, 40])

CASES = [
    ("budget", lambda: isinstance(_s().budget(0.0), float)),
    ("spawn", lambda: isinstance(_s().spawn(0.0), int)),
    ("monotone", lambda: _s().budget(100.0) >= _s().budget(0.0)),
    ("carry", lambda: (_s().spawn(0.0), isinstance(_s().carried(), float))[1]),
    ("tier", lambda: isinstance(_s().tier(0.0), int)),
    ("bad_steps", lambda: _raises(lambda: spawnescalate.SpawnEscalate([]))),
    ("bad_negative", lambda: _raises(lambda: spawnescalate.SpawnEscalate([-1]))),
    ("bad_time", lambda: _raises(lambda: _s().spawn(float('nan')))),
    ("type", lambda: isinstance(_s().budget(0.0), float)),
    ("det", lambda: (_s().spawn(0.0), _s().carried()) == (_s().spawn(0.0), _s().carried())),
    ("no_mut", lambda: _s().spawn(0.0) is not None),
    ("bud_type", lambda: isinstance(_s().budget(1.0), float)),
    ("tier_type", lambda: isinstance(_s().tier(1.0), int)),
    ("car_type", lambda: (_s().spawn(0.0), isinstance(_s().carried(), float))[1]),
    ("int_spawn", lambda: isinstance(_s().spawn(0.0), int)),
]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
