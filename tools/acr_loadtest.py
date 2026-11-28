# SPDX-FileCopyrightText: 2026 hiro98 (vale981) and the ACR Remixer contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Does a built stage load? Installs it, starts ACR, lets the LoadTrace UE4SS
mod open the stage's level from the main menu (console 'open': no menus,
service park or car) and reports as soon as the first world partition cell
exists (LOADED) or the game is gone (CRASHED), then closes the game.

    py tools/acr_loadtest.py out/<stage> [-n 5]
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from acr_harness import APP_ID, acr_running, kill  # noqa: E402

MODS = os.path.normpath(os.path.join(HERE, "..", "..", "acr", "Binaries", "Win64", "ue4ss", "Mods"))
TRACE = os.path.join(MODS, "LoadTrace", "loadtrace.txt")
OPEN = os.path.join(MODS, "LoadTrace", "open.txt")


def enable_mod(on: bool):
    """Switch LoadTrace on for the tests and off afterwards (the game then
    boots as usual)."""
    if on:
        shutil.copytree(os.path.join(HERE, "ue4ss", "LoadTrace"), os.path.join(MODS, "LoadTrace"), dirs_exist_ok=True)
    mods_txt = os.path.join(MODS, "mods.txt")
    raw = open(mods_txt, "rb").read().decode("utf-8", "ignore")
    new = re.sub(r"(?m)^LoadTrace\s*:\s*\d", f"LoadTrace : {int(on)}", raw)  # only that line
    if new == raw and "LoadTrace" not in raw:
        new = raw.rstrip("\r\n") + f"\r\nLoadTrace : {int(on)}\r\n"
    if new != raw:
        open(mods_txt, "wb").write(new.encode("utf-8"))


def close_crash_reporter():
    subprocess.run(["taskkill", "/F", "/IM", "CrashReportClient.exe"], capture_output=True)


def trace() -> str:
    try:
        return open(TRACE, encoding="utf-8", errors="ignore").read()
    except OSError:
        return ""


WAIT = 20  # s after start before LoadTrace opens the level (--wait)


def once(level: str, timeout: float) -> tuple[str, float]:
    kill()
    close_crash_reporter()
    if os.path.exists(TRACE):
        os.remove(TRACE)
    # LoadTrace opens it from the main menu (full path: the short name is looked
    # up in the asset registry, which does not list mod levels)
    open(OPEN, "w").write(f"/Game/Levels/{level} {WAIT}\n")
    t0 = time.time()
    os.startfile(f"steam://rungameid/{APP_ID}")
    started, gone = False, None
    try:
        while time.time() - t0 < timeout:
            time.sleep(1)
            if acr_running():
                started, gone = True, None
            elif started:  # ACR restarts itself once at launch: gone for a while = crashed
                gone = gone or time.time()
                if time.time() - gone > 15:
                    return "CRASHED", time.time() - t0
            if f"/Levels/{level}/_Generated_/" in trace():
                return "LOADED", time.time() - t0
        return "TIMEOUT", time.time() - t0
    finally:
        kill()
        if os.path.exists(OPEN):
            os.remove(OPEN)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("build")
    ap.add_argument("-n", type=int, default=1, help="load this many times")
    ap.add_argument("--timeout", type=float, default=300)
    ap.add_argument(
        "--wait",
        type=int,
        default=20,
        help="seconds after start before the level is opened (touching the game during the logo intro crashed UE4SS once)",
    )
    a = ap.parse_args()
    global WAIT
    WAIT = a.wait
    meta = glob.glob(os.path.join(a.build, "*.stagegen.json"))[0]
    level = json.load(open(meta, encoding="utf-8"))["name"]
    kill()
    subprocess.run(
        [sys.executable, "-m", "stagegen.cli", "install", a.build],
        cwd=os.path.join(HERE, ".."),
        check=True,
        capture_output=True,
    )
    enable_mod(True)
    res = []
    try:
        for i in range(a.n):
            r, dt = once(level, a.timeout)
            res.append(r)
            print(f"run {i + 1}: {r} after {dt:.0f} s", flush=True)
    finally:
        enable_mod(False)
    print(f"{level}: {res.count('LOADED')}/{len(res)} loaded", flush=True)


if __name__ == "__main__":
    main()
