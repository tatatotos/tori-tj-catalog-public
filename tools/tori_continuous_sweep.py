#!/usr/bin/env python3
"""Process every remaining TJ video-less song once, in sequential checkpoints.

GitHub Actions workflow_dispatch launches the sweep. Checkpoint every batch so
a later runner can resume; chain next runs only for unfinished, healthy sweeps.
Scheduled runs pick up newly eligible numbers without rescanning completed work.
"""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from tori_missing_video_scout import candidates

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / "incoming/missing_search_state.json"
REPORT = ROOT / "v2/missing-search-status.json"


def call(name, args, timeout):
    started = time.monotonic()
    proc = subprocess.run(args, cwd=ROOT, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout)
    print("STEP", name, "RC", proc.returncode, "SECONDS",
          round(time.monotonic() - started, 1), flush=True)
    if name == "search":
        for line in proc.stdout.splitlines():
            if line.startswith("SCOUT_BATCH ") or line.startswith("SCOUT_RESULT "):
                print(line[:2800], flush=True)
    if proc.returncode:
        print("STEP_FAILED", name, proc.stderr[-1800:], proc.stdout[-500:], flush=True)
        raise RuntimeError(name + " failed")
    return proc


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def output(name, value):
    if "GITHUB_OUTPUT" in os.environ:
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write(f"{name}={value}\n")


def completed_pass_is_idle(state, pass_number, root):
    if int(state.get("sweepPass", 1)) != pass_number or state.get("sweepComplete") is not True:
        return False
    scanned = {str(number) for number in state.get("sweepScannedNumbers", [])}
    # Completion only describes the numbers already examined by this pass.
    # Never clear its history just to admit a newly missing number.
    return not any(str(row[0]) not in scanned
                   for rows in candidates(root).values() for row in rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=120)
    ap.add_argument("--max-cycles", type=int, default=35)
    ap.add_argument("--max-minutes", type=int, default=155)
    ap.add_argument("--workers", type=int, default=3)
    args = ap.parse_args()
    if os.environ.get("GITHUB_ACTIONS") != "true":
        raise RuntimeError("Continuous sweep must run in GitHub Actions")
    if args.max_cycles < 1 or args.max_cycles > 60 or args.limit < 1 or args.limit > 120:
        raise ValueError("Unexpected sweep limits")
    pass_number = int(os.getenv("TORI_SCOUT_PASS", "1"))
    start = time.monotonic()
    batches = 0
    blocked = False
    last_found = 0
    try:
        while batches < args.max_cycles and time.monotonic() - start < args.max_minutes * 60:
            current = read(STATE) if STATE.exists() else {}
            if completed_pass_is_idle(current, pass_number, ROOT):
                print("SWEEP_IDLE", "pass", pass_number, "eligible", 0, flush=True)
                break
            print("SWEEP_CYCLE", batches + 1, "already_examined",
                  len(current.get("sweepScannedNumbers", [])), flush=True)
            call("search", [
                sys.executable, str(ROOT / "tools/tori_missing_video_scout.py"),
                "--limit", str(args.limit), "--workers", str(args.workers),
                "--timeout", "28"
            ], timeout=12 * 60)
            report = read(REPORT)
            call("publish_catalog", [
                sys.executable, str(ROOT / "tools/tori_catalog_autosync.py"),
                "--apply", "--no-rss"
            ], timeout=160)
            call("push_checkpoint", [
                sys.executable, str(ROOT / "tools/tori_safe_publish.py")
            ], timeout=210)
            batches += 1
            last_found = int(report.get("newStrictVideoCandidates", 0))
            print("CHECKPOINT_COMPLETE", {
                "batch": batches, "thisBatchSearched": report.get("searched"),
                "thisBatchFound": last_found,
                "sweepExamined": report.get("sweepExamined"),
                "sweepRemainingToExamine": report.get("sweepRemainingToExamine"),
                "remainingVideoCandidates": report.get("remainingBefore"),
                "providerErrors": report.get("pausedForProviderErrors")
            }, flush=True)
            if report.get("sweepComplete") or int(report.get("sweepRemainingToExamine", 0)) == 0:
                print("ALL_REMAINING_SONGS_EXAMINED_ONCE", flush=True)
                break
            if report.get("pausedForProviderErrors") or int(report.get("searched", 0)) == 0:
                blocked = True
                print("PAUSED_FOR_SEARCH_PROVIDER_ERROR_OR_NO_PROGRESS", flush=True)
                break
            time.sleep(3)
    finally:
        state = read(STATE) if STATE.exists() else {}
        incomplete = (
            int(state.get("sweepRemainingToExamine", 1)) > 0 and
            not state.get("sweepComplete", False)
        )
        resume = incomplete and not blocked and batches > 0
        output("resume", str(resume).lower())
        output("paused", str(blocked).lower())
        print("SWEEP_SUMMARY", json.dumps({
            "completedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "batchesInThisRun": batches, "resumeInNextWorkflow": resume,
            "pausedForProvider": blocked,
            "sweepInitialMissing": state.get("sweepInitialMissing"),
            "sweepExamined": len(state.get("sweepScannedNumbers", [])),
            "sweepRemainingToExamine": state.get("sweepRemainingToExamine"),
            "sweepComplete": state.get("sweepComplete"),
        }, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
