"""Scrape character voice tables from the Japanese fan wiki (wikiwiki.jp/live-a-hero)
and assemble them into an index keyed by characterId.

The index is built from VoiceMaster.json (stockId discovery, voiceFilename, buttonLabel)
and SidekickMaster.json / CardMaster.json (jp_name). The index is then enriched with
`parts` (voice lines) scraped from each character's wiki page.
Reruns reload the existing index, augment it with any new stockIds from VoiceMaster,
then only re-fetch the requested characters.

Usage:
    python tools/voice_scraper.py [resourceA,resourceB,...] \
        [--index tools/voice_index.json] [--force-rebuild] [--refresh] \
        [--cache-dir zzz/voice_html]
"""

import argparse
import os
import os.path
import re
import time
from html import unescape
from urllib.parse import quote
from collections import defaultdict

import requests
from lxml import etree, html

from wiki_util import loadJson, dumpJson, ensureDirs

VOICE_MASTER = "_data/VoiceMaster.json"
CARD_MASTER = "_data/CardMaster.json"
SIDEKICK_MASTER = "_data/SidekickMaster.json"

BASE_URL = "https://wikiwiki.jp/live-a-hero/"
HEADER = {"User-Agent": "LiveAHeroAPI"}

# wikiwiki.jp throttles aggressive scraping with HTTP 429; pace requests and
# back off when throttled instead of hammering it.
REQUEST_DELAY_SECONDS = 3
MAX_RETRIES = 5
MAX_BACKOFF_SECONDS = 60
_last_request_time = None

VOICE_KIND_MAP = {
    1: "h_gachaResult",
    2: "s_gachaResult",
    3: "daily",
    4: "player",
    5: "hero",
    6: "relation",
    7: "salesStart",
    8: "salesEnd",
    9: "train",
    10: "trained",
    11: "appreciation",
    12: "touch",
    13: "rankMax",
    14: "loveIndexMax",
    15: "battleStart",
    16: "action",
    17: "attack",
    18: "skillA",
    19: "skillB",
    20: "smallDamage",
    21: "bigDamage",
    22: "assist",
    23: "assisted",
    24: "special",
    25: "win",
    26: "lose",
    27: "eventA",
    28: "eventB",
    29: "eventC",
    30: "eventD",
    # 32-35 are not fixed, need to check voiceFilename in VoiceMaster
    32: "h_gachaResult_another",
    33: "player_another",
    34: "hero_another",
    35: "touch_another",
}


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
_FULLWIDTH_TABLE = str.maketrans("０１２３４５６７８９（）", "0123456789()")


# Wiki-only annotation appended to a label, e.g. 最大リレーション到達(※反転); VoiceMaster has no such suffix.
_LABEL_NOTE_PATTERN = re.compile(r"\(※[^)]*\)$")


def _norm_label(label: str) -> str:
    """Normalize fullwidth digits/parentheses to ASCII so VoiceMaster labels match wiki labels."""
    return _LABEL_NOTE_PATTERN.sub("", label.translate(_FULLWIDTH_TABLE)).strip()


# Wiki pages occasionally use a label text that differs from VoiceMaster's buttonLabel.
# Map the wiki variant to the normalized VoiceMaster string so it resolves correctly.
_LABEL_ALIASES = {
    ("35", "ヒーロー契約2"): "ヒーロー契約時2",  # Exio wiki omits 時; VoiceMaster has ヒーロー契約時２
    ("25", "必殺技(変化後)"): "必殺技(変化時)", # Andrew anniversary
    ("128", "最高ランク到"): "最高ランク到達", # Phein
}

_JP_NAME_TO_WIKI_PAGES = {
    "コウキ": "コウキ＆シリウス",
}

DEFAULT_SPOILER_TEXT = "ここにテキストを入力"

def _cid(sid: int) -> int:
    """Derive characterId from stockId."""
    return (sid // 10) % 1000


def build_name_lookup(card: dict, sidekick: dict) -> dict:
    """Return {characterId: cardName} using the minimum-stockId entry per character."""
    names = {}  # characterId -> (min_stockId, cardName)
    for e in list(card.values()) + list(sidekick.values()):
        cid = e["characterId"]
        sid = e["stockId"]
        cur = names.get(cid)
        if cur is None or sid < cur[0]:
            names[cid] = (sid, e["cardName"])
    return {cid: v[1] for cid, v in names.items()}


def build_voice_meta(voice_master: dict) -> dict:
    """Return {stockId_int: {"hero": {partName: filename}, "sidekick": {partName: filename}}}."""
    result = {}
    for sid_str, entries in voice_master.items():
        sid = int(sid_str)
        meta = {"hero": {}, "sidekick": {}}
        for e in entries:
            part = VOICE_KIND_MAP.get(e.get("voiceKind"))
            if part is None:
                continue
            type_key = "hero" if e["cardType"] == 1 else "sidekick"
            filename = e.get("voiceFilename") or ""
            if not filename:
                filename = f"voice_{e['resourceName']}_{part}"
            meta[type_key][part] = filename
        result[sid] = meta
    return result

def build_label_maps_v2(voice_master: dict):
    hero_map = defaultdict(lambda: defaultdict(dict))
    sidekick_map = defaultdict(lambda: defaultdict(dict))
    for sid_str, entries in voice_master.items():
        sid = int(sid_str)
        cid = str(_cid(sid))
        variant = str(sid % 10)

        entries.sort(key=lambda x: x["voiceKind"])
        for e in entries:
            cardType = e.get("cardType")
            if cardType not in [1, 2]:
                continue
            mapping = hero_map if cardType == 1 else sidekick_map
            label = _norm_label(e.get("buttonLabel", ""))
            part = VOICE_KIND_MAP.get(e.get("voiceKind"))
            if not label or part is None:
                continue

            x = mapping[cid][variant]
            y = x.get(label)
            if y is not None:
                print(f"[WARNING] Duplicate label for {e.get('resourceName')}/{variant}: {label} -> {y} and {part}")
            else:
                x[label] = part
    return hero_map, sidekick_map

# --------------------------------------------------------------------------- #
# Index building
# --------------------------------------------------------------------------- #
def build_index(voice_master: dict) -> dict:
    """Build the initial index from VoiceMaster (structure) + CardMaster/SidekickMaster (jp_name)."""
    card = loadJson(CARD_MASTER)
    sidekick = loadJson(SIDEKICK_MASTER)
    name_lookup = build_name_lookup(card, sidekick)

    chars = {}  # characterId -> {(type, stockId): child}

    for sid_str, entries in voice_master.items():
        sid = int(sid_str)
        cid = _cid(sid)
        resource = entries[0]["resourceName"]
        types_present = {e["cardType"] for e in entries}
        if 1 in types_present:
            chars.setdefault(cid, {}).setdefault(
                ("hero", sid),
                {"stockId": sid, "type": "hero", "resourceName": resource},
            )
        if 2 in types_present:
            chars.setdefault(cid, {}).setdefault(
                ("sidekick", sid),
                {"stockId": sid, "type": "sidekick", "resourceName": resource},
            )

    index = {}
    for cid in sorted(chars):
        jp_name = name_lookup.get(cid, str(cid))
        children = sorted(chars[cid].values(), key=lambda c: c["stockId"])
        index[str(cid)] = {"jp_name": jp_name, "children": children}
    return index


def augment_index(index: dict, voice_master: dict, name_lookup: dict) -> bool:
    """Add new stockId children (and new character entries) discovered in VoiceMaster.

    Returns True if the index was modified.
    """
    changed = False
    for sid_str, entries in voice_master.items():
        sid = int(sid_str)
        cid = _cid(sid)
        cid_str = str(cid)
        resource = entries[0]["resourceName"]
        types_present = {e["cardType"] for e in entries}

        if cid_str not in index:
            index[cid_str] = {"jp_name": name_lookup.get(cid, str(cid)), "children": []}
            changed = True

        entry = index[cid_str]
        existing = {(c["type"], c["stockId"]) for c in entry["children"]}
        added = False

        for ctype, type_key in ((1, "hero"), (2, "sidekick")):
            if ctype in types_present and (type_key, sid) not in existing:
                entry["children"].append({"stockId": sid, "type": type_key, "resourceName": resource})
                added = True
                changed = True

        if added:
            entry["children"].sort(key=lambda c: c["stockId"])

    return changed


# --------------------------------------------------------------------------- #
# HTML fetching (cache-aware)
# --------------------------------------------------------------------------- #
def fetch_html(jp_name: str, cache_dir: str, refresh: bool) -> str:
    safe = jp_name.replace("/", "_").replace("\\", "_")
    cache_path = os.path.join(cache_dir, safe + ".html")

    if not refresh and os.path.exists(cache_path):
        with open(cache_path, encoding="utf-8") as f:
            return f.read()

    jp_name = _JP_NAME_TO_WIKI_PAGES.get(jp_name, jp_name)
    url = BASE_URL + quote(jp_name, safe="")

    global _last_request_time
    for attempt in range(MAX_RETRIES):
        if _last_request_time is not None:
            elapsed = time.monotonic() - _last_request_time
            if elapsed < REQUEST_DELAY_SECONDS:
                time.sleep(REQUEST_DELAY_SECONDS - elapsed)

        print(f"GET {url}")
        resp = requests.get(url, headers=HEADER)
        _last_request_time = time.monotonic()
        resp.encoding = "utf-8"

        if resp.status_code == 429 and attempt < MAX_RETRIES - 1:
            retry_after = resp.headers.get("Retry-After")
            wait = None
            if retry_after is not None:
                try:
                    wait = float(retry_after)
                except ValueError:
                    wait = None
            if wait is None:
                wait = min(REQUEST_DELAY_SECONDS * 2 ** attempt, MAX_BACKOFF_SECONDS)
            print(f"  429 rate limited, retrying in {wait:.0f}s...")
            time.sleep(wait)
            _last_request_time = time.monotonic()
            continue

        if resp.status_code != 200:
            raise FileNotFoundError(f"{url} -> HTTP {resp.status_code}")
        break

    ensureDirs(cache_path)
    with open(cache_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(resp.text)
    return resp.text


# --------------------------------------------------------------------------- #
# Parsing
# --------------------------------------------------------------------------- #
BR_PATTERN = re.compile(r"<br\b[^>]*>", re.IGNORECASE)
RUBY_DROP_PATTERN = re.compile(r"<(rp|rt)\b[^>]*>.*?</\1>", re.IGNORECASE | re.DOTALL)
# Strip every tag except the normalized <br> line breaks.
TAG_PATTERN = re.compile(r"<(?!br>)[^>]*>")
# wikiwiki prints an inline plugin it does not know (`&ntb{...};`, `&name(args){...};`) as literal text.
# Innermost only ([^{}]), so nested plugins unwrap one level per pass.
INLINE_PLUGIN_PATTERN = re.compile(r"&[A-Za-z]\w*(?:\([^(){}]*\))?\{([^{}]*)\};")


def strip_inline_plugins(s: str) -> str:
    while True:
        stripped = INLINE_PLUGIN_PATTERN.sub(r"\1", s)
        if stripped == s:
            return s
        s = stripped


def cell_text(td) -> str:
    """Extract the JP text of a voice cell, keeping <br> line breaks but dropping
    ruby readings and wrapper spans, to match the existing jp_serif format."""
    chunks = [td.text or ""]
    for child in td:
        chunks.append(etree.tostring(child, encoding="unicode", method="html"))
    s = "".join(chunks)
    #s = RUBY_DROP_PATTERN.sub("", s)   # drop <rt>/<rp> reading annotations
    s = BR_PATTERN.sub("<br>", s)      # normalize <br class="spacer"> -> <br>
    s = TAG_PATTERN.sub("", s)         # strip remaining tags (ruby, spans, ...)
    s = s.replace(DEFAULT_SPOILER_TEXT, "")
    s = strip_inline_plugins(unescape(s)).strip()
    return re.sub(r"^(?:<br>)+|(?:<br>)+$", "", s)  # trim leading/trailing breaks


def _label_text(td) -> str:
    return "".join(td.itertext()).strip()


SKILL_NUMBER_PATTERN = re.compile(r"^スキル(1|2|3|4)$")

def parse_voice(content: str, hero_map: dict, sidekick_map: dict, characterId: str):
    """Parse a page's HTML and return the ordered list of voice sections:

        [{"type": "hero"|"sidekick",
          "summary": "<fold-summary text>",
          "parts": [{"partName": ..., "jp": ...}, ...],
          "unmatched": [<col1 label>, ...]}, ...]

    Matching the sections back to the index is left to the caller.
    """
    tree = html.fromstring(content)
    sections = []

    hero_variant = 1
    sidekick_variant = 1

    for summary in tree.xpath("//div[contains(@class,'fold-summary')]"):
        title = summary.text_content().strip()
        if not title.endswith("/ボイス"):
            continue  # skip タイトルコール, キャラクターPV, nested spoiler folds, etc.

        is_sidekick = title.startswith("サイドキック")
        if is_sidekick:
            variant = str(sidekick_variant)
            sidekick_variant += 1
            mapping = sidekick_map[characterId][variant]
        else:
            variant = str(hero_variant)
            hero_variant += 1
            mapping = hero_map[characterId][variant]

        container = summary.getparent()
        contents = container.xpath("./div[contains(@class,'fold-content')]")
        if not contents:
            continue

        parts = []
        unmatched = []
        # .//table absorbs nested spoiler tables (e.g. 第2部2章13話クリア後).
        for table in contents[0].xpath(".//table"):
            # The player page puts one label cell (rowspan=5) over five [variant, text] rows; the
            # continuation rows have no label cell of their own.
            span_label, span_left = None, 0
            for tr in table.xpath(".//tr"):
                tds = tr.findall("td")
                variant_no = None
                if span_left > 0:
                    span_left -= 1
                    if len(tds) < 2:
                        continue
                    label, variant_no, text_td = span_label, _label_text(tds[0]), tds[1]
                elif len(tds) < 2:
                    continue  # heading row (th) or malformed -> skip silently
                else:
                    label = _norm_label(_label_text(tds[0]))
                    rowspan = int(tds[0].get("rowspan") or 1)
                    if rowspan > 1 and len(tds) >= 3:
                        span_label, span_left = label, rowspan - 1
                        variant_no, text_td = _label_text(tds[1]), tds[2]
                    else:
                        text_td = tds[1]
                label = _LABEL_ALIASES.get((characterId, label), label)
                part_name = mapping.get(label)
                if part_name is None:
                    m = SKILL_NUMBER_PATTERN.match(label)
                    if m:
                        c = int(m.group(1))-1
                        part_name = f'skill{chr(c+ord("A"))}'
                    else:
                        unmatched.append(label)
                        continue
                part = {"partName": part_name, "jp": cell_text(text_td)}
                if variant_no is not None:
                    part["variant"] = int(variant_no)
                parts.append(part)

        sections.append(
            {
                "type": "sidekick" if is_sidekick else "hero",
                "summary": title,
                "parts": parts,
                "unmatched": unmatched,
            }
        )

    return sections


# --------------------------------------------------------------------------- #
# Merging parsed sections back into the index
# --------------------------------------------------------------------------- #
def merge_sections(entry: dict, sections: list, voice_meta: dict):
    """Assign each parsed section's parts to the right child, add voiceFilename, and log leftovers."""
    jp_name = entry["jp_name"]
    children = entry["children"]
    hero_children = [c for c in children if c["type"] == "hero"]
    sidekick_children = [c for c in children if c["type"] == "sidekick"]

    hero_sections = [s for s in sections if s["type"] == "hero"]
    side_sections = [s for s in sections if s["type"] == "sidekick"]

    def enrich_parts(child, parts):
        type_key = child["type"]
        fm = voice_meta.get(child["stockId"], {}).get(type_key, {})
        for p in parts:
            if "variant" in p:
                # Numbered voice sets (player1..5) share one VoiceMaster entry that has no filename.
                p["voiceFilename"] = f"voice_{child['resourceName']}{p['variant']}_{p['partName']}"
                continue
            p["voiceFilename"] = fm.get(
                p["partName"],
                f"voice_{child['resourceName']}_{p['partName']}",
            )
        return parts

    def log_unmatched(sec):
        for label in sec["unmatched"]:
            print(f"  [{jp_name}] [{sec['summary']}] unmatched row: {label!r}")

    # Heroes: positional match in document / stockId order.
    for i, sec in enumerate(hero_sections):
        if i < len(hero_children):
            hero_children[i]["parts"] = enrich_parts(hero_children[i], sec["parts"])
        else:
            print(f"  [{jp_name}] extra hero section '{sec['summary']}' has no matching child")
        log_unmatched(sec)
    if len(hero_children) > len(hero_sections):
        missing = len(hero_children) - len(hero_sections)
        print(f"  [{jp_name}] {missing} hero child(ren) had no voice section")

    # Sidekick: the single sidekick child.
    for sec in side_sections:
        if sidekick_children:
            sidekick_children[0]["parts"] = enrich_parts(sidekick_children[0], sec["parts"])
        else:
            print(f"  [{jp_name}] sidekick section '{sec['summary']}' but no sidekick child")
        log_unmatched(sec)
    if len(side_sections) > 1:
        print(f"  [{jp_name}] {len(side_sections)} sidekick sections found (expected 1)")


# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #
def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "resources",
        nargs="?",
        help="Comma-separated resourceName list restricting which characters to fetch "
        "(default: all characters).",
    )
    parser.add_argument("--index", default="tools/voice_index.json", help="Index file path")
    parser.add_argument("--force-rebuild", action="store_true", help="Rebuild index from masters")
    parser.add_argument("--refresh", action="store_true", help="Ignore cached HTML, re-download")
    parser.add_argument("--cache-dir", default="zzz/voice_html", help="Raw HTML cache directory")
    args = parser.parse_args(argv)

    voice_master = loadJson(VOICE_MASTER)
    voice_meta = build_voice_meta(voice_master)
    hero_map, sidekick_map = build_label_maps_v2(voice_master)

    if args.force_rebuild or not os.path.exists(args.index):
        print("Building index from masters...")
        index = build_index(voice_master)
    else:
        print(f"Loading index from {args.index}")
        index = loadJson(args.index)
        card = loadJson(CARD_MASTER)
        sidekick_master = loadJson(SIDEKICK_MASTER)
        name_lookup = build_name_lookup(card, sidekick_master)
        if augment_index(index, voice_master, name_lookup):
            print("Index augmented with new stockId data from VoiceMaster")

    wanted = None
    if args.resources:
        wanted = {r.strip() for r in args.resources.split(",") if r.strip()}

    for cid, entry in index.items():
        if wanted is not None and not any(
            c["resourceName"] in wanted for c in entry["children"]
        ):
            continue

        jp_name = entry["jp_name"]
        print(f"Processing {cid} ({jp_name})")
        try:
            content = fetch_html(jp_name, args.cache_dir, args.refresh)
        except Exception as exc:  # network / missing page -> log and continue
            print(f"  [{jp_name}] fetch failed: {exc}")
            continue

        sections = parse_voice(content, hero_map, sidekick_map, cid)
        if not sections:
            print(f"  [{jp_name}] no voice sections found")
            continue
        merge_sections(entry, sections, voice_meta)

    ensureDirs(args.index)
    dumpJson(args.index, index, indent="\t")
    print(f"Wrote {args.index}")


if __name__ == "__main__":
    main()
