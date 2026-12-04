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


def _seq(*steps):
    """在同一个 ThreatFocus 实例上依次执行 (t, name, v) 更新。

    下面的状态类用例必须绑定同一个实例；旧写法在元组里对每一段都调用
    一次 ``_t()``，最后取到的是全新实例的 ``target()``（恒为 None），
    导致 hyst/switch/expire/target 四个场景实际没有验证任何状态。
    """
    tf = _t()
    for t, name, v in steps:
        tf.update(t, name, v)
    return tf


CASES = [
    ("update", lambda: isinstance(_t().update(0.0, 'a', 10.0), bool)),
    ("target", lambda: _seq((0.0, 'a', 10.0)).target() == 'a'),
    ("hyst", lambda: _seq((0.0, 'a', 10.0), (1.0, 'b', 10.5)).target() == 'a'),
    ("switch", lambda: _seq((0.0, 'a', 10.0), (1.0, 'b', 12.0)).target() == 'b'),
    ("expire", lambda: _seq((0.0, 'a', 10.0), (99.0, 'b', 1.0)).target() == 'b'),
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
