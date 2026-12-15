import csv
import sys
from threading import Barrier
from types import SimpleNamespace
from unittest.mock import Mock

import astropy.units as u
import pytest

from examples import nd287_pair_sampling
from examples.nd287_pair_sampling import measure


def test_sequential_records_each_axis_in_order(tmp_path, capsys):
    calls = []

    class Encoder:
        def __init__(self, axis):
            self.axis = axis

        def get_reading(self):
            calls.append(self.axis)
            return (1 if self.axis == "az" else 2) * u.deg

    output = tmp_path / "sequential.csv"
    measure({axis: Encoder(axis) for axis in ("az", "el")}, "sequential", 2, output)

    with output.open() as f:
        rows = list(csv.DictReader(f))
    assert calls == ["az", "el", "az", "el"]
    assert [(float(row["az_deg"]), float(row["el_deg"])) for row in rows] == [(1, 2), (1, 2)]
    assert all(float(row["az_end_s"]) <= float(row["el_start_s"]) for row in rows)
    assert "Cycle interval [ms]" in capsys.readouterr().out


def test_parallel_starts_both_reads_before_either_finishes(tmp_path):
    barrier = Barrier(2)

    class Encoder:
        def get_reading(self):
            barrier.wait(timeout=2)
            return 1 * u.deg

    output = tmp_path / "parallel.csv"
    measure({axis: Encoder() for axis in ("az", "el")}, "parallel", 2, output)
    with output.open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 2
    assert all(float(r["az_start_s"]) < float(r["el_end_s"]) and
               float(r["el_start_s"]) < float(r["az_end_s"]) for r in rows)


def test_same_serial_port_is_rejected_before_opening(tmp_path, monkeypatch):
    import neclib
    import neclib.devices

    port = tmp_path / "ttyUSB0"
    alias = tmp_path / "alias"
    alias.symlink_to(port)
    az = Mock(Model="ND287", Config=SimpleNamespace(port=str(port)))
    el = Mock(Model="ND287", Config=SimpleNamespace(port=str(alias)))
    monkeypatch.setattr(neclib, "config", SimpleNamespace(simulator=False))
    monkeypatch.setattr(neclib.devices, "AntennaEncoder", {"az": az, "el": el}, raising=False)
    monkeypatch.setattr(sys, "argv", ["script", "--mode", "parallel", "--output", str(tmp_path / "out.csv")])

    with pytest.raises(SystemExit):
        nd287_pair_sampling.main()
    az.assert_not_called()
    el.assert_not_called()


def test_actual_position_command_is_used_for_both_axes(tmp_path):
    az, el = Mock(), Mock()
    az.io.output_current_position.return_value = b"\x021.25\r\n"
    el.io.output_current_position.return_value = b"\x022.5\r\n"

    output = tmp_path / "actual.csv"
    measure({"az": az, "el": el}, "parallel", 2, output, "A0200")

    with output.open() as f:
        rows = list(csv.DictReader(f))
    assert [(row["az_deg"], row["el_deg"]) for row in rows] == [("1.25", "2.5")] * 2
    for encoder in (az, el):
        assert encoder.io.output_current_position.call_count == 2
        encoder.get_reading.assert_not_called()


def test_ctrl_b_measured_value_command_is_used_for_both_axes(tmp_path):
    az, el = Mock(), Mock()
    az.io.query.return_value = b"\n"
    az.io.read.return_value = b"-      5.23  =A\r\n"
    el.io.query.return_value = b"\n"
    el.io.read.return_value = b"+      2.50  =A\r\n"

    output = tmp_path / "ctrl-b.csv"
    measure({"az": az, "el": el}, "parallel", 2, output, "CTRL+B")

    with output.open() as f:
        rows = list(csv.DictReader(f))
    assert [(row["az_deg"], row["el_deg"]) for row in rows] == [
        ("-5.23", "2.5"),
        ("-5.23", "2.5"),
    ]
    for encoder in (az, el):
        assert encoder.io.query.call_count == 2
        assert encoder.io.read.call_count == 2
        encoder.io.query.assert_called_with(b"\x02", wt=0)
        encoder.get_reading.assert_not_called()
