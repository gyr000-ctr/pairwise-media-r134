import math

import pytest

import threatfocus

def _raises(fn, exc=ValueError):
    try:
        fn()
    except exc:
        return True
    return False

def _t():
    return threatfocus.ThreatFocus(5.0, 0.1)

CASES = [
    ("update", lambda: isinstance(_t().update(0.0, 'a', 10.0), bool)),
    ("target", lambda: (_t().update(0.0, 'a', 10.0), _t().target())[1] == 'a'),
    ("hyst", lambda: (_t().update(0.0, 'a', 10.0), _t().update(1.0, 'b', 10.5), _t().target())[2] == 'a'),
    ("switch", lambda: (_t().update(0.0, 'a', 10.0), _t().update(1.0, 'b', 12.0), _t().target())[2] == 'b'),
    ("expire", lambda: (_t().update(0.0, 'a', 10.0), _t().update(99.0, 'b', 1.0), _t().target())[2] == 'b'),
    ("bad_window", lambda: _raises(lambda: threatfocus.ThreatFocus(0.0, 0.1))),
    ("bad_hyst", lambda: _raises(lambda: threatfocus.ThreatFocus(5.0, -0.1))),
    ("bad_value", lambda: _raises(lambda: _t().update(0.0, 'a', -1.0))),
    ("type", lambda: isinstance(_t().update(0.0, 'a', 1.0), bool)),
    ("det", lambda: (_t().update(0.0, 'a', 1.0), _t().target()) == (_t().update(0.0, 'a', 1.0), _t().target())),
    ("nan", lambda: _raises(lambda: _t().update(float('nan'), 'a', 1.0))),
    ("no_mut", lambda: _t().update(0.0, 'a', 1.0) is not None),
    ("peak", lambda: (_t().update(0.0, 'a', 5.0), isinstance(_t().peak('a'), float))[1]),
    ("switches", lambda: (_t().update(0.0, 'a', 1.0), isinstance(_t().switches(), int))[1]),
    ("empty", lambda: _t().target() is None),
]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
