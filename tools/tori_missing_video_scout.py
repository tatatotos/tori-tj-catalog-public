#!/usr/bin/env python3
"""TORI backlog scout: bounded, resumable search for currently missing video IDs.

Use only previously authorized TJ catalog metadata. Candidate IDs require strict
song, artist and known karaoke channel identity. Never guarantee VRChat playback.
"""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from html import unescape
import json
import os
from pathlib import Path
import re
import subprocess
import unicodedata
from urllib.parse import urlencode
from urllib.request import Request, urlopen

CHANNELS = {
    "TJ": "UCZUhx8ClCv6paFW7qi3qljg",
    "KY": "UCDqaUIUSJP5EVMEI178Zfag",
    "JAPANESE": "UC1tk9F5-MGXEq4LWnjmrtpA",
    "ZZANG": "UCzv4mCu3YS_9WjAWSt9Xg9Q",
}
CATEGORY_ORDER = ("일본곡", "팝송", "가요")
VALID_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
VERSION = re.compile(
    r"(?i)\b(?:disco|remix|remake|live|rock\s*ver|club\s*ver|acoustic\s*ver|"
    r"male\s*key|female\s*key|melody\s*off|guide\s*vocal)\b|"
    r"리믹스|리메이크|남자키|여자키|반키|키업|키다운|멜로디제거"
)
ENDING_INFO = re.compile(
    r"(?i)\s*[(（][^()（）]{0,70}"
    r"(?:OST|삽입곡|주제가|오프닝|엔딩|드라마|영화|애니메이션|OP|ED|"
    r"opening|ending|SLAM DUNK|進撃の巨人|名探偵コナン|犬夜叉|ドラゴンボール)"
    r"[^()（）]{0,50}[)）]\s*$"
)
ALIAS_ENGLISH = re.compile(r"\s*[(（][A-Za-z ,.'\-\s]{2,100}[)）]\s*$")


def stamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def norm(s):
    return "".join(c for c in unicodedata.normalize("NFKC", unescape(str(s)).casefold())
                   if c.isalnum())


def title_key(s):
    text = str(s).strip()
    text = ENDING_INFO.sub("", text)
    return norm(text)


def artist_key(s):
    text = str(s).strip()
    if re.search("[가-힣]", text):
        text = ALIAS_ENGLISH.sub("", text)
    text = re.sub(r"(?i)\s*\((?:feat\.?|ft\.?|featuring)\s+[^)]*\)", "", text)
    text = re.sub(r"(?i)\s*\((?:KY|TJ)\.\s*\d+\)", "", text)
    return norm(text)


def parse_result(obj, category):
    video_id = obj.get("id") or obj.get("videoId")
    channel = obj.get("channel_id") or obj.get("channelId")
    raw = unescape(str(obj.get("title", ""))).strip()
    if not VALID_ID.fullmatch(str(video_id)) or channel not in CHANNELS.values():
        return None
    if not raw:
        return None
    if category == "가요" and channel in (CHANNELS["TJ"], CHANNELS["KY"]):
        if channel == CHANNELS["TJ"]:
            match = re.match(r"^\[TJ노래방\]\s*(.+?)\s+[-–—]\s+(.+?)"
                             r"\s*(?:/\s*TJ\s*Karaoke)?\s*$", raw, re.I)
        else:
            match = re.match(r"^\[(?:KY ENTERTAINMENT|KY 금영노래방)\]\s*"
                             r"(.+?)\s+[-–—]\s+(.+?)"
                             r"\s*(?:/\s*KY\s*Karaoke)?\s*$", raw, re.I)
        if not match:
            return None
        song, artist = match.groups()
        artist = re.sub(r"(?i)\s*\(KY\.\s*\d+\)\s*$", "", artist).strip()
        return video_id, channel, song.strip(), artist, raw
    if category == "일본곡" and channel == CHANNELS["JAPANESE"]:
        match = re.match(r"^【カラオケ】\s*(.+?)\s*/\s*(.+?)\s*$", raw)
        if match:
            return video_id, channel, match.group(1), match.group(2), raw
    if category == "팝송" and channel == CHANNELS["ZZANG"]:
        if not (re.search(r"(?i)\bkaraoke\s*version\b", raw)
                and re.search(r"(?i)\binstrumental\b|MR/Inst", raw)):
            return None
        match = re.match(r"^(.+?)\s+[-–—]\s+(.+?)"
                         r"\s*\((?:Instrumental|MR/Inst\.?)\)"
                         r"\s*\(Karaoke Version\)\s*$", raw, re.I)
        if match:
            return video_id, channel, match.group(2), match.group(1), raw
    return None


def pick_video(row, records):
    category = row[4]
    title, artist = row[1:3]
    # An explicit remix/disco/live version must also appear in the actual video title.
    # Never silently delete arrangement tags when comparing.
    special_version = bool(VERSION.search(title))
    accepted = {}
    for record in records:
        parsed = parse_result(record, category)
        if not parsed:
            continue
        vid, channel, found_title, found_artist, raw = parsed
        if special_version:
            if norm(found_title) != norm(title):
                continue
        elif title_key(found_title) != title_key(title):
            continue
        if artist_key(found_artist) != artist_key(artist):
            continue
        accepted[vid] = (channel, raw)
    if len(accepted) != 1:
        return None, "ambiguous" if accepted else "no-exact-approved-karaoke"
    vid, (channel, raw) = next(iter(accepted.items()))
    return {"videoId": vid, "channel": channel, "title": raw}, "exact"


def pick_fallback(row, records):
    """Second sweep: explicit karaoke/MR label plus exact title and artist.
    No cover, tutorial, vocal guide, altered key or alternate version.
    """
    strict, reason = pick_video(row, records)
    if strict or reason == "ambiguous":
        return strict, reason
    found = {}
    for record in records:
        vid = str(record.get("id") or record.get("videoId") or "")
        channel = str(record.get("channel_id") or record.get("channelId") or "")
        raw = unescape(str(record.get("title", ""))).strip()
        if not VALID_ID.fullmatch(vid) or not channel:
            continue
        if re.search(r"(?i)\b(?:cover|tutorial|reaction|vocal guide|with vocals|male key|female key|shorts|sped up|slowed|lyrics video)\b|커버|레슨|가이드보컬|남자키|여자키|키업|키다운|歌ってみた", raw):
            continue
        # Require a clearly labelled backing track, not a regular music video.
        marker = r"(?i)(?:karaoke(?: version)?|instrumental(?: version)?|MR(?:/Inst\.?)?|노래방|반주|カラオケ|オフボーカル|off vocal)"
        if not re.search(marker, raw):
            continue
        clean = re.sub(r"(?i)^\s*[\[【(（][^]】)）]*(?:karaoke|노래방|カラオケ|금영|KY ENTERTAINMENT)[^]】)）]*[\]】)）]\s*", "", raw)
        clean = re.sub(r"(?i)\s*/\s*(?:TJ|KY)\s+Karaoke\s*$", "", clean)
        clean = re.sub(r"(?i)\s*\(KY\.\s*\d+\)\s*$", "", clean)
        # Strip only explicit standalone format labels, leaving arrangement tags.
        for _ in range(4):
            clean = re.sub(r"\s*[\[【(（]\s*" + marker.replace("(?i)", "") + r"\s*[\]】)）]\s*$", "", clean, flags=re.I)
        clean = re.sub(r"\s*[-–—|]\s*" + marker.replace("(?i)", "") + r"\s*$", "", clean, flags=re.I)
        parts = re.split(r"\s+[-–—/|]\s+", clean, maxsplit=1)
        if len(parts) != 2:
            continue
        for title, artist in (parts, parts[::-1]):
            title_ok = norm(title) == norm(row[1]) if VERSION.search(row[1]) else title_key(title) == title_key(row[1])
            if title_ok and artist_key(artist) == artist_key(row[2]):
                rank = 0 if channel == CHANNELS["TJ"] else 1 if channel == CHANNELS["KY"] else 2 if channel in CHANNELS.values() else 3
                found[vid] = (rank, channel, raw)
                break
    if not found:
        return None, "no-exact-labelled-backing-track"
    best_rank = min(v[0] for v in found.values())
    best = [(vid, v) for vid, v in found.items() if v[0] == best_rank]
    if len(best) != 1:
        return None, "ambiguous-fallback"
    vid, (_, channel, raw) = best[0]
    return {"videoId": vid, "channel": channel, "title": raw}, "fallback-exact"


def pick_numbered_tj(row, records):
    """Trust an official upload only when its description independently identifies the song."""
    found = {}
    number = str(row[0])
    for record in records:
        vid = str(record.get("id") or record.get("videoId") or "")
        channel = record.get("channel_id") or record.get("channelId")
        raw = unescape(str(record.get("title") or "")).strip()
        if (channel != CHANNELS["TJ"] or not VALID_ID.fullmatch(vid)
                or not re.match(r"^\[TJ노래방\]", raw, re.I)
                or re.search(r"(?i)남자키|여자키|키업|키다운|가이드보컬|vocal guide|tutorial|shorts", raw)):
            continue
        description = unescape(str(record.get("description") or ""))
        numbers = set(re.findall(r"(?im)^[ \t]*TJ[ \t]*노래방[ \t]*곡번호[. \t:：]*([0-9]+)[ \t]*\r?$",
                                 description))
        if numbers != {number}:
            continue
        for line in description.splitlines()[:12]:
            parts = re.split(r"\s+(?:--|[-–—])\s+", line.strip(), maxsplit=1)
            if (len(parts) == 2 and norm(parts[0]) == norm(row[1])
                    and artist_key(parts[1]) == artist_key(row[2])):
                found[vid] = {"videoId": vid, "channel": channel, "title": raw}
                break
    if len(found) != 1:
        return None, "ambiguous-tj-number" if found else "no-exact-tj-number-description"
    return next(iter(found.values())), "official-tj-number-description"


def youtube_query(row):
    title, artist, category = str(row[1]), str(row[2]), row[4]
    plain_title = ENDING_INFO.sub("", title).strip()
    # Recheck remaining songs with provider-specific search terms.
    artist = re.sub(r"(?i)\s*\((?:feat\.?|ft\.?|featuring)\s+[^)]*\)", "", artist).strip()
    if os.getenv("TORI_SCOUT_PASS") == "3":
        return f"TJ노래방 {row[0]} {plain_title}"
    if os.getenv("TORI_SCOUT_PASS") == "2":
        if category == "일본곡":
            return f"{plain_title} {artist} カラオケ off vocal"
        if category == "팝송":
            return f"{artist} {plain_title} karaoke backing track"
        return f"{plain_title} {artist} 노래방 MR 반주"
    if category == "일본곡":
        return f"【カラオケ】 {plain_title} {artist}"
    if category == "팝송":
        return f"{artist} {plain_title} instrumental karaoke"
    return f"{plain_title} {artist} 금영 노래방"


def search_ytdlp(row, exe, timeout):
    args = [exe, "--ignore-config", "--flat-playlist", "--no-warnings",
            "--skip-download", "--no-playlist", "--socket-timeout", "7",
            "--retries", "0", "--extractor-retries", "0", "-j",
            ("ytsearch16:" if os.getenv("TORI_SCOUT_PASS") in ("2", "3") else "ytsearch8:") + youtube_query(row)]
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    try:
        result = subprocess.run(args, capture_output=True, timeout=timeout,
                                env=env, check=False)
    except (subprocess.TimeoutExpired, OSError) as exc:
        return None, str(exc)[:200]
    records = []
    for b in result.stdout.splitlines():
        try:
            record = json.loads(b.decode("utf-8", errors="replace"))
            if isinstance(record, dict):
                records.append(record)
        except (ValueError, TypeError):
            continue
    if result.returncode != 0 and not records:
        err = result.stderr.decode("utf-8", errors="replace")[-400:]
        return None, err or "yt-dlp-search-error"
    if os.getenv("TORI_SCOUT_PASS") == "3" and not pick_numbered_tj(row, records)[0]:
        # Flat search may omit descriptions. Inspect at most one plausible official result;
        # missing/unavailable detail is not evidence and must not become a link.
        official = [r for r in records if r.get("channel_id") == CHANNELS["TJ"]
                    and VALID_ID.fullmatch(str(r.get("id", "")))
                    and str(r.get("title", "")).startswith("[TJ노래방]")]
        if len(official) == 1:
            try:
                details = subprocess.run(
                    [exe, "--ignore-config", "--skip-download", "--no-playlist",
                     "--socket-timeout", "6", "--retries", "0", "--extractor-retries", "0",
                     "-j", "https://www.youtube.com/watch?v=" + official[0]["id"]],
                    capture_output=True, env=env, timeout=min(10, max(1, timeout / 3)),
                    check=False)
                if details.returncode == 0:
                    result = json.loads(details.stdout)
                    if isinstance(result, dict) and result.get("id") == official[0]["id"]:
                        records.append(result)
            except (subprocess.TimeoutExpired, OSError, ValueError, TypeError):
                pass
    return records, None


def search_api(row, key, timeout):
    # Optional official YouTube Data API mode. No OAuth or Google account data.
    query = youtube_query(row)
    url = "https://www.googleapis.com/youtube/v3/search?" + urlencode({
        "part": "snippet", "type": "video", "maxResults": 12,
        "q": query, "key": key,
    })
    try:
        with urlopen(Request(url, headers={"User-Agent": "TORI-TJ-Search/1.0"}),
                     timeout=timeout) as response:
            data = json.loads(response.read(200000))
        records = []
        for item in data.get("items", []):
            video_id = item.get("id", {}).get("videoId")
            snippet = item.get("snippet", {})
            records.append({"id": video_id, "channel_id": snippet.get("channelId"),
                            "title": snippet.get("title", ""),
                            "description": snippet.get("description", "")})
        return records, None
    except Exception as exc:
        return None, str(exc)[:250]


def candidates(root):
    missing = {category: [] for category in CATEGORY_ORDER}
    if os.getenv("TORI_SCOUT_PASS") == "3":
        missing["기타"] = []
    by_number = {}
    for path in sorted((root / "v2/number").glob("*/*.json")):
        page = json.loads(path.read_text(encoding="utf-8"))
        for row in page.get("songs", []):
            if len(row) >= 8:
                number = str(row[0])
                if number in by_number:
                    earlier = by_number[number]
                    if tuple(earlier[1:3]) != tuple(row[1:3]) or earlier[5] != row[5]:
                        raise ValueError("Inconsistent duplicate TJ number " + number)
                by_number[number] = row
    for row in by_number.values():
        if not row[5] and row[4] in missing:
            missing[row[4]].append(row)
    for rows in missing.values():
        rows.sort(key=lambda r: int(r[0]))
    return missing


def next_batch(missing, cursors, quotas):
    chosen = []
    ends = dict(cursors)
    for category in missing:
        rows = missing[category]
        if not rows:
            continue
        cursor = int(cursors.get(category, 0))
        idx = next((i for i, row in enumerate(rows) if int(row[0]) > cursor), 0)
        picks = [rows[(idx + i) % len(rows)] for i in range(min(quotas.get(category, 0), len(rows)))]
        if picks:
            ends[category] = int(picks[-1][0])
            chosen.extend(picks)
    return chosen, ends


def write_json(path, obj):
    target = json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n"
    if path.is_file() and path.read_text(encoding="utf-8") == target:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(target, encoding="utf-8", newline="\n")
    os.replace(temp, path)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--limit", type=int, default=60)
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--timeout", type=int, default=30)
    parser.add_argument("--yt-dlp", default="yt-dlp")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--fixture", type=Path)
    args = parser.parse_args()
    root = args.root.resolve()
    state_path = root / "incoming/missing_search_state.json"
    state = (json.loads(state_path.read_text(encoding="utf-8"))
             if state_path.exists() else {})
    if state.get("schema", 1) != 1:
        raise ValueError("Incompatible search state")
    if args.limit < 1 or args.limit > 120 or args.workers < 1 or args.workers > 5:
        raise ValueError("Search limit 1..120 and workers 1..5")
    missing = candidates(root)
    sweep_pass = int(os.getenv("TORI_SCOUT_PASS", "1"))
    if int(state.get("sweepPass", 1)) != sweep_pass:
        state = {k: state.get(k, 0) for k in ("runs", "totalSearches", "totalNewCandidates")}
    sweep_seen = {str(n) for n in state.get("sweepScannedNumbers", [])}
    sweep_total = max(int(state.get("sweepInitialMissing", 0)), len(sweep_seen | {str(r[0]) for rows in missing.values() for r in rows}))
    missing_unscanned = {
        category: [row for row in rows if str(row[0]) not in sweep_seen]
        for category, rows in missing.items()
    }
    missing_by_number = {str(row[0]): row for rows in missing_unscanned.values() for row in rows}
    previous_retry = list(dict.fromkeys(str(n) for n in state.get("retryNumbers", [])))
    retry_rows = [missing_by_number[n] for n in previous_retry if n in missing_by_number]
    retry_rows = retry_rows[:max(1, args.limit // 4)]
    fresh_limit = args.limit - len(retry_rows)
    jpn_limit = fresh_limit * 5 // 10
    pop_limit = fresh_limit * 3 // 10
    quotas = {"일본곡": jpn_limit, "팝송": pop_limit,
              "가요": fresh_limit - jpn_limit - pop_limit}
    fresh, new_cursors = next_batch(missing_unscanned, state.get("cursors", {}), quotas)
    retry_ids = {str(row[0]) for row in retry_rows}
    selected = retry_rows + [row for row in fresh if str(row[0]) not in retry_ids]
    # Redistribute unused quotas when some genres have been fully examined.
    if len(selected) < args.limit:
        selected_ids = {str(row[0]) for row in selected}
        for category in missing_unscanned:
            for row in missing_unscanned[category]:
                if len(selected) >= args.limit:
                    break
                if str(row[0]) not in selected_ids:
                    selected.append(row)
                    selected_ids.add(str(row[0]))
                    new_cursors[category] = int(row[0])
            if len(selected) >= args.limit:
                break
    if args.dry_run and not args.fixture:
        print(json.dumps({"dryRun": True, "selected": len(selected),
                          "examples": [[r[0], r[4], r[1]] for r in selected[:5]]},
                         ensure_ascii=False))
        return
    fixture = {}
    if args.fixture:
        fixture = json.loads(args.fixture.read_text(encoding="utf-8"))
    api_key = os.getenv("TORI_YOUTUBE_API_KEY", "").strip()
    method = "fixture" if args.fixture else "youtube-data-api" if api_key else "yt-dlp"
    accepted = {}
    outcomes = Counter()

    def lookup(row):
        if args.fixture:
            return fixture.get(str(row[0]), []), None
        if api_key:
            return search_api(row, api_key, args.timeout)
        return search_ytdlp(row, args.yt_dlp, args.timeout)

    # Run in bounded chunks. On service errors, stop instead of treating failures
    # as NOT_FOUND or exhausting the entire catalog.
    blocked = False
    searched = []
    searched_ids = set()
    errors_seen = set()
    for start in range(0, len(selected), max(1, args.workers * 3)):
        chunk = selected[start:start + args.workers * 3]
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            future_map = {pool.submit(lookup, row): row for row in chunk}
            for future in as_completed(future_map):
                row = future_map[future]
                try:
                    videos, error = future.result()
                except Exception as exc:
                    videos, error = None, str(exc)[:250]
                if error is not None:
                    blocked = True
                    errors_seen.add(str(row[0]))
                    outcomes["errors"] += 1
                    print("SEARCH_ERROR", row[0], error[:200], flush=True)
                    continue
                searched.append(row)
                searched_ids.add(str(row[0]))
                picker = {2: pick_fallback, 3: pick_numbered_tj}.get(sweep_pass, pick_video)
                match, reason = picker(row, videos)
                outcomes[reason] += 1
                if match:
                    accepted[str(row[0])] = match["videoId"]
        print("SCOUT_BATCH", min(start + len(chunk), len(selected)),
              "matches", len(accepted), "errors", outcomes["errors"], flush=True)
        if blocked:
            break

    manifest_path = root / "incoming/approved_video_links.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    links = manifest.get("links", {})
    if manifest.get("schema") != 1 or manifest.get("verified") is not False or not isinstance(links, dict):
        raise ValueError("Unexpected video candidate manifest")
    additions = 0
    for number, vid in accepted.items():
        if number not in links:
            links[number] = vid
            additions += 1
    manifest["links"] = dict(sorted(links.items(), key=lambda item: int(item[0])))
    # Always advance fresh search cursors while persisting unsearched/error
    # songs in a bounded retry queue. An isolated failure must not freeze scans.
    advanced = new_cursors
    pending_retry = list(dict.fromkeys(
        [n for n in previous_retry if n in missing_by_number and n not in searched_ids]
        + [str(row[0]) for row in selected if str(row[0]) not in searched_ids]
    ))[:250]
    updated_seen = sweep_seen | searched_ids
    unexamined_count = sum(
        1 for rows in missing.values() for row in rows
        if str(row[0]) not in updated_seen
    )
    next_state = {
        "schema": 1, "sweepPass": sweep_pass, "cursors": advanced, "retryNumbers": pending_retry,
        "sweepScannedNumbers": sorted(updated_seen, key=int),
        "sweepInitialMissing": sweep_total,
        "sweepRemainingToExamine": unexamined_count,
        "sweepComplete": unexamined_count == 0,
        "lastRun": stamp(), "lastMethod": method,
        "runs": int(state.get("runs", 0)) + 1,
        "totalSearches": int(state.get("totalSearches", 0)) + len(searched),
        "totalNewCandidates": int(state.get("totalNewCandidates", 0)) + additions,
    }
    report = {
        "schema": 1, "sweepPass": sweep_pass, "checkedAt": stamp(), "method": method,
        "remainingBefore": sum(len(x) for x in missing.values()),
        "searched": len(searched), "selected": len(selected),
        "newStrictVideoCandidates": additions, "pausedForProviderErrors": blocked,
        "newCandidateExamples": [{"number": n, "videoId": vid}
                                 for n, vid in list(accepted.items())[:15]],
        "retryQueueSize": len(pending_retry),
        "sweepInitialMissing": sweep_total,
        "sweepExamined": len(updated_seen),
        "sweepRemainingToExamine": unexamined_count,
        "sweepComplete": unexamined_count == 0,
        "outcomes": dict(outcomes), "cursors": advanced,
        "verifiedVRChatPlayable": False,
        "notes": ("Official TJ upload; exact number, title and artist in description; playback not tested"
                  if sweep_pass == 3 else
                  "Exact title and artist; explicit backing track label for pass 2; playback not tested"),
    }
    if not args.dry_run:
        write_json(manifest_path, manifest)
        write_json(state_path, next_state)
        write_json(root / "v2/missing-search-status.json", report)
    print("SCOUT_RESULT", json.dumps(report, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
