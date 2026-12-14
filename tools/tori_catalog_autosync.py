#!/usr/bin/env python3
"""TORI public TJ catalog: approved song increments + official YouTube RSS metadata.

No tjmedia.com scraping. No guessing song numbers. Existing VRCUrl/shard paths stay valid.
"""
import argparse
from collections import Counter
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import unicodedata
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET

OFFICIAL_CHANNEL = "UCZUhx8ClCv6paFW7qi3qljg"
INITIALS = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ"
ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
N = re.compile(r"^[0-9]{1,8}$")
MODES = ("number", "title", "artist", "artist-alias")
CATEGORIES = {"가요": "KOR", "팝송": "ENG", "일본곡": "JPN", "기타": "ETC"}


def packed(x):
    return json.dumps(x, ensure_ascii=False, separators=(",", ":"))


def key(x):
    return "".join(c for c in unicodedata.normalize("NFKC", str(x).casefold()) if c.isalnum())


def artist_key(x):
    x = re.sub(r"(?i)\s*\((?:feat\.?|ft\.?|featuring)\s*[^)]*\)", "", x)
    return key(x)


def bucket(query):
    first = query[0]
    value = ord(first)
    index = (value - 0xAC00) // 588 if 0xAC00 <= value <= 0xD7A3 else INITIALS.find(first)
    start = f"h{index:02d}" if index >= 0 else first if first in "abcdefghijklmnopqrstuvwxyz0123456789" else "_"
    if len(query) == 1:
        return start
    code = ord(query[1])
    if 0xAC00 <= code <= 0xD7A3:
        code = ord(INITIALS[(code - 0xAC00) // 588])
    return start + "-" + str(code % 8)


def routes(row):
    n = row[0]
    pairs = [("number", n[:i]) for i in range(1, min(len(n), 3) + 1)]
    for mode, text in (("title", row[1]), ("artist", row[2])):
        cleaned = str(text).strip().lower().replace(" ", "").replace("\t", "")
        if not cleaned:
            return []
        for i in range(1, min(len(cleaned), 2) + 1):
            pairs.append((mode, bucket(cleaned[:i])))
    return list(dict.fromkeys(pairs))


def utc():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def load_approved(root):
    f = root / "incoming/approved_songs.json"
    if not f.exists():
        return []
    data = json.loads(f.read_text(encoding="utf-8"))
    if data.get("schema") != 1 or not isinstance(data.get("songs"), list) or len(data["songs"]) > 250:
        raise ValueError("approved_songs.json: schema=1, 250 songs maximum")
    rows, seen = [], set()
    for item in data["songs"]:
        if not isinstance(item, dict):
            raise ValueError("Approved entry must be an object")
        n, title, artist = (str(item.get(k, "")).strip() for k in ("number", "title", "artist"))
        cat, vid = (str(item.get(k, "")).strip() for k in ("category", "videoId"))
        if (not N.fullmatch(n) or n in seen or len(title) not in range(1, 181)
                or len(artist) not in range(1, 141) or cat not in CATEGORIES
                or (vid and not ID.fullmatch(vid))):
            raise ValueError("Invalid/duplicate approved entry for number " + n)
        seen.add(n)
        rows.append([n, title, artist, bool(vid), cat, vid, CATEGORIES[cat], "OPERATOR_APPROVED_NEW_SONG"])
    return rows


def load_archived_video_candidates(root):
    """Public watch IDs only, not private source records or playable guarantees."""
    path = root / "incoming/approved_video_links.json"
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    links = data.get("links")
    if data.get("schema") != 1 or data.get("verified") is not False or not isinstance(links, dict) or len(links) > 100000:
        raise ValueError("Invalid archived video candidate manifest")
    for n, vid in links.items():
        if not N.fullmatch(n) or not isinstance(vid, str) or not ID.fullmatch(vid):
            raise ValueError("Invalid archived YouTube candidate " + str(n))
    return links


def fetch_feed():
    url = "https://www.youtube.com/feeds/videos.xml?channel_id=" + OFFICIAL_CHANNEL
    req = Request(url, headers={"User-Agent": "TORI-Songbook-FeedCheck/1.0"})
    with urlopen(req, timeout=15) as response:
        body = response.read(500000)
        if response.status != 200:
            raise ValueError("Official RSS HTTP " + str(response.status))
    root = ET.fromstring(body)
    ns = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015"}
    feed = []
    for entry in root.findall("a:entry", ns)[:20]:
        vid = entry.findtext("yt:videoId", "", namespaces=ns)
        title = entry.findtext("a:title", "", namespaces=ns)
        if ID.fullmatch(vid) and title:
            feed.append((vid, title.strip()))
    return feed


def parse_feed_title(title):
    m = re.match(r"^\[TJ노래방\]\s*(.+?)\s+[-–—]\s+(.+?)\s*/\s*TJ Karaoke$", title, re.I)
    if not m or re.search("남자키|여자키|멜로디제거|코러스|cover|shorts", title, re.I):
        return None
    return key(m.group(1)), artist_key(m.group(2))


def gather(root):
    pages = {}
    for mode in MODES:
        for path in (root / "v2" / mode).glob("*/*.json"):
            obj = json.loads(path.read_text(encoding="utf-8"))
            if obj.get("schema") != 2 or obj.get("mode") != mode:
                raise ValueError("Unexpected public shard " + str(path))
            pages[path] = obj
    master = {}
    for p, obj in pages.items():
        if obj["mode"] != "number":
            continue
        for row in obj.get("songs", []):
            if len(row) < 8:
                raise ValueError("Short song entry in " + str(p))
            n = str(row[0])
            if n in master and tuple(master[n][1:3]) != tuple(row[1:3]):
                raise ValueError("Existing TJ number collision " + n)
            master[n] = list(row[:8])
    return pages, master


def accept(page, row):
    test = dict(page)
    test["songs"] = page["songs"] + [row]
    test["revision"] = "0" * 12
    return len(test["songs"]) <= 500 and len(packed(test).encode("utf-8")) + 1 <= 98304


def choose_route(pages, root, mode, route, row):
    folder = root / "v2" / mode / route
    paths = sorted((p for p in pages if p.parent == folder and p.stem.isdigit()),
                   key=lambda p: int(p.stem))
    for p in reversed(paths):
        if p in pages and accept(pages[p], row):
            return p
    return None


def write_json(path, obj, apply, modified):
    value = packed(obj) + "\n"
    if path.exists() and path.read_text(encoding="utf-8") == value:
        return
    modified.append(str(path))
    if apply:
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix(path.suffix + ".tmp")
        temp.write_text(value, encoding="utf-8", newline="\n")
        os.replace(temp, path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--no-rss", action="store_true")
    opts = ap.parse_args()
    root = opts.root.resolve()
    pages, master = gather(root)
    base_count = len(master)
    approved = load_approved(root)
    archived_video_candidates = load_archived_video_candidates(root)
    feed = []
    if not opts.no_rss:
        try:
            feed = fetch_feed()
        except Exception as e:
            print("WARNING: RSS unavailable; approved source still checked:", e)
    routes_changed = set()
    artist_pages_added = 0
    pending, new_numbers, pending_videos = [], [], {}
    for row in approved:
        n = row[0]
        if n in master:
            if (key(master[n][1]), artist_key(master[n][2])) != (key(row[1]), artist_key(row[2])):
                pending.append({"number": n, "reason": "song-number-identity-conflict"})
            elif row[5] and not master[n][5]:
                pending_videos[n] = (row[5], "OPERATOR_APPROVED_VIDEO_CANDIDATE")
            continue
        choices = []
        overflow = []
        for mode, route in routes(row):
            target = choose_route(pages, root, mode, route, row)
            if target is None and mode == "artist":
                folder = root / "v2" / mode / route
                existing = sorted((p for p in pages if p.parent == folder and p.stem.isdigit()),
                                  key=lambda p: int(p.stem))
                if existing and [int(p.stem) for p in existing] == list(range(len(existing))):
                    page = len(existing)
                    target = folder / f"{page}.json"
                    obj = {"schema": 2, "provider": "TJ", "mode": mode, "key": route,
                           "page": page, "pages": page + 1, "songs": []}
                    if accept(obj, row):
                        overflow.append((target, obj, existing))
                    else:
                        target = None
            if target is None:
                pending.append({"number": n, "reason": "missing-or-full-baked-shard",
                                "route": mode + "/" + route})
                choices = []
                break
            choices.append(target)
        if not choices or len(choices) < 5:
            continue
        for target, obj, existing in overflow:
            for p in existing:
                pages[p]["pages"] = obj["pages"]
                routes_changed.add(p)
            pages[target] = obj
            artist_pages_added += 1
        master[n] = list(row)
        new_numbers.append(n)
        for p in choices:
            pages[p]["songs"].append(list(row))
            routes_changed.add(p)

    for n, vid in archived_video_candidates.items():
        if n in master and not master[n][5]:
            pending_videos.setdefault(n, (vid, "TORI_ARCHIVE_CANDIDATE_UNVERIFIED"))

    artist_title = {}
    for n, row in master.items():
        artist_title.setdefault((key(row[1]), artist_key(row[2])), []).append(n)
    matched_rss = 0
    ambiguous = 0
    for video_id, title in feed:
        parsed = parse_feed_title(title)
        if parsed is None:
            continue
        nums = artist_title.get(parsed, [])
        if len(nums) > 1:
            ambiguous += 1
        elif len(nums) == 1:
            n = nums[0]
            current_candidate = pending_videos.get(n)
            if not master[n][5] and (current_candidate is None or
                    current_candidate[1] == "TORI_ARCHIVE_CANDIDATE_UNVERIFIED"):
                pending_videos[n] = (video_id, "OFFICIAL_TJ_RSS_EXACT_TITLE_ARTIST")
                matched_rss += 1

    updated_videos = 0
    added_from_archive = 0
    accepted_video_links = {}
    for n, candidate in pending_videos.items():
        if n not in master or master[n][5]:
            continue
        vid, source_status = candidate
        master[n][3], master[n][5], master[n][7] = True, vid, source_status
        accepted_video_links[n] = (vid, source_status)
        updated_videos += 1
        if source_status == "TORI_ARCHIVE_CANDIDATE_UNVERIFIED":
            added_from_archive += 1
    # One complete pass through the 3k shards: avoids O(18k x all songs).
    for p, obj in pages.items():
        changed_here = False
        for row in obj["songs"]:
            candidate = accepted_video_links.get(str(row[0]))
            if candidate is not None and not row[5]:
                row[3], row[5], row[7] = True, candidate[0], candidate[1]
                changed_here = True
        if changed_here:
            routes_changed.add(p)

    modified = []
    for p in sorted(routes_changed):
        obj = pages[p]
        obj["revision"] = hashlib.sha256(packed(obj["songs"]).encode("utf-8")).hexdigest()[:12]
        write_json(p, obj, opts.apply, modified)
    category_synced = sync_category_video_fields(root, master, opts.apply, modified)
    if new_numbers:
        p = root / "v2/info.json"
        info = json.loads(p.read_text(encoding="utf-8"))
        info["songs"] = len(master)
        if artist_pages_added and isinstance(info.get("files"), int):
            info["files"] += artist_pages_added
        info["actualLargestFileRows"] = max(len(x["songs"]) for x in pages.values())
        info["actualLargestFileBytes"] = max(len(packed(x).encode("utf-8")) + 1 for x in pages.values())
        write_json(p, info, opts.apply, modified)
    if new_numbers or updated_videos:
        p = root / "status.json"
        if p.exists():
            status = json.loads(p.read_text(encoding="utf-8"))
            status["songs"] = len(master)
            status["checkedAt"] = utc()
            if new_numbers:
                status["networkV2"] = info
            status["categories"] = dict(Counter(row[4] for row in master.values()))
            status["links"] = dict(Counter(row[7] for row in master.values()))
            status["verifiedDirectLinks"] = sum(
                row[7] == "NUMBER_TITLE_ARTIST_VERIFIED" for row in master.values()
            )
            write_json(p, status, opts.apply, modified)
    report = {
        "schema": 1, "checkedAt": utc(), "baseSongs": base_count,
        "publishedSongCount": len(master), "newSongCount": len(new_numbers),
        "catalogVideoCandidates": sum(bool(row[5]) for row in master.values()),
        "songsWithoutVideoCandidate": sum(not bool(row[5]) for row in master.values()),
        "newVideoCandidates": updated_videos, "archivedVideoCandidatesMirrored": added_from_archive,
        "officialRSSItems": len(feed),
        "officialRSSMatches": matched_rss, "ambiguousSkipped": ambiguous,
        "pendingApproved": pending,
        "playbackRequiresEditorBakedVRCUrl": True,
        "existingWorldShardPathsPreserved": True,
        "categoryVideoFieldsSynchronized": category_synced,
    }
    write_json(root / "v2/auto-update-status.json", report, opts.apply, modified)
    if new_numbers and opts.apply and (root / "tools/tori_artist_alias_index.py").exists():
        import tori_artist_alias_index
        tori_artist_alias_index.main(root, True)
        if (root / "tools/tori_artist_alias_legacy.py").exists():
            import tori_artist_alias_legacy
            tori_artist_alias_legacy.main(root, True)
    print(json.dumps({**report, "filesToWrite": len(modified), "applied": opts.apply},
                     ensure_ascii=False, indent=2))


def sync_category_video_fields(root, master, apply, modified):
    """Fill stale browser video fields without changing existing URLs or paths."""
    pending = []
    count = 0
    for path in sorted((root / "v2/category").glob("*/*.json")):
        obj = json.loads(path.read_text(encoding="utf-8"))
        if obj.get("schema") != 2 or obj.get("mode") != "category":
            raise ValueError("Unexpected category shard")
        changed = False
        for row in obj["songs"]:
            canonical = master.get(str(row[0]))
            if canonical is None or tuple(row[1:3]) != tuple(canonical[1:3]):
                raise ValueError("Category identity conflict " + str(row[0]))
            if row[5] and row[5] != canonical[5]:
                raise ValueError("Existing category video conflict " + str(row[0]))
            if not row[5] and canonical[5]:
                row[3], row[5], row[7] = canonical[3], canonical[5], canonical[7]
                count += 1
                changed = True
        if changed:
            obj["revision"] = hashlib.sha256(packed(obj["songs"]).encode("utf-8")).hexdigest()[:12]
            if len(obj["songs"]) > 500 or len(packed(obj).encode("utf-8")) + 1 > 98304:
                raise ValueError("Category shard exceeds baked size limit")
            pending.append((path, obj))
    for path, obj in pending:
        write_json(path, obj, apply, modified)
    return count


if __name__ == "__main__":
    main()
