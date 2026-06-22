import json
import re
from typing import Dict, List, Set, Union
from urllib.request import Request, urlopen


PLAYLIST_IDS = [
    "57EG9lWmdn7HHofXuQVsow",
    "0JFatPoPq82gNcPa4esOzj",
    "2nzVCXza1cHdl0jk7vmdNQ",
    "3XDx4ZH82386rU1QKqWV2Q",
    "1H3AmBXPtLgPOwwf1WvUYb",
]


def fetch_text(url: str) -> str:
    req = Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urlopen(req, timeout=60) as r:
        return r.read().decode("utf-8", "replace")


def scrape_track_ids_from_playlist(pid: str) -> List[str]:
    # Jina proxy gives us a stable text snapshot + permissive CORS, and it tends to
    # contain open.spotify.com/track/<id> links we can regex out.
    text = fetch_text(f"https://r.jina.ai/https://open.spotify.com/playlist/{pid}")
    ids = re.findall(r"open\.spotify\.com/track/([A-Za-z0-9]{22})", text)
    # keep order, dedupe
    return list(dict.fromkeys(ids))


def scrape_artist_title_pairs_from_playlist(pid: str) -> List[List[str]]:
    """
    Parse Jina's Markdown snapshot:
      [Track Title](https://open.spotify.com/track/<id>)
      [Artist1](https://open.spotify.com/artist/<id>), [Artist2](...)
    We only keep the first artist to match how npc.fm normalizes user tracks.
    """
    text = fetch_text(f"https://r.jina.ai/https://open.spotify.com/playlist/{pid}")
    lines = [l.strip() for l in text.splitlines() if l.strip()]

    track_re = re.compile(
        r"^\[(?P<title>[^\]]+)\]\(https://open\.spotify\.com/track/(?P<id>[A-Za-z0-9]{22})"
    )
    artist_link_re = re.compile(
        r"\[(?P<name>[^\]]+)\]\(https://open\.spotify\.com/artist/[A-Za-z0-9]{22}\)"
    )

    out: List[List[str]] = []
    for i, line in enumerate(lines):
        m = track_re.match(line)
        if not m:
            continue
        title = (m.group("title") or "").strip()
        if not title:
            continue

        # Find next line that contains artist links.
        artist_line = ""
        for j in range(i + 1, min(i + 6, len(lines))):
            if "open.spotify.com/artist/" in lines[j]:
                artist_line = lines[j]
                break
        if not artist_line:
            continue

        artists = [a.group("name").strip() for a in artist_link_re.finditer(artist_line)]
        if not artists:
            continue
        first_artist = artists[0]
        out.append([first_artist, title])

    # Deduplicate while preserving order.
    seen: Set[str] = set()
    dedup: List[List[str]] = []
    for a, t in out:
        k = norm(a + t)
        if not k or k in seen:
            continue
        seen.add(k)
        dedup.append([a, t])
    return dedup


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def main() -> None:
    merged: List[List[str]] = []
    seen: Set[str] = set()
    per: Dict[str, Union[int, str]] = {}

    for pid in PLAYLIST_IDS:
        try:
            pairs = scrape_artist_title_pairs_from_playlist(pid)
            per[pid] = len(pairs)
            for artist, title in pairs:
                k = norm(artist + title)
                if not k or k in seen:
                    continue
                seen.add(k)
                merged.append([artist, title])
        except Exception as e:
            per[pid] = f"ERR:{e}"

    with open("tiktok_seed_scraped.json", "w", encoding="utf-8") as f:
        json.dump(merged, f, ensure_ascii=False, indent=2)

    print("PER_PLAYLIST", json.dumps(per, ensure_ascii=False))
    print("TOTAL_UNIQUE", len(merged))


if __name__ == "__main__":
    main()

