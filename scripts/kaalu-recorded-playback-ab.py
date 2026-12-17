"""Run the real Cap GPUI playback paint benchmark; produce auditable paired data."""
import json
import os
from pathlib import Path
import re
import shutil
from statistics import median
import subprocess
import sys
import tempfile

bin_dir, fixture, out = (Path(x).resolve() for x in sys.argv[1:])
out.mkdir(parents=True, exist_ok=True)
metric = re.compile(
    r"latency-bench: playback first-frame ([\d.]+) ms, ([\d.]+) fps presented over "
    r"9s, (\d+) source frames skipped, (\d+) out of order, (\d+) intervals over "
    r"25 ms, (\d+) replaced before paint, pump dropped (\d+)"
)
viewport = re.compile(r"latency-bench: viewport (.*)$", re.M)
keys = ("first_ms", "paint_fps", "source_skips", "out_of_order", "gaps_over_25ms",
        "replaced_before_paint", "pump_dropped")
results = []
# Warm the window server and shader caches with both builds before timed pairs.
for i in range(-1, 5):
    order = ("base", "head") if i % 2 == 0 else ("head", "base")
    for side in order:
        with tempfile.TemporaryDirectory(prefix="cap-ab-") as tmp:
            root = Path(tmp)
            project = root / fixture.name
            shutil.copytree(fixture, project)
            profile = root / "profile"
            for directory in ("logs", "recordings"):
                (profile / directory).mkdir(parents=True)
            (profile / "store").write_text(json.dumps({
                "general_settings": {"enableTelemetry": False},
                "recording_start_safety": {"confirmBeforeRecordingWithoutMicrophone": False},
            }))
            env = dict(os.environ, RUST_LOG="info", CAP_GPUI_AUTO_EDITOR=str(project),
                       CAP_GPUI_APP_DATA_DIR=str(profile),
                       CAP_GPUI_RECORDINGS_DIR=str(profile / "recordings"),
                       CAP_GPUI_LOG_DIR=str(profile / "logs"),
                       CAP_GPUI_AUTO_LATENCY_BENCH="1", CAP_GPUI_AUTO_LATENCY_SCENARIOS="playback",
                       CAP_GPUI_NO_MENUS="1", CAP_GPUI_NO_TRAY="1", CAP_GPUI_MUTE_AUDIO="1",
                       CAP_GPUI_AUTO_NO_MIC="1")
            log = out / f"{i+1}-{side}.log"
            with log.open("w") as f:
                rc = subprocess.run([bin_dir / f"cap-gpui-{side}"], env=env, stdout=f,
                                    stderr=subprocess.STDOUT, timeout=180).returncode
            data = log.read_text(errors="replace")
            match, screen = metric.search(data), viewport.search(data)
            if rc or not match or not screen or float(match[2]) <= 0:
                print(data[-4000:])
                raise SystemExit(f"Unusable run: {side}, pair {i+1}, exit={rc}; see log.")
            row = dict(zip(keys, [float(x) for x in match.groups()], strict=True))
            row.update(pair=i+1, build=side, viewport=screen[1])
            if i < 0:
                print(f"Warm-up ({side}, not counted): {screen[1]}", flush=True)
                continue
            results.append(row)
            (out / "runs.json").write_text(json.dumps(results, indent=2) + "\n")
            print(f"{i+1} {side}: {match[0]}", flush=True)
if len({r["viewport"] for r in results}) != 1:
    raise SystemExit("Window geometry/fixture mismatch; do not compare.")
lines = ["## Real project playback, same macOS VM",
         "", "Five interleaved measured pairs after one uncounted warm-up per build. Each run uses a fresh copy of Cap’s pinned recording.",
         "Values are GPUI paint submissions, not physical display flips. Audio muted.",
         "", "| Metric | Base median | Patch median | Patch better (pairs) |",
         "|---|---:|---:|---:|"]
for k in keys:
    base = sorted((r for r in results if r["build"] == "base"), key=lambda r: r["pair"])
    head = sorted((r for r in results if r["build"] == "head"), key=lambda r: r["pair"])
    wins = sum((h[k] > b[k] if k == "paint_fps" else h[k] < b[k]) for b, h in zip(base, head))
    lines.append(f"| {k} | {median(r[k] for r in base):g} | {median(r[k] for r in head):g} | {wins}/5 |")
report = "\n".join(lines) + "\n"
(out / "report.md").write_text(report)
with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as handle:
    handle.write(report)
