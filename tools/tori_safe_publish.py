#!/usr/bin/env python3
"""Publish TORI search results with conflict-safe per-number merging on GitHub Actions.

Retries non-fast-forward pushes without losing video candidates from a concurrent
workflow, preserving the unverified status and rebuilding V2 catalog shards.
Only designed for ephemeral GitHub Actions checkout, NEVER the operator's PC.
"""
from collections import Counter
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = "incoming/approved_video_links.json"
STATE = "incoming/missing_search_state.json"
SCOUT_STATUS = "v2/missing-search-status.json"


def git(*args, check=True, timeout=90):
    p = subprocess.run(["git", *args], cwd=ROOT, capture_output=True,
                       text=True, encoding="utf-8", errors="replace", timeout=timeout)
    if check and p.returncode:
        raise RuntimeError(f"git {args[:3]}: {p.stderr[-700:]}")
    return p


def read_json(path):
    p = ROOT / path
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None


def git_json(path):
    p = git("show", f"origin/main:{path}", check=False)
    if p.returncode:
        return None
    return json.loads(p.stdout)


def dump_json(path, data):
    target = ROOT / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n",
                      encoding="utf-8", newline="\n")


def combine_links(remote, local):
    if not isinstance(remote, dict) or not isinstance(local, dict):
        raise ValueError("Candidate documents must be objects")
    for obj in (remote, local):
        if obj.get("schema") != 1 or obj.get("verified") is not False or not isinstance(obj.get("links"), dict):
            raise ValueError("Video manifest schema mismatch")
    result = dict(remote)
    links = dict(remote["links"])
    conflicts = []
    additions = 0
    for n, vid in local["links"].items():
        if n not in links:
            links[n] = vid
            additions += 1
        elif links[n] != vid:
            # Preserve already-published mapping. Conflicting URLs require review.
            conflicts.append(n)
    result["links"] = dict(sorted(links.items(), key=lambda x: int(x[0])))
    return result, additions, conflicts


def combine_state(remote, local):
    if not isinstance(local, dict):
        raise ValueError("Missing local scan progress")
    if remote is None:
        return dict(local)
    remote_pass = int(remote.get("sweepPass", 1))
    local_pass = int(local.get("sweepPass", 1))
    if remote_pass != local_pass:
        return dict(local if local_pass > remote_pass else remote)
    result = dict(remote if str(remote.get("lastRun", "")) > str(local.get("lastRun", "")) else local)
    for name in ("일본곡", "팝송", "가요", "기타"):
        left = int(remote.get("cursors", {}).get(name, 0))
        right = int(local.get("cursors", {}).get(name, 0))
        result.setdefault("cursors", {})[name] = max(left, right)
    # When a cursor wraps, the higher value is preferred once; the next scan
    # resumes after it and wraps naturally when exhausted.
    result["retryNumbers"] = list(dict.fromkeys(
        [str(x) for x in remote.get("retryNumbers", [])] +
        [str(x) for x in local.get("retryNumbers", [])]
    ))[:250]
    examined = {str(x) for x in remote.get("sweepScannedNumbers", [])}
    examined.update(str(x) for x in local.get("sweepScannedNumbers", []))
    result["sweepScannedNumbers"] = sorted(examined, key=int)
    result["sweepInitialMissing"] = max(
        int(remote.get("sweepInitialMissing", 0)),
        int(local.get("sweepInitialMissing", 0))
    )
    result["sweepRemainingToExamine"] = max(
        0, result["sweepInitialMissing"] - len(examined)
    )
    result["sweepComplete"] = result["sweepRemainingToExamine"] == 0
    for name in ("runs", "totalSearches", "totalNewCandidates"):
        result[name] = max(int(remote.get(name, 0)), int(local.get(name, 0)))
    result["schema"] = 1
    return result


def combine_report(remote, local):
    if not remote:
        return local
    if not local:
        return remote
    return local if str(local.get("checkedAt", "")) >= str(remote.get("checkedAt", "")) else remote


def main():
    if os.environ.get("GITHUB_ACTIONS") != "true":
        raise RuntimeError("Safety: publish script runs only inside GitHub Actions")
    local_manifest = read_json(MANIFEST)
    local_state = read_json(STATE)
    local_report = read_json(SCOUT_STATUS)
    if not local_manifest or not local_state:
        raise ValueError("Missing search output")
    git("config", "user.name", "TORI Catalog Bot")
    git("config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com")
    for attempt in range(1, 5):
        git("fetch", "origin", "main", timeout=60)
        remote_manifest = git_json(MANIFEST)
        remote_state = git_json(STATE)
        remote_report = git_json(SCOUT_STATUS)
        if remote_manifest is None:
            raise RuntimeError("Public candidate manifest missing on origin/main")
        merged, additions, conflicts = combine_links(remote_manifest, local_manifest)
        merged_state = combine_state(remote_state, local_state)
        merged_report = combine_report(remote_report, local_report)
        git("reset", "--hard", "origin/main")
        dump_json(MANIFEST, merged)
        dump_json(STATE, merged_state)
        if merged_report:
            dump_json(SCOUT_STATUS, merged_report)
        # Rebuild source-of-truth network catalog from union after remote refresh.
        p = subprocess.run([sys.executable, str(ROOT / "tools/tori_catalog_autosync.py"),
                            "--apply", "--no-rss"], cwd=ROOT,
                           capture_output=True, text=True, timeout=120)
        if p.returncode:
            raise RuntimeError("Catalog reconciliation failed: " + p.stderr[-600:])
        print("MERGED", {"attempt": attempt, "newVideoLinks": additions,
                         "conflictsKeptPublished": conflicts[:10]}, flush=True)
        git("add", MANIFEST, STATE, SCOUT_STATUS, "v2", "status.json")
        git("diff", "--cached", "--check")
        if git("diff", "--cached", "--quiet", check=False).returncode == 0:
            print("NO_PUBLIC_CHANGES", flush=True)
            return
        git("commit", "-m", "chore(tori): merge scanned video candidates and catalog progress")
        pushed = git("push", "origin", "HEAD:main", check=False, timeout=90)
        if pushed.returncode == 0:
            print("PUSH_SUCCESS", git("rev-parse", "--short", "HEAD").stdout.strip(),
                  flush=True)
            return
        print("PUSH_RETRY", attempt, pushed.stderr[-330:], flush=True)
        time.sleep(min(3, attempt))
    raise RuntimeError("GitHub push rejected 4 times; preserving prior published data")


if __name__ == "__main__":
    main()
