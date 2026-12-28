import pytest
from ortak import require_lab


def test_simulator_refuses_targets_outside_lab():
    assert require_lab("203.0.113.66")
    with pytest.raises(SystemExit):
        require_lab("8.8.8.8")
