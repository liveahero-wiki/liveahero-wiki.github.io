# Community Team Formation Submissions (wiki-cms)

Visitors read, filter and submit team formations on one page, the **Team Creator** (`/team_creator/`, `team-creator.md`). The page and its list (disclaimer, filters, sorting, cards) are drawn by this repo (`web/team-creator/`); the API, the submit form and the moderation backend are the separate **wiki-cms** Cloudflare Worker (repo `wiki-cms`, plans in `wiki-cms/docs/TEAM_CREATOR_PLAN.md` and `TEAM_CREATOR_WIKI_UI_PLAN.md`). This repo provides

| Piece | Where |
|---|---|
| Worker URL | `site.cms_url` (`wiki_plugins/site.js`) |
| The page (host `<div>`, intro) | `team-creator.md`; header link in `_includes/header.html` (Tools) |
| The page's app (list, filters, cards, disclaimer, team builder) | `web/team-creator/` -> `assets/cms/team-creator.js` (`vite.config.ts`, like every bundle under `web/`) |
| Links to the page | `_includes/team-creator-link.html`, used by `hero-infobox.html`, `sidekick-infobox.html`, `_layouts/event.html` and `guide/challenge_simulator.md` |
| Google sign-in callback | `cms-signin.html` -> `/cms-signin/` (wiki-cms docs/EMBED.md "Callback page"). Google severs the popup's `window.opener`, so the Worker redirects the popup here with the result in the URL fragment; the embed loader hands it to the waiting tab and closes the popup. Deliberately layout-less (no analytics that could record the fragment, not in the search index). Without it the popup ends on a 404. |
| Targets of a page | `wiki_plugins/lib/cms-groups.js` (Liquid filter `cms_targets`) |
| Registry of valid groups and targets | `cms-groups.11ty.js` -> `/api/cms-groups.json` |
| Roster for the plugin's pickers, icons and `limited` filter | `tools/generate_skill_search_index.py` -> `api/team-roster.json` |
| Game plugin (renders, edits and filters a team formation) | `web/cms-plugin/` -> `assets/cms/lah-team-formation.js` |
| Styles | `_sass/_cms.scss` (host variables, links), `web/team-creator/styles.css` (the list, classes `lah-tc-*`), `web/cms-plugin/styles.css` (the plugin's own markup, classes `cms-lah-*`) |
| Language hook | `setupCmsLang()` in `assets/main.js` |

Chara, event and guide pages carry **no embed** (no request to the Worker at all): they only link to the Team Creator with a pre-filtered URL hash.

## The page

`team_creator.md` is only a host element and a script:

```html
<div id="team-creator" class="team-creator"
     data-cms-api="{{ site.cms_url }}" data-cms-group="all"
     data-cms-plugin="/assets/cms/lah-team-formation.js" data-pagefind-ignore></div>
<script type="module" src="/assets/cms/team-creator.js"></script>
```

`web/team-creator/` (Preact, one bundle) draws everything under it: the disclaimer (wiki i18n keys `tc*` in `web/cms-plugin/i18n/`), the submit button, search, tag / language / hero filters, sorting, paging and the cards (the plugin's `TeamSummary` directly). Everything is one group, `all`: one cached `GET {cms}/api/v1/submissions/lah-team-formation/all` holds every approved team (no query string, default HTTP caching), and all filtering happens in the browser. The root element must **not** have `data-cms-type` (the wiki-cms `v1.js` would take it over). `web/cms-plugin/api-types.ts` is a verbatim copy of `wiki-cms/src/shared/api-types.ts` (the public blob shape is a contract between the two repos, like `plugin-api.ts`; `I18nText` and `Lang` resolve to `web/cms-plugin/i18n.ts`).

The submit form stays in wiki-cms. The submit button runs `import('{cms}/embed/v1.js')` on the first click (nothing from the Worker is loaded before; the page does not use a `<script>` tag for it) and then `window.cmsEmbed.openForm({ host, type, group, plugin, groupOptions, api, lang })`, where `host` is a dedicated empty `<div>` next to the list and `groupOptions` come from the blob (`wiki-cms/docs/EMBED.md`, "Opening the submit form from your own UI"). The embed stylesheet is injected when the form opens, so the list's classes are prefixed `lah-tc-` and never `cms-`.

## URL hash parameters

The filter state lives in the hash (`/team_creator/#hero=12641&t.teamType=auto`), so a filtered list can be bookmarked and the links of the other pages can pre-filter it. The list (`web/team-creator/catalog.ts`) owns `q`, `sort`, `lang` and `t.<tagKey>` (comma list); the plugin filters (`web/cms-plugin/filters.ts`) own the rest. Only non-default values are written.

| Key | Meaning |
|---|---|
| `target=<id>` | built for this one battle (a team without a target never matches). Links with several ids (`target=a,b`) keep the first well-formed one and drop the rest |
| `hero=<stockId>[,…]` | the team uses **all** of these heroes (the borrowed support counts) |
| `xhero=<stockId>[,…]` | the team uses **none** of these heroes |
| `sk=<stockId>[,…]` / `xsk=…` | the same for **active** sidekicks (passives are not filtered) |
| `tree=0` | hide teams where any slot needs the skill tree |
| `bloom=0` | hide teams where any slot uses blooming |
| `lim=<0..4>` | at most this many limited-time heroes (default 5 = no limit); `sort=limited` sorts by fewest first |

The borrowed support slot counts in every one of these (a viewer may own the unit that the submitter borrowed, and borrow a different one).

Links the wiki generates (`_includes/team-creator-link.html`): a hero card links `#hero=<stockId>` ("Community teams using this hero"), a sidekick card `#sk=<stockId>` ("…using this sidekick as active"), and every page with `team_formations` gets one `#target=<id>` link per target. Old anchors such as `#team-hero-10251` no longer exist; the tab-fragment code just finds no element.

## Team builder: share a link or submit (`?team=`)

A new team is put together in one place, the collapsed "Team builder" section that the page's "Build a team" button opens (`web/team-creator/Builder.tsx`). It loads the plugin's editor (the `data-cms-plugin` module, imported on first open) and keeps the team as a draft in `localStorage` (`draft.ts`). Once the team passes `validateTeam` against the roster and the group's options, it offers two actions:

- **Copy link** (no sign-in, nothing is sent to the Worker): a link `/team_creator/?team=<code>`, also shown in a selectable input.
- **Submit to the list…**: opens the wiki-cms form with the team passed as `openForm({ payload })`. The form shows the team read-only and asks only for the rest (title, tags, language, explanation, demo link, verification, and sign-in where the type needs it). The builder stays the only editor of a new team, so there is one draft for it; the form's own draft keeps just the other fields. Editing an existing submission still opens the form with its editable team (`edit`). `payload` needs a wiki-cms Worker that supports it (deploy the Worker first; see wiki-cms `docs/EMBED.md`).

**The form** (`web/cms-plugin/TeamEditor.tsx`) mirrors the game's formation screen: 5 fixed rows, each `[battle slot no.] [hero icon] [active sidekick icon] [Lv / P.Lv + design, Fans, Seal Lv + 3 passive slots] [drag handle]`. A fresh builder (no draft) starts with Akashi in row 1 and the borrowed-support role on row 4 (`default-team.ts`). The icons open picker popovers (`EntryGrid.tsx`: rarity and, for heroes, element chips plus a name search), the summary opens a dialog with the details (`SlotDetail.tsx`: `NumSlider` sliders for Lv, P.Lv, Fans and Seal Lv, the Design select, skill tree and passives), and the handle drags the row (Up/Down arrows from the keyboard). Like the game, the empty rows are skipped when the team is emitted: heroes in rows 1, 2 and 5 become battle slots 1, 2 and 3, so there is no "add slot". The borrowed support is a team-level switch (`supportOn`, shown in `optional` mode only, on in a fresh builder; `required` mode is always on) plus a "Support" radio on the slot-number line of every row (so it fits 375px) that picks the row carrying the role (`supportKey`, follows the row when dragged, remembered while the switch is off; switching on picks row 4 unless a row was remembered). The radio is available on empty rows too, and an empty support row means no support in the payload. The payload (and so wiki-cms) is unchanged by the form.

"Remix" on a published team in the list loads its team into the builder through the same path as "Edit a copy" (`remixTeam` re-validates it first). Only the team is copied (it includes the target), never the title, tags, language, explanation or demo link.

`?team=` is a query parameter, so it never collides with the filter hash. The code (`web/team-creator/share.ts`) is a compact versioned binary layout in base64url (about 60-150 characters; the layout is documented at the top of the file). It carries only the team and its target: no title, explanation, demo link or tags. **The layout is a public contract**: links live in chats for years, so a change must bump `VERSION` and keep decoding the old versions.

A page opened with `?team=` shows the team read-only above the list (`SharedTeam.tsx`, the plugin's `TeamDetail`) with a "not reviewed" note. The link is untrusted: it is decoded and then run through the same validator as a submission against the live roster and group options, and anything wrong (unknown card, a code from a newer version, a group that no longer allows support) shows "invalid or outdated" instead of a card. "Edit a copy" replaces the draft with the shared team (after a confirm when the draft is not blank) and opens the builder. Submitting from a shared link is not built.

## Targets (`team_formations:` front matter)

A target is a fight that a team can be built for ("Built for battle" in the form, a chip on the card, a filter). Anything else goes in the team's name. A page lists its targets in `team_formations:` (event, guide and other non-chara pages):

```yaml
team_formations:
- quest: 616001                 # a questId; the id defaults to quest-616001, the ja label to the QuestMaster name
  label: Simulator - Lantern-type Kaibutsu (SSS)   # a string (en) or a map of en / ja / zh-Hans / zh-Hant
- id: rogue-2609                # no QuestMaster entry: id and label are both required
  label:
    en: "Unexplored: The Inventor and the Runaway Mechanism - final boss"
    ja: "…"
  icons: [icon_viscunam_h01]    # optional: sprite file stems, main first (see below)
  retired: true                 # optional on any entry
```

- `id`: `^[a-z0-9][a-z0-9-]{0,63}$`, unique across the whole site, **permanent**: it is stored in submissions and used in links. By convention `quest-<questId>` for real quests and `rogue-<event>` for Unexplored bosses.
- `label`: at least one language. The plugin falls back from the UI language to `en`, then `ja`, then any language present. QuestMaster (Japanese) only supplies a default `ja` label.
- `retired: true`: hidden from the submit form, but still valid and filterable. **To remove a target, retire it, never delete it**: a deleted id makes the rows that use it fail validation when a moderator edits them (the plugin shows an unknown id as a plain chip with the raw id).
- `icons`: optional list (at most 4) of sprite file stems, main first, shown before the target's name in the editor's picker, the list filter's picker and the card chip. Each stem is a file of `cdn/Sprite/` without `.png`, written with its prefix: `icon_viscunam_h01` (a hero icon, e.g. the Unexplored location), `icon_<boss>_h01` (the boss), `item_<name>` (the drop of a farming quest). Letters, digits and `_` only (the plugin builds `cdn/Sprite/<stem>.png`); the build fails on anything else. Typical entry: Unexplored = location icon + boss icon, farming quest = the drop item. No `icons:` = name only; an image that fails to load is hidden.
- The target's `url` is the page that declares it (the chip links to it).

Adding or retiring a target is a wiki-only change: edit the front matter and deploy the wiki. The Worker's hourly cron refetches the registry and republishes the group; `cms republish --type lah-team-formation` does it at once. Until then a submission that picks the new target is rejected (`target_unknown`).

The build **fails** (with a message naming the page) for: an entry with neither `quest` nor `id`; `quest` not an integer; a malformed `id`; `icons` that is not a list of at most 4 file stems; an entry without any label (a `quest` in QuestMaster has its Japanese name); a label that is not a non-empty string or a map of the four languages; `retired` not a boolean; the removed `support` key (a borrowed support is optional for every team); `team_formations` that is not a list (also `true`) or that is on a chara page; the same id twice on a page or on two pages. A `quest` that is not in `QuestMaster` only **warns** (it is just a convenience), and then `label` is required.

## Registry `/api/cms-groups.json`

```json
{ "groups": { "all": { "title": "Team Creator", "url": "/team_creator/",
    "options": { "support": "optional",
      "targets": [ { "id": "quest-616001", "label": { "en": "Simulator - Lantern-type Kaibutsu (SSS)", "ja": "シミュレート・灯篭型カイブツ" }, "url": "/guide/challenge_simulator/" } ] } } } }
```

Targets are in collection order (the order of the picker and the filter). `support: 'optional'` lets a team leave out the borrowed support. wiki-cms is pointed at this file with `--groups-url` and refetches it hourly (and when a group is unknown); the Worker's validator and the plugin both read `options.targets` from it.

## Roster: part-time units and passive items

`api/team-roster.json` lists every hero and sidekick stock, including the part-time ("非常勤ヒーロー") units that the skill search flags `isMob` (e.g. 10431, rarity-1 sidekick cards). It also has `items: [{ itemId, name, resourceName }]`: the skill books (`TEAM_PASSIVE_ITEM_IDS` in `tools/generate_skill_search_index.py`, currently 65, 66, 80-82, 108-113) that can take a sidekick passive slot. A team stores such an item in the slot's `passives` array by **itemId** next to the sidekick stockIds (item ids are below 10000, sidekick stockIds above, so they never collide). Items count towards the 2 / 3 (bloom) passive cap, an item cannot repeat within one hero (`passives_duplicate`) but can on different heroes, they skip the same-character rule, and an id that is in neither the sidekick nor the item list of the roster fails as `unknown_sidekick`. Adding a book is a one-line change to `TEAM_PASSIVE_ITEM_IDS` (regenerate the roster; wiki-cms picks it up with its hourly roster refresh).

## Roster `limited`

`api/team-roster.json` (all four languages' names, written by every run of `tools/generate_skill_search_index.py`) has `limited: boolean` on every hero and sidekick: `limited: true` on the card's entry (`heroes[]` / `sidekicks[]`, matched by `stockId`) in the chara page's front matter; missing = `false`; every hero whose `stockId` ends in 2 or above is always `true`. The plugin counts the `limited` heroes of every slot for the "max limited-time heroes" filter and the `limited` sort. After changing `limited:` on a chara page, regenerate the roster.

## Language

The embed picks its UI language from `data-cms-lang` on the host element, then `<html lang>`, then `navigator.language`, and re-renders on a `cms:lang` event (`detail` = `en | zh-Hans | zh-Hant | ja`) fired on the host. The wiki's own language choice is `<html data-skill-lang>` (the skill-name language picker, kept in `localStorage.skillSearchLang`, shared with the Skill Search page; see `_includes/js/skill-lang.js`), which uses the same four codes. `setupCmsLang()` in `assets/main.js` copies it to `data-cms-lang` of every `.cms-submissions` (so the host needs that class) on load and, on the `skilllangchange` event, updates the attribute and dispatches `cms:lang`. The picker only shows on pages with skill text (chara pages); on the Team Creator the language is the stored/detected one.

## Links in explanations

Explanations can contain up to 3 external `[text](https://…)` links. wiki-cms validates and renders them as `<a class="cms-ext">…<span class="cms-ext-host">host ↗</span></a>` (see wiki-cms `docs/EMBED.md`, "Links in explanations"). `web/team-creator/styles.css` styles `.lah-tc-expl a.cms-ext` / `.cms-ext-host`, and `Card.tsx` shows `tcExtLinksNote` (all four `web/cms-plugin/i18n` bundles) when the opened explanation contains `class="cms-ext"`. Deploy this wiki change before the wiki-cms Worker starts accepting links.

## Theming

`_sass/_cms.scss` maps `--cms-fg/--cms-bg/--cms-border/--cms-accent/--cms-muted/--cms-chip-bg/--cms-support-bg` on `.cms-submissions` to the wiki's tokens (`--text`, `--bg`, `--colorGrey`, `--link`, `--color50`) for light and `html[data-theme="dark"]`; `--cms-support-bg` is `#d9f4f7` (light) / `#1d4a52` (dark). The embed's core stylesheet and the plugin's (`.cms-lah*`, injected once as `<style id="cms-plugin-lah-team-formation">`) read the same variables.

## Plugin

`web/cms-plugin/` is a Preact module implementing wiki-cms' `SubmissionPlugin` (`plugin-api.ts` is a verbatim copy of `wiki-cms/src/shared/plugin-api.ts`; its `Lang` import resolves to `i18n.ts`). Besides the summary / detail / editor it holds the filters that `web/team-creator/` uses directly (not through the plugin bundle): `filters.ts` (state, hash keys, matcher, pure), `FilterPanel.tsx` + `FilterControls.tsx` (the `basic` part: a "Built for battle" button opening a single-select popover (with a × clear button), and one search box for heroes and sidekicks whose suggestions each have a [+] (must use) / [-] (must not use) button; the `advanced` part: skill tree, blooming, max limited-time heroes) and the sort `limited`. `targets.ts` parses `options.targets` (with `icons`) for the editor ("Built for battle" button opening the `TargetPicker.tsx` popover: a General purpose row, then one row per target with its icons), the chip and the filter (the same popover with an "Any battle" row); `validate.ts` mirrors the Worker's validator (support mode `required` / `optional` / `none`, `target_unknown`). UI strings are in `i18n/` (`en`, `zh-Hans`, `zh-Hant`, `ja`; a test keeps them in sync).

## Building and running locally

| What | How |
|---|---|
| Worker URL | `https://wiki-cms.rongjie.workers.dev` when `ELEVENTY_ENV=production` (CI), otherwise `http://localhost:8787` (local `wrangler dev`); `CMS_URL` overrides either (`wiki_plugins/site.js`) |
| Roster | `py tools/generate_skill_search_index.py --lang en` writes `api/team-roster.json` (all four languages, every run; CI already runs the generator) |
| Team Creator app | `pnpm build:team-creator` (also part of `pnpm build`) writes `assets/cms/team-creator.js`; `pnpm typecheck` (one project for all of `web/`); its tests run with `pnpm test` |
| Plugin | `pnpm build:cms-plugin` (also part of `pnpm build`) writes `assets/cms/lah-team-formation.js`; `pnpm watch:cms-plugin` rebuilds on change (the app has no watch script: rerun `pnpm build:team-creator`); `pnpm dev` serves the standalone harness at `/cms-plugin/dev/dev.html` (editor scenarios, filter panels) |
| Tests | `pnpm test` (`wiki_plugins/lib/cms-groups.test.js`, the plugin's tests), `pnpm typecheck` |

End to end on one machine:

1. In `wiki-cms`: `wrangler dev` (port 8787). Register the type once in the local database: `cms type add lah-team-formation --origins http://localhost:8080 --plugin-url http://localhost:8080/assets/cms/lah-team-formation.js --groups-url http://localhost:8080/api/cms-groups.json`.
2. Here: `pnpm build` (or `pnpm watch:cms-plugin` and `pnpm build:team-creator`), and `pnpm eleventy:dev` (port 8080; `CMS_URL` defaults to the local Worker outside production builds).
3. Open `/team_creator/` (or a chara page, then follow its "Community teams using this hero" link), try the filters, submit, approve in the admin portal; the list shows it after the cache TTL (or at once with the devtools cache disabled).

## Contributor accounts (Team Creator)

Team submissions need a contributor account (Discord, account at least 30 days old). The session belongs to the wiki-cms embed (`window.cmsEmbed.contrib`; bearer token in this page's `localStorage` under `cms-contrib:<api>`, change event `cms:contrib`); `web/team-creator/account.ts` only mirrors it (through `cmsEmbed.contrib.session()` once the embed is loaded, else by reading the stored session) and loads nothing for visitors who never signed in (the embed is prefetched on hover/focus of the buttons so the sign-in popup can open inside the click).

- **Page:** header shows "Sign in" or "Signed in as … · My submissions (n) · Sign out". **My submissions** (`MySubmissions.tsx`) lists the owner's teams in every state (also the ones not public yet), the pending/rejected edit status with the moderator's note, **Edit** and **Withdraw edit**. Own teams in the list get an **Edit** button.
- **Editing:** `openCmsForm({ …, edit: editStart(sub) })` opens the wiki-cms form prefilled; a published team's edit is queued for a moderator and the public list keeps the old text until it is approved. The page passes `onClose` to `openForm` and reloads "my submissions" when the dialog closes.
- **Contract:** the DTOs (`ContribSubmission`, `ContribContent`, …) are in `web/cms-plugin/api-types.ts`, a verbatim copy of wiki-cms `src/shared/api-types.ts`. Strings are the `tc*` keys in `web/cms-plugin/i18n` (4 languages; ja/zh to be reviewed). The public blob is unchanged.
- Design and security notes: wiki-cms `docs/ARCHITECTURE.md` ("Contributor accounts"); the wider feature is in [CONTRIBUTOR_EDITING.md](CONTRIBUTOR_EDITING.md).
