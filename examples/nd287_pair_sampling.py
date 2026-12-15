"""Measure sequential or parallel reads of the configured AZ/EL ND 287 devices.

Stop other encoder readers first. Set TELESCOPE and the actual AZ/EL ports and
baud rates in the neclib configuration, then run each mode with a new CSV path:

    python examples/nd287_pair_sampling.py --output parallel.csv
    python examples/nd287_pair_sampling.py --mode sequential --output sequential.csv
    python examples/nd287_pair_sampling.py --mode parallel --command CTRL+B --output ctrl-b.csv
"""

import argparse
import csv
import os
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np


def read_axis(encoder, origin, command):
    start = time.monotonic()
    if command == "CTRL+B":
        raw = encoder.io.query(b"\x02", wt=0)
        while raw and not raw.strip(b"\r\n") and len(raw) < 64:
            following = encoder.io.read()
            if not following:
                break
            raw += following
        if not raw.endswith(b"\n"):
            raise TimeoutError(f"Incomplete CTRL+B response: {raw!r}")
        payload = raw.strip(b"\r\n").removeprefix(b"\x02")
        if not payload:
            raise TimeoutError(f"CTRL+B returned only blank lines: {raw!r}")
        if len(payload) < 11:
            raise ValueError(f"Invalid CTRL+B response: {raw!r}")
        try:
            value_field = payload[:11].decode("ascii")
            position = float("".join(value_field.split()))
        except (UnicodeDecodeError, ValueError) as exc:
            raise ValueError(f"Invalid CTRL+B position field: {raw!r}") from exc
    elif command == "A0200":
        raw = encoder.io.output_current_position()
        if not raw.endswith(b"\n"):
            raise TimeoutError(f"Incomplete A0200 response: {raw!r}")
        position = float(raw.strip(b"\x02\x00\r\n").decode("ascii"))
    else:
        position = float(encoder.get_reading().to_value("deg"))
    end = time.monotonic()
    return start - origin, end - origin, position


def measure(encoders, mode, count, output, command="A0100"):
    if count < 2:
        raise ValueError("count must be at least 2")

    rows = []
    with open(output, "x", newline="") as f, ThreadPoolExecutor(max_workers=2) as pool:
        writer = csv.writer(f)
        writer.writerow([
            "cycle_start_s", "cycle_end_s", "az_start_s", "az_end_s", "az_deg",
            "el_start_s", "el_end_s", "el_deg",
        ])
        origin = time.monotonic()
        try:
            for _ in range(count):
                start = time.monotonic() - origin
                if mode == "parallel":
                    az_future = pool.submit(read_axis, encoders["az"], origin, command)
                    el_future = pool.submit(read_axis, encoders["el"], origin, command)
                    az, el = az_future.result(), el_future.result()
                else:
                    az = read_axis(encoders["az"], origin, command)
                    el = read_axis(encoders["el"], origin, command)
                end = time.monotonic() - origin
                row = [start, end, *az, *el]
                writer.writerow(row)
                rows.append(row)
        except KeyboardInterrupt:
            print("Interrupted; reporting completed readings.")

    if not rows:
        print(f"No complete readings; saved CSV header to {output}")
        return

    data = np.asarray(rows)
    durations = (data[:, 1] - data[:, 0]) * 1000
    intervals = np.diff(data[:, 0]) * 1000
    series = [("Both axes", durations), ("AZ response", (data[:, 3] - data[:, 2]) * 1000),
              ("EL response", (data[:, 6] - data[:, 5]) * 1000)]
    if len(intervals):
        series.append(("Cycle interval", intervals))
    for label, values in series:
        print(f"{label} [ms]: min={np.min(values):.3f}, mean={np.mean(values):.3f}, "
              f"median={np.median(values):.3f}, p99={np.percentile(values, 99):.3f}, "
              f"max={np.max(values):.3f}, >20ms={np.count_nonzero(values > 20)}/{len(values)}")
    if len(intervals):
        print(f"Average cycle rate: {1000 / np.mean(intervals):.2f} Hz")
    print(f"Saved {len(rows)} readings to {output}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--mode", choices=("sequential", "parallel"), default="parallel",
        help="Axis read mode (default: parallel)",
    )
    parser.add_argument(
        "--command", choices=("A0100", "A0200", "CTRL+B"), default="A0100",
        help="A0100: displayed position (default); A0200: actual position; "
             "CTRL+B: measured-value output",
    )
    parser.add_argument("--count", type=int, default=1000)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    if args.count < 2:
        parser.error("--count must be at least 2")

    from neclib import config
    from neclib.devices import AntennaEncoder

    if config.simulator:
        parser.error("simulator is enabled; select the real telescope configuration")
    try:
        axes = {axis: AntennaEncoder[axis] for axis in ("az", "el")}
        ports = {axis: str(device.Config.port) for axis, device in axes.items()}
    except (KeyError, AttributeError, TypeError) as exc:
        parser.error(f"AZ/EL encoder configuration is incomplete: {exc}")
    if any(device.Model != "ND287" for device in axes.values()):
        parser.error("both axes must be configured as ND287")
    if os.path.realpath(ports["az"]) == os.path.realpath(ports["el"]):
        parser.error("AZ and EL resolve to the same serial port; configure separate ports")
    for axis, device in axes.items():
        print(f"{axis.upper()}: port={ports[axis]}, baudrate={getattr(device.Config, 'baudrate', 9600)}")

    encoders = {}
    try:
        for axis, device in axes.items():
            encoders[axis] = device()
            # Avoid waiting indefinitely for a device configured at a different baud rate.
            encoders[axis].io._enc.timeout = 1
        print(f"Position command: {args.command}")
        measure(encoders, args.mode, args.count, args.output, args.command)
    finally:
        for encoder in encoders.values():
            encoder.finalize()


if __name__ == "__main__":
    main()
