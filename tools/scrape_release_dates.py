"""Work out when each hero/sidekick was released, by scraping the official news page of every event.

A news page introduces the cards it releases under "New Character Introduction" and links each one
as live-a-hero.jp/character/<resourceName>. The event's start date is the release date. Re-run
Ether Search sections link old cards again, so those sections are skipped, and a card keeps its
earliest date when several events mention it.

Cards below 3 rarity are never introduced this way and get no date. Rarity >= 3 cards that no post
introduces are the launch cast (LAUNCH_DATE), since later pages only re-feature them; the few that are
not go in NOT_LAUNCH and get a date from MANUAL_DATES.

Usage:
    py tools/scrape_release_dates.py [--refresh] [--cache-dir zzz/release_news] \
        [--out _data/wiki/ReleaseDate.json]
"""

import argparse
import glob
import os
import re
import sys
import time

import requests
from lxml import html

from wiki_util import dumpJson, ensureDirs, loadJson

EVENTS_DIR = "_events"
CARD_MASTER = "_data/CardMaster.json"
SIDEKICK_MASTER = "_data/SidekickMaster.json"
DEFAULT_CACHE_DIR = "zzz/release_news"
DEFAULT_OUT = "_data/wiki/ReleaseDate.json"

HEADER = {"User-Agent": "LiveAHeroAPI"}
REQUEST_DELAY_SECONDS = 1

NEWS_LINK = re.compile(r"^news_link:\s*(https://live-a-hero\.jp/(?:en/)?info/(\d+))/?\s*$", re.MULTILINE)
# Read from the raw text: PyYAML converts the offset timestamp and a UTC shift could change the day.
START_DATE = re.compile(r"^event_start_time:\s*(\d{4}-\d{2}-\d{2})", re.MULTILINE)
CHARACTER_HREF = re.compile(r"/character/([^/?#]+)")
# Reprints and campaigns only feature cards that were released earlier, usually without a re-run
# heading, so their pages would give old cards a bogus date. Match the page name, not the title: the
# new event "Snow Light Revival" is a real release.
NON_RELEASE_PAGE = re.compile(r"revival|rev$|campaign", re.IGNORECASE)
NON_RELEASE_TITLE = re.compile(r"\(Reprint\)|Campaign", re.IGNORECASE)
RERUN_HEADING = re.compile(r"re-?run|復刻", re.IGNORECASE)
# News posts sometimes link a card under another name than its resourceName.
SLUG_ALIASES = {
    "rokusei": "tsuneakirookies2408",
    "exioanti": "exio",
    "galvo": "garbo",
    "hucklehero": "huckle",
}

# Rarity >= 3 cards that no linked news post introduces were there from the start.
LAUNCH_DATE = "2020-09-30"
# Cards that look like launch cast to the script but are not; give each its real date in MANUAL_DATES.
NOT_LAUNCH = {
    ("exio", "hero"),
    ("garbo", "hero"),
    ("garbo", "sidekick"),
    ("huckle", "hero"),
}
# Hand-picked dates, applied over scraped ones: {(resourceName lowercased, "hero" | "sidekick"): ("YYYY-MM-DD", "event page or note")}
MANUAL_DATES = {
}
HERO_HEADING = {"hero", "ヒーロー"}
SIDEKICK_HEADING = {"sidekick", "サイドキック"}


def load_events() -> list:
    """Return [{"page", "newsId", "url", "date"}] for release events whose news_link is an info post."""
    events = []
    for path in sorted(glob.glob(os.path.join(EVENTS_DIR, "*.md"))):
        with open(path, "r", encoding="utf-8") as f:
            text = f.read()
        link = NEWS_LINK.search(text)
        start = START_DATE.search(text)
        if not link or not start:
            continue
        page = os.path.splitext(os.path.basename(path))[0]
        title = re.search(r"^title:\s*(.*)$", text, re.MULTILINE)
        if NON_RELEASE_PAGE.search(page) or (title and NON_RELEASE_TITLE.search(title.group(1))):
            continue
        events.append({
            "page": page,
            "url": link.group(1),
            "newsId": link.group(2),
            "date": start.group(1),
        })
    return events


_last_request_time = None


def fetch_news(event: dict, cache_dir: str, refresh: bool) -> str:
    global _last_request_time
    cache_path = os.path.join(cache_dir, f"{event['newsId']}.html")
    if not refresh and os.path.exists(cache_path):
        with open(cache_path, "r", encoding="utf-8") as f:
            return f.read()

    if _last_request_time is not None:
        wait = REQUEST_DELAY_SECONDS - (time.monotonic() - _last_request_time)
        if wait > 0:
            time.sleep(wait)
    resp = requests.get(event["url"], headers=HEADER, timeout=30)
    _last_request_time = time.monotonic()
    resp.raise_for_status()
    ensureDirs(cache_path)
    with open(cache_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(resp.text)
    return resp.text


def parse_mentions(page_html: str) -> list:
    """Return [{"slug", "kinds", "rerun"}] for each character link in document order.

    `kinds` holds the Hero/Sidekick sub-headings that follow the link; it is empty when the page has
    none, which callers treat as "unknown".
    """
    doc = html.fromstring(page_html)
    mentions = []
    current = None
    section = []  # headings since the last h2, so "(Re-run)" on an h3 still covers its children

    for el in doc.body.iter("a", "h2", "h3"):
        if el.tag == "a":
            m = CHARACTER_HREF.search(el.get("href", ""))
            if not m:
                continue
            current = {
                "slug": m.group(1).lower(),
                "kinds": set(),
                "rerun": any(RERUN_HEADING.search(h) for h in section),
            }
            mentions.append(current)
            continue

        text = " ".join(el.text_content().split())
        if el.tag == "h2":
            section = [text]
        else:
            section.append(text)
        if current is not None and el.tag == "h3":
            key = text.lower()
            if key in HERO_HEADING:
                current["kinds"].add("hero")
                continue
            if key in SIDEKICK_HEADING:
                current["kinds"].add("sidekick")
                continue
        current = None

    return mentions


def card_resources() -> dict:
    """Return {"hero": {resourceName.lower()}, "sidekick": {...}} for cards that exist in the masters."""
    return {
        "hero": {c["resourceName"].lower() for c in loadJson(CARD_MASTER).values()},
        "sidekick": {c["resourceName"].lower() for c in loadJson(SIDEKICK_MASTER).values()},
    }


def build_release_dates(events: list, pages: dict, known: dict) -> tuple:
    """Return (dates, rerun_only, unknown_slugs).

    dates: {slug: {"hero"?: {"date", "event"}, "sidekick"?: {...}}}
    """
    dates = {}
    rerun_only = {}
    unknown = set()

    for event in sorted(events, key=lambda e: (e["date"], e["page"])):
        for mention in parse_mentions(pages[event["newsId"]]):
            slug = SLUG_ALIASES.get(mention["slug"], mention["slug"])
            kinds = mention["kinds"] or {"hero", "sidekick"}
            # A link can name a hero card that only exists as a sidekick or vice versa.
            kinds = {k for k in kinds if slug in known[k]}
            if not kinds:
                unknown.add(slug)
                continue

            for kind in sorted(kinds):
                if mention["rerun"]:
                    rerun_only.setdefault((slug, kind), event["page"])
                    continue
                # Events are walked oldest first, so the first sighting is the release.
                dates.setdefault(slug, {}).setdefault(kind, {"date": event["date"], "event": event["page"]})

    rerun_only = {k: v for k, v in rerun_only.items() if k[1] not in dates.get(k[0], {})}
    return dates, rerun_only, unknown


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--refresh", action="store_true", help="re-download pages even if cached")
    parser.add_argument("--cache-dir", default=DEFAULT_CACHE_DIR)
    parser.add_argument("--out", default=DEFAULT_OUT)
    args = parser.parse_args()

    events = load_events()
    print(f"{len(events)} release events with an info news_link")

    pages = {}
    for i, event in enumerate(events, 1):
        try:
            pages[event["newsId"]] = fetch_news(event, args.cache_dir, args.refresh)
        except requests.RequestException as e:
            print(f"  ! {event['page']} ({event['url']}): {e}", file=sys.stderr)
    events = [e for e in events if e["newsId"] in pages]

    known = card_resources()
    dates, rerun_only, unknown = build_release_dates(events, pages, known)

    for (slug, kind), (date, note) in MANUAL_DATES.items():
        dates.setdefault(slug, {})[kind] = {"date": date, "event": note}

    undated = {"hero": [], "sidekick": []}
    for card in loadJson(CARD_MASTER).values():
        if card["stockOrder"] == 1 and card["stockId"] < 90000 and card["rarity"] >= 3:
            undated["hero"].append(card["resourceName"].lower())
    for card in loadJson(SIDEKICK_MASTER).values():
        if card["levelZone"] == 1 and card["rarity"] >= 3:
            undated["sidekick"].append(card["resourceName"].lower())

    for kind, names in undated.items():
        waiting = []
        for slug in sorted(set(names)):
            if kind in dates.get(slug, {}):
                continue
            if (slug, kind) in NOT_LAUNCH:
                waiting.append(slug)
                continue
            dates.setdefault(slug, {})[kind] = {"date": LAUNCH_DATE, "event": "launch"}
        if waiting:
            print(f"{kind}s waiting for a MANUAL_DATES entry: {', '.join(waiting)}")

    ensureDirs(args.out)
    # Sorted keys at every level: the inner hero/sidekick order otherwise follows set iteration order.
    dumpJson(args.out, dates, indent=1, sort_keys=True)

    hero_n = sum("hero" in v for v in dates.values())
    side_n = sum("sidekick" in v for v in dates.values())
    print(f"wrote {args.out}: {hero_n} heroes, {side_n} sidekicks")

    if unknown:
        print(f"linked but not in the masters: {', '.join(sorted(unknown))}", file=sys.stderr)
    for (slug, kind), page in sorted(rerun_only.items()):
        print(f"  ? {slug} ({kind}) only seen in a re-run section of {page}; no date", file=sys.stderr)


if __name__ == "__main__":
    main()
