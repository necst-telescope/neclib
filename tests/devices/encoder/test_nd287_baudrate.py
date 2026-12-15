from types import SimpleNamespace
from unittest.mock import patch

import pytest

from neclib.devices.encoder.nd287 import ND287


@pytest.mark.parametrize("configured, expected", [(None, 9600), (115200, 115200)])
def test_nd287_passes_configured_baudrate_to_serial(configured, expected):
    config = SimpleNamespace(port="/dev/ttyUSB0")
    if configured is not None:
        config.baudrate = configured
    encoder = SimpleNamespace(Config=config)

    with patch("serial.Serial") as serial:
        ND287.__init__.__wrapped__(encoder)

    serial.assert_called_once_with(
        "/dev/ttyUSB0", baudrate=expected, parity="E", stopbits=2, bytesize=7, timeout=None
    )
