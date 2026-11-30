import pytest

from local_dev_mcp_bridge.live_server import DeviceSlot, LiveError
from local_dev_mcp_bridge.live_short_pair_server import NumericPairSlot


def test_short_code_expires_locks_and_can_only_connect_once():
    now = 50.0
    slot = NumericPairSlot(clock=lambda: now)
    assert len(DeviceSlot().issue_code()) > 4
    grant = slot.issue_code()
    assert len(grant) == 4 and grant.isascii() and grant.isdecimal()
    wrong = "0001" if grant == "0000" else "0000"
    for _ in range(4):
        with pytest.raises(LiveError):
            slot.connect(wrong, "wrong")
        assert slot.accepts_pair(grant)
    with pytest.raises(LiveError):
        slot.connect(wrong, "wrong")
    assert not slot.accepts_pair(grant)
    grant = slot.issue_code()
    now += 601
    assert not slot.accepts_pair(grant)
    grant = slot.issue_code()
    slot.connect(grant, "valid")
    with pytest.raises(LiveError):
        slot.connect(grant, "reuse")
