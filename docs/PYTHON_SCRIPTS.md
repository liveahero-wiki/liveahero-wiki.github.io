# Live A Hero Wiki — Python Scripts & Automation Tools

All automation scripts are maintained in the root directory or the `tools/` directory. 

```mermaid
graph TD
    A[Live A Hero API / CDN] -->|tools/masterdata.py| B[Raw MasterData JSONs in _data/]
    A -->|tools/masterdata.py| C[Raw Property JSONs in zzz/]
    
    C -->|tools/masterdata.py| D[Language-Processed JSONs in _data/processed/]
    B -->|tools/masterdata.py| D
    
    D -->|tools/translation_gen_tsv.py| E[Local TSV Templates]
    E -->|tools/translation_update_gsheet.py| F[Google Sheets API]
    F -->|Community Translation Process| F
    
    F -->|tools/translation_download_tsv.py| G[_data/translation/ JSON databases]
    
    G -->|tools/generate_status_pages.py| H[_statuses/ status pages]
    G -->|tools/event_gen.py| I[_events/ event pages]
    
    D -->|tools/gen_skill_upgrade_model.py| J[_data/wiki/SkillUpgradeModel.json interactive tree model]
    G -->|tools/gen_skill_text.py| L[_data/processed/SkillText.json skill names and descriptions in every language]

    G -->|tools/generate_skill_search_index.py| K[api/ skill-index.json search index]
    B -->|tools/generate_skill_search_index.py| K
```

## 📂 Core Scripts Reference

### 1. `tools/masterdata.py`
*   **Purpose**: The central pipeline updater. It checks the live gateway API for client/master data updates. If a new version is detected, it downloads the full list of MasterData JSON files from the CDN, stores them in `_data/`, downloads raw localization property files (Japanese, English, Traditional/Simplified Chinese) to `zzz/`, and triggers all required preprocessing steps.
*   **Input Files**:
    *   `tools/masterdata_ver.txt` (local version tracking)
*   **Output Files**:
    *   `tools/masterdata_ver.txt` (updated version string)
    *   `_data/<MasterDataName>.json` (all updated master catalogs)
    *   `zzz/Japanese.json`, `zzz/English.json`, `zzz/ChineseTraditional.json`, `zzz/ChineseSimplified.json`
*   **Preprocess Calls Triggered**:
    *   `processMasterDataCatalog()`
    *   `processShopFile()`
    *   `processCardProfileOverride()`
    *   `processSalesFile()` (after the localization files are downloaded)
    *   `processPropertiesFile()`
    *   `processItemInfo()`

---

### 2. `tools/preprocess.py`
*   **Purpose**: Contains data utility and formatting functions that restructure raw MasterData and asset catalog tables into ordered, clean, and normalized JSON structures suitable for the Jekyll site engine.
*   **Input Files**:
    *   `_data/CardProfileOverrideMaster.json`
    *   `_data/ShopMaster.json`
    *   `_data/SalesMaster.json`
    *   `_data/EventMaster.json`
    *   `_data/MasterDataCatalog.json`
    *   `_data/ItemMaster.json`
    *   `_data/wiki/Item.yml`
    *   `zzz/Japanese.json` / `zzz/English.json` (and other localization files)
*   **Output Files**:
    *   `_data/processed/CardProfileOverride.json`
    *   `_data/stores/<id>.json` (individual store files)
    *   `_data/processed/sales_report_master.json` (`eventId` → ordered `SALES_EVENT_*` text keys, so `_layouts/event.html` is a direct lookup)
    *   `_data/MasterDataCatalog_list.json`
    *   `_data/wiki/Item.yml` (merged translated item definitions)
    *   `_data/processed/*_bio.json`, `*_serif.json`, `*_profile.json`, `*_library.json`, `*_sales_report.json`, `*_score_attack.json` (for all language configurations)

---

### 3. `tools/translation_gen_tsv.py`
*   **Purpose**: Generates and formats clean TSV spreadsheets representing game Skills, Skill Effects, and Status elements side-by-side with official English translations (if available in raw `zzz/English.json`). These files act as templates for community members to manually refine translations.
*   **Input Files**:
    *   `_data/SkillMaster.json`
    *   `_data/CardMaster.json`
    *   `_data/SidekickMaster.json`
    *   `_data/SkillEffectMaster.json`
    *   `_data/StatusMaster.json`
    *   `zzz/English.json`
*   **Input Files** (additional):
    *   `_data/SkillUpgradeMaster.json`
*   **Output Files**:
    *   `skill-jp.tsv` (Skill list spreadsheet layout)
    *   `skill-effect-jp.tsv` (Skill status override details spreadsheet layout)
    *   `status-jp.tsv` (Raw battle status list spreadsheet layout)
    *   `skill-upgrade-jp.tsv` (Bloom skill-tree node tooltips, keyed by `skillEntryId`)
    *   `skill-condition-jp.tsv` (Bloom skill-tree per-tier condition lines shown in `hero-skill-evolution-v2.html`, keyed by `skillId` + `serialNo`; only text-bearing lines)

---

### 4. `tools/translation_update_gsheet.py`
*   **Purpose**: Synchronizes local TSVs with the community translation Google Sheet (ID: `1PVTqJxN2-VF1TwSdlisrrLgW1vWlRKJSmv1cpCBaY-I`) using the Google Sheets API (`gspread`). It matches records by primary key, appends new rows, patches empty translation cells, sorts worksheets, and sends a Discord webhook report.
*   **Input Files**:
    *   `credentials.json` (or `GOOGLE_CREDENTIALS_JSON` environment variable)
    *   `skill-jp.tsv`, `skill-effect-jp.tsv`, `status-jp.tsv`, `skill-upgrade-jp.tsv`, `skill-condition-jp.tsv` (generated locally)
*   **Output Web Targets**:
    *   Edits to target worksheets: "EN skill", "EN skill effect", "EN status", "EN skill upgrade", "EN skill condition" in Google Sheets. The "EN skill condition" worksheet is auto-created on first run if it does not exist.
    *   Discord summary notification via webhook `DISCORD_WEBHOOK_URL`

---

### 5. `tools/translation_download_tsv.py`
*   **Purpose**: Connects to the public Google Sheet published CSV endpoints (or reads local TSVs) to pull down approved community translations, validates HTML/liquid-like markup structure for strict tag closures (to avoid Jekyll breaking), and saves the compiled dictionaries.
*   **Input Files**:
    *   Spreadsheets online CSV streams OR local files `skill-tl.tsv`, `skill-effect-tl.tsv`, `status-tl.tsv`, `skill-upgrade-tl.tsv`, `skill-condition-tl.tsv` (when `--use_local` flag is provided)
    *   `_data/CardMaster.json`
    *   `_data/SidekickMaster.json`
*   **Output Files**:
    *   `_data/translation/Skill.json`
    *   `_data/translation/SkillEffect.json`
    *   `_data/translation/Status.json`
    *   `_data/translation/SkillUpgrade.json` (bloom node tooltips, keyed by `skillEntryId`)
    *   `_data/translation/SkillCondition.json` (bloom per-tier condition lines, keyed `"{skillId}_{serialNo}"`). Skipped until `SKILL_CONDITION_TL_URL`'s `gid` is filled in (the "EN skill condition" tab must exist and be published first).

---

### 6. `tools/generate_status_pages.py`
*   **Purpose**: Scans all hero and sidekick master data to map skills that apply battle status effects. It automatically generates dedicated Jekyll status page markdown documents grouped by status IDs.
*   **Input Files**:
    *   `_data/CardMaster.json`
    *   `_data/SidekickMaster.json`
    *   `_data/SkillMaster.json`
    *   `_data/SkillEffectMaster.json`
    *   `_data/StatusMaster.json`
    *   `_data/translation/Status.json`
*   **Output Files**:
    *   `_statuses/<status_id>.md` (individual markdown status pages)

---

### 7. `tools/event_gen.py`
*   **Purpose**: Automatically scaffolds new event pages under `_events/<pageName>.md` from structured event master definitions, resolving character IDs to page names and building hero/sidekick bonus rewards tables.
*   **Input Files**:
    *   `_data/EventMaster.json`
    *   `_charas/*.md` (used to build character ID maps)
*   **Output Files**:
    *   `_events/<pageName>.md` (scaffolded markdown event page template)

---

### 8. `tools/event_patch.py`
*   **Purpose**: A script to patch `_events/` front matter by mapping a page's `banner_image` path back to its corresponding `eventId` in `_data/EventMaster.json` and cleanly injecting it back into the front-matter block.
*   **Input Files**:
    *   `_events/*.md`
    *   `_data/EventMaster.json`
*   **Output Files**:
    *   `_events/*.md` (modified front matter block)

---

### 9. `tools/gen_skill_upgrade_model.py`
*   **Purpose**: Builds the data model for the interactive skill-tree ("bloom") UI (`_includes/hero-skill-evolution-v2.html` + `assets/skill-tree.js`). For each hero with a skill tree it emits, per bloom skill, the raw per-tier condition lines, View-cost deltas, the `SkillUpgradeMaster` DAG topology, a depth-based visual row layout, and, **for each of en / zh-Hans / zh-Hant / ja**, the raw text parts (with the statuses already tagged), the node tooltips, the status list and the fully-maxed text — so the browser can recompute the resolved description + View cost for ANY subset of active upgrade nodes, in any language. A language is left out when its text is not really in that language (the page then shows Japanese). Reuses the maxed-resolution helpers from `generate_skill_search_index.py` and self-checks, per language, that the all-active reconstruction reproduces `maxed_skill_description` / `maxed_use_view` (status tags aside; aborts on mismatch). `wiki_plugins/lib/skill-tree.test.js` repeats the check in JavaScript against `assets/skill-tree.js`.
*   **Input Files**:
    *   `_data/SkillUpgradeMaster.json`, `_data/SkillMaster.json`, `_data/SkillEffectMaster.json`, `_data/StatusMaster.json`, `_data/CardMaster.json`
    *   `zzz/{English,ChineseSimplified,ChineseTraditional,Japanese}.json`; `_data/translation/{Skill,SkillEffect,Status,SkillUpgrade,SkillCondition}.json` (English community text)
*   **Output Files**:
    *   `_data/wiki/SkillUpgradeModel.json` (keyed by `stockId`)

---

### 10. `tools/sales_report.py`
*   **Purpose**: Extracts event-specific sales dialog translations written directly inside `<details>` HTML details markers in events pages and aggregates them into a centralized JSON lookup table.
*   **Input Files**:
    *   `_events/*.md`
    *   `_data/processed/sales_report_master.json`
*   **Output Files**:
    *   `_data/wiki/SalesReport.json`

---

### 11. `tools/rewrite.py`
*   **Purpose**: Converts old character markdown structures located in `_charas2/` (which used custom verbose Liquid capturing blocks) into structured, modern, front-matter-driven YAML formatting located in `_charas/`.
*   **Input Files**:
    *   `_charas2/*.md`
*   **Output Files**:
    *   `_charas/*.md`

---

### 12. `tools/wiki_util.py` / `tools/wiki_util_test.py`
*   **Purpose**: Provides text-sanitizing utilities that parse game-specific style tags (like `<color=...>`, `<size=...>`, `<style="オート行動">`, etc.) and formats them into clean web-safe standard tags (like HTML spans, classes, `<wiki-passive>`, `<wiki-auto-action>`). Also provides test suites to validate regex performance.
*   **Input/Output**: Utility function libraries imported by most data pipeline scripts.

---

### 13. `tools/generate_skill_search_index.py`
*   **Purpose**: Builds the prebuilt index that powers the advanced skill search, one language per run via `--lang {en,zh-Hans,zh-Hant,ja}` (default `en`). Deduplicates heroes/sidekicks by `stockId` (heroes use the rarity-6 entry, falling back to the highest rarity; sidekicks use the `levelZone == 6` entry; either is flagged `isMob` when the stock's smallest rarity is `1`), then walks the `SkillMaster → SkillEffectMaster → StatusMaster` join chain to label each skill with effect categories (e.g. `attack.single`, `damage.dot`) and collect the named statuses it applies. Folds `ChangeActiveSkill` target skills and granted passives into the source skill, and emits both a base and a fully-bloomed (`skillsMaxed`) loadout for heroes with a skill tree. For the `skillsMaxed` entries the per-skill `description` and `useView` are reassembled to the fully-unlocked skill-tree state — see [Skill-Tree Enhancement](./DATA_SCHEMAS.md#7-skill-tree-enhancement-skillupgrademaster--tiered-effects) in the data-schema guide for the `conditionGroupId`/`conditionPriority` tier rules. Unrecognized effect classes are reported as `UNMAPPED CLASSES` for review. Skill/status name and description text is sourced from the `zzz/<lang>.json` client localization dump for the requested language (`_data/translation/{Skill,SkillEffect}.json` community translations are only applied for `en`; `_data/translation/Status.json` always supplies the language-independent status `icon`, but its `name`/`description` are `en`-only), falling back to raw Japanese masterdata text where a translation is missing. The `CATEGORIES` filter taxonomy (category/label/sublabel button text) stays English in the index and is translated in the browser (`web/src/lib/categoryTranslations.ts`). Descriptions carry `<wiki-status i=N>` tags (see `skill_text.py` above) indexing the skill's `statusDescs`, and the index root carries `statusLabels` for the tooltip header. Outputs are plain static JSON (no front matter) so Jekyll copies them verbatim into `_site/api/`, fetchable at `/api/skill-index.<lang>.json`. Run after `tools/translation_download_tsv.py` (it consumes `Status.json`).
*   **Input Files**:
    *   `_data/CardMaster.json`
    *   `_data/SidekickMaster.json`
    *   `_data/SkillMaster.json`
    *   `_data/SkillEffectMaster.json`
    *   `_data/StatusMaster.json`
    *   `_data/SkillUpgradeMaster.json` (skill-tree graph; drives the `skillsMaxed` description/useView assembly)
    *   `_data/translation/Status.json`
    *   `zzz/English.json` / `zzz/ChineseSimplified.json` / `zzz/ChineseTraditional.json` / `zzz/Japanese.json` (client localization dump for the requested `--lang`; optional, missing → raw-Japanese fallback)
    *   `tools/masterdata_ver.txt` (index version; falls back to a hash of the input masters)
*   **Output Files** (per `--lang` invocation):
    *   `api/skill-index.<lang>.json` (full search index for that language: categories, statuses, entities)
    *   `api/skill-index-version.<lang>.json` (tiny version probe for browser cache invalidation)
    *   `api/team-roster.json` (gitignored like the skill index, copied to `_site/api/` by `eleventy.config.js`): the roster of the community team-formation plugin (`web/cms-plugin`, see `docs/CMS.md`) — `{ version, heroes: [{ stockId, characterId, name: { en, ja, zh-Hans, zh-Hant }, resourceName, rarity, element, role, hasSkillTree, limited }], sidekicks: [{ stockId, characterId, name, resourceName, rarity, limited }], items: [{ itemId, name, resourceName }] }`, part-time (mob) units included, sorted by `stockId`; `items` are the skill books of `TEAM_PASSIVE_ITEM_IDS` (65, 66, 80-82, 108-113; names from the `ITEM_NAME_<id>` dumps, icon `item_<resourceName>.png`) that a hero's passive slot accepts, `version` the skill index's; `limited` is `limited: true` on the card's entry in the chara page's front matter (matched by `stockId`, default `false`), except that every hero whose `stockId` ends in 2 or above is always limited. `build_roster()` is independent of `--lang`: every run rewrites the same file, so CI needs no extra step. `name.en` is the wiki's chara-page title (variant-aware) or else the game's English `CARD_NAME_<RESOURCE>` / `SIDEKICK_CARD_NAME_<RESOURCE>`; the other languages come from the `zzz/` dumps of that language; a missing translation falls back to the Japanese `cardName`.

---

### 13b. `tools/skill_text.py` and `tools/gen_skill_text.py`
*   **Purpose**: One source of skill text for the wiki pages and the search UI.
    *   `skill_text.py` holds the pure parts, shared by the generators: `StatusResolver` (a status's name, description, icon and flags for one language: community override > `zzz` > raw Japanese; it renders the small Liquid subset some `Status.json` descriptions use and fails on anything else), `walk_skill_statuses` (every status a skill can name: its own effects, its triggers, and what appended / changed skills bring in), the `Annotator`, `STATUS_LABELS` (the words of the tooltip header in each language) and `is_available` (whether a text is really in a language rather than untranslated Japanese).
    *   The **Annotator** finds the statuses a description names without the sheet's hand-written `<wiki-status>` tags: one pass over the text outside HTML tags, the longest name first (so `ATK Up+` wins over `ATK Up`, and a replaced span is never scanned again), with word boundaries for Latin names, exact case (ALL-CAPS names also match case-insensitively) and "blocker" names (`ATK Up (Unstackable)` is consumed, not linked as `ATK Up`). Candidates are the skill's own displayed statuses, then the others it can name (triggers, appended/changed skills, then the whole hero's/sidekick's kit, which is where hidden-passive text lives). It writes `<wiki-status i=N>matched text</wiki-status>`, `N` indexing the skill's status list. A hand-written tag is only a hint now. Run `py tools/gen_skill_text.py --report` to see what it could not place.
    *   `gen_skill_text.py` writes `_data/processed/SkillText.json` for every skill with text: `skills[id].n/t/s` (name, tagged description, status list) per language, a shared `statuses` table and the tooltip `labels`. A language key exists only when that text is available; Eleventy shows Japanese for the others (see `docs/LIQUID.md`, `skill-description.html`).
*   **Input Files**: the masters and `zzz/*.json` listed under `generate_skill_search_index.py`, plus `_data/translation/*.json` (English community text).
*   **Output Files**: `_data/processed/SkillText.json` (gitignored, generated in CI before the Eleventy build).
*   **Tests**: `py -B -m unittest discover -p "*_test.py"` from `tools/` (CI runs it too).

---

### 14. `tools/audit_skill_effects.py`
*   **Purpose**: Audits the skill-effect `class`es used by the search index, **scoped to the same skills reachable from `CardMaster`/`SidekickMaster`** that `generate_skill_search_index.py` indexes (it imports that module's `load_all`, `build_entities`, and `classify`, so its frequency counts match the generator's `UNMAPPED CLASSES` report). Used to drive labelling improvements: for each class it gathers the real Japanese descriptions, parameter shapes, and the labels `classify()` currently produces, so the right taxonomy mapping can be deduced from evidence rather than the (misleading) English class name. Subcommands: `classes` (every reachable class by descending frequency, with a recognized/UNMAPPED flag), `class <Name>…` (occurrences of the given class(es) collapsed into distinct signatures with `value` ranges, persistence counts, statuses, and example characters), and `report` (browsable HTML, one collapsed `<details>` per class, sorted for clean diffs). Add `--json` to `classes`/`class` for machine-readable output. Read-only apart from the optional HTML report. See the `audit-effect-classes` skill for the full audit workflow.
*   **Input Files**: same masters as `generate_skill_search_index.py` (loaded via its `load_all`), plus `_charas/*.md` for character-page links.
*   **Output Files**:
    *   `api/skill-effects-audit.html` (only when running `report`; override with `--out`)

---

### 15. `preprocess.py` (root directory)
*   **Purpose**: Preprocesses and optimizes game assets. Currently configured to optimize and compress raw PNG banner/survey assets under `Sprite` and survey directories, converting them to compressed, web-ready progressive JPGs using Pillow (`PIL`).
*   **Input Files**:
    *   `Sprite/banner_*.png`
    *   `assets/img/survey-2025/*.png`
*   **Output Files**:
    *   `Sprite/banner_*.jpg`
    *   `assets/img/survey-2025/*.jpg`

---

### 16. Voice / bio translations: `voice_gsheet.py`, `bio_gsheet.py`, `gen_translation_rosters.py`, `contrib_intake.py`
*   **Purpose**: The Google Sheet is the source of truth for community voice and bio translations (`docs/CONTRIBUTOR_EDITING.md`); the game's own text always wins (a line is *translatable* into a language (en, hans, hant) only while the game's text in it is missing or equal to JP; the sheet-only "manual" voice parts always are, see `tools/translatable.py`).
    *   `voice_gsheet.py download` reads the "Voice" tab (published CSV) into `_data/processed/{jp,en,hans,hant}_voice.json` (the Chinese ones from the optional `zhHansApproved` / `zhHantApproved` columns) and, like `translation_download_tsv.py`, runs `wiki_util.validateHtml` on every text and fails the build naming the voice filename. Optional sheet columns `source` / `zhHansSource` / `zhHantSource` (`wiki-cms #<id> (<name>)`, who wrote the text of that language) and `jpSource` (same label, set when a contributor transcribed the line's `jp`) are written by `contrib_intake.py` only; `upload` never touches the source columns or the Chinese texts. The `jp` of a manual part (no game text) belongs to the sheet once filled: `upload` only fills an empty one with the text `voice_scraper.py` took from the JP wiki and prints a `[JP DIFF]` line where the two differ, so a hand fix in the sheet or a contributor's transcription survives; `upload --refresh-jp` overwrites those, except rows with a `jpSource` (`voice_scraper.py` itself only writes `tools/voice_index.json`, unwrapping wikiwiki inline plugins such as `&ntb{...};` that the JP wiki prints as text). Game lines (serif, greeting) always take the game's `jp`. `upload` also adds a row (empty `jp`) for every manual line `VoiceMaster.json` knows (`translatable.voice_master_keys`) of a resource a `_charas` page shows, when the JP wiki scrape did not list it, so contributors see which lines still need a transcription and translation.
    *   `bio_gsheet.py` handles the "Bio" tab (`bioKey, jp, enMachineTranslated, enApproved, zhHansApproved, zhHantApproved, source, status`; the Chinese columns and their `zhHansSource` / `zhHantSource` are added by `contrib_intake.py` when missing): `upload` adds the translatable bio keys (and marks rows the game has translated since, in every language, as `superseded`), `download` writes `_data/processed/{en,hans,hant}_bio_community.json` (`{ bioKey: text }`, gitignored) from `BIO_CSV_URL`, which stays empty (writes `{}`) until the tab is published. `bio-infobox.html` shows each as "(community translation)" while the game has no text of that language.
    *   `gen_translation_rosters.py` (run after the downloads and `masterdata.py`) writes `_data/processed/voice_roster.json` (`{ version, resources: { <resourceName>: { <voice key>: { jp, en?, hans?, hant?, langs } } } }`) and `bio_roster.json` (`{ version, bios: { <bio key>: { jp, en?, hans?, hant?, langs } } }`), gitignored. `en` / `hans` / `hant` are the current text of that language (game, else community); `langs` lists the languages still open for the line (the game's text wins per language), and a line is listed while any is open. The voice table and bio infobox read them from `site.data` to mark translatable rows / offer "Suggest"; `translation-rosters.11ty.js` serves them as `/api/voice-roster.json` and `/api/bio-roster.json` for wiki-cms. The voice resource names are the ones pages pass to `voice-table.html`. The sheet-only manual parts (`battleStart` ...) are also listed when `_data/VoiceMaster.json` knows the line (`translatable.voice_master_keys`; key = its `voiceFilename`, else `voice_<resource>_<part>`), with an empty `jp`: the contributor can transcribe it.
    *   `contrib_intake.py` (`.github/workflows/translation-intake.yml`, hourly) pulls approved `lah-voice-tl` / `lah-bio-tl` submissions from wiki-cms, writes them to the sheet column of the submission's `lang` (`enApproved` / `zhHansApproved` / `zhHantApproved`) when it is empty or still equals the contributor's `base` (an English voice line may also carry a `jp` transcription, written into the `jp` column while that is empty; otherwise it reports a conflict; lines the game has translated meanwhile into that language, per the roster's `langs`, are `superseded`), POSTs the outcomes back and dispatches `site.yml`. `plan_updates()` is pure; `--dry-run` prints the plan only. Needs `CMS_URL`, `CLI_TOKEN`, `GOOGLE_CREDENTIALS_JSON`.
*   **One-shot cleanups (kept for history)**: `voice_strip_inline.py` removed the dead `KEY = "..."` params of the `voice-table.html` includes (writing the lines that existed only inline to `zzz/inline-voice-not-in-sheet.json`), `bio_strip_front_matter.py` the dead `BIO_H01/BIO_H02/BIO_S01` front matter (`zzz/inline-bio-not-in-sheet.json`).
*   **Tests**: `translation_rosters_test.py`, `contrib_intake_test.py`, `strip_cleanups_test.py`.

### 17. `tools/scrape_release_dates.py`
*   **Purpose**: Finds the release date of each hero / sidekick. Every `_events` page with an official `news_link` (`live-a-hero.jp/info/<id>`, `/en/info/<id>`) is downloaded (cached in `zzz/release_news/`); the cards it links as `live-a-hero.jp/character/<resourceName>` are released on the event's `event_start_time` date (JST). The `Hero` / `Sidekick` sub-headings under a link say which of the two the post introduces (none: both).
*   **Skipped on purpose**: re-run sections (heading with "Re-run" / 復刻), and events whose page name has `Revival` / `Rev` / `Campaign` or whose title says `(Reprint)` / `Campaign`: they only re-feature old cards. A card keeps its earliest date. Rarity >= 3 cards that no linked post introduces are the launch cast and get `LAUNCH_DATE` (2020-09-30, event `launch`) unless listed in `NOT_LAUNCH`, which waits for a hand-written `MANUAL_DATES` entry (the script prints those). `SLUG_ALIASES` maps a post's link slug to the real `resourceName` (`rokusei` -> `tsuneakirookies2408`). Rarity < 3 cards get no date.
*   **Output**: `_data/wiki/ReleaseDate.json`, `{ <resourceName lowercased>: { hero?: { date, event }, sidekick?: { date, event } } }`, committed. Shown as "Release date" in the hero / sidekick infobox (`hero-infobox-profile.html`) and used by the "Release date" sort of `/charas/` (`data-release`, `YYYYMMDD`, 0 when unknown).
*   **Usage**: `py tools/scrape_release_dates.py [--refresh]`; rerun after a new event post is published.
