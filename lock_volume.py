#!/usr/bin/env python3
"""Keep a configured VIDAA TV at a chosen volume while this script runs."""

import argparse
import math
import os
import sys
import time
from pathlib import Path
from typing import Optional, Protocol, Sequence, Tuple

DEFAULT_INTERVAL = 5.0
CONNECT_TIMEOUT = 10.0


class VolumeClient(Protocol):
    def get_volume(
        self, timeout: float = 5.0, *, use_cache: bool = True
    ) -> Optional[int]:
        ...

    def set_volume(self, level: int) -> bool:
        ...


def positive_seconds(value: str) -> float:
    """Parse a positive polling interval."""
    try:
        seconds = float(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("interval must be a number") from exc
    if not math.isfinite(seconds) or seconds <= 0:
        raise argparse.ArgumentTypeError("interval must be greater than zero")
    return seconds


def volume_level(value: str) -> int:
    """Parse a valid VIDAA volume level."""
    try:
        volume = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            "volume must be an integer from 0 to 100"
        ) from exc
    if not 0 <= volume <= 100:
        raise argparse.ArgumentTypeError("volume must be an integer from 0 to 100")
    return volume


def enforce_volume(tv: VolumeClient, target: int) -> Optional[Tuple[int, bool]]:
    """Read the current volume and set the target if it differs.

    Returns the observed volume and whether the TV is already at the target or
    accepted the correction. Returns None if no volume reading is available.
    """
    current = tv.get_volume(use_cache=False)
    if current is None:
        return None
    if current == target:
        return current, True
    return current, tv.set_volume(target)


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Periodically restore a VIDAA TV to a chosen volume."
    )
    parser.add_argument(
        "volume",
        nargs="?",
        type=volume_level,
        help="volume to maintain (0-100); defaults to the last saved value",
    )
    parser.add_argument(
        "--interval",
        type=positive_seconds,
        help="seconds between checks (defaults to the last saved value or 5)",
    )
    parser.add_argument(
        "--tv",
        help="configured TV ID or alias (uses the default TV if omitted)",
    )
    args = parser.parse_args(argv)
    os.chdir(Path.home())

    from vidaa.config import get_setting, set_setting
    from vidaa.cli import create_tv_client

    target_volume = args.volume
    if target_volume is None:
        target_volume = get_setting("volume_lock.target")
    if target_volume is None:
        parser.error("provide a volume the first time you run this script")
    try:
        target_volume = volume_level(str(target_volume))
    except argparse.ArgumentTypeError as exc:
        parser.error(str(exc))

    interval = args.interval
    if interval is None:
        interval = get_setting("volume_lock.interval", DEFAULT_INTERVAL)
    try:
        interval = positive_seconds(str(interval))
    except argparse.ArgumentTypeError as exc:
        parser.error(f"saved interval is invalid: {exc}")

    set_setting("volume_lock.target", target_volume)
    set_setting("volume_lock.interval", interval)

    tv = create_tv_client(args.tv)
    try:
        if not tv.connect(timeout=CONNECT_TIMEOUT):
            print("Could not connect to the configured TV.", file=sys.stderr)
            return 1

        print(
            f"Maintaining volume {target_volume}; checking every "
            f"{interval:g} seconds. Press Ctrl+C to stop."
        )
        next_check = time.monotonic()
        while True:
            try:
                result = enforce_volume(tv, target_volume)
                if result is None:
                    print(
                        "Could not read fresh TV volume; will retry.",
                        file=sys.stderr,
                    )
                else:
                    current, success = result
                    if current != target_volume:
                        if success:
                            print(f"Volume changed from {current} to {target_volume}.")
                        else:
                            print(
                                "Could not set the requested volume.",
                                file=sys.stderr,
                            )
            except Exception as exc:
                print(
                    f"Volume check failed: {exc}; will retry.",
                    file=sys.stderr,
                )

            next_check += interval
            delay = next_check - time.monotonic()
            if delay <= 0:
                next_check = time.monotonic()
            time.sleep(max(0.0, delay))
    except KeyboardInterrupt:
        print("\nVolume lock stopped.")
        return 0
    finally:
        tv.disconnect()


if __name__ == "__main__":
    raise SystemExit(main())