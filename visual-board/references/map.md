# Project map tabs

A **map** shows how the whole project fits together:
- architecture
- data sources and loaders
- database tables
- screens
- features

Cards are real board nodes, so the human can comment on a single table or feature. Re-syncing updates the cards in place.

**The rule that matters most:** each tab must be readable when it opens. Don't put everything on one canvas. 150 cards and 270 arrows on one tab is a hairball nobody can read, even when no two cards overlap. Build **several small tabs**, overview first, and put detail behind hover.

## 1. Split the map into tabs

One spec per tab. Typical set (drop the ones the project doesn't have):

| Tab | Cards | Arrows |
|---|---|---|
| **Overview** | people/clients → app parts → one card per database area → where it runs. About 10–20 cards. | Request and data flow, labelled. Under 10. |
| **Data flow** | sources → loaders/jobs/APIs that write data → database areas (one card each) | Source → loader, loader → area it writes. Mark side-effect writes (audit rows) `quiet`. |
| **Tables** (one tab per ~20 tables) | Compact table cards grouped in area zones | FK arrows within the tab; joins with no FK `quiet` |
| **Screens** | Pages grouped by section; roles as tags | None; put "built by F-xxx" and tables used in `detail` |
| **Roadmap** | Features by phase. A finished phase collapses into one summary card. | None |

**Budget per tab (`$B check` enforces it):**
- at most 40 cards
- at most 30 always-on arrows
- at least 40px between cards
- nothing on a zone title or subtitle
- **fit zoom of at least 0.5** in a 1280×800 window. Map cards use 18px titles (17px for table names), so titles show at 9px or more when the tab opens. Decision tabs get only the overlap checks.

If a tab fails, split it or summarise. Don't shrink the gaps.

## 2. Derive every card and arrow from the code

Write an extractor in a scratch folder outside the project and outside this skill. It reads the project's files and writes one spec per tab. Every card and arrow must come from a file you can name. Don't link two things because they sound related.

| Layer | Read it from | Arrows |
|---|---|---|
| Tables, columns, PK/FK | Schema files (ORM models, migrations, `schema.prisma`, Drizzle/SQLAlchemy/Django models), parsed, not regexed per line: handle spreads/mixins, composite keys, table-level foreign keys | FK: from the column (`from_field`) to the target column (`to_field`) |
| Joins with no FK | Shared key columns (e.g. an external id stored in several tables) | Dashed, `quiet` |
| Loaders / jobs / APIs | Scripts and route handlers plus the modules they import. Count real writes (`insert/update/delete`, SQL `INSERT/COPY/UPDATE`). Follow cross-module imports only for writer-named functions. Leave out tooling that writes nothing (migrations, setup). | Loader → area it writes |
| Sources | Script headers and docs that say what each loader reads | Source → loader |
| Screens | Route files; roles from the permission check that gates the page | (in `detail`) |
| Features / decisions | The project record (e.g. `docs/PROJECT.md`): id, phase, status, files column | (in `detail`) |
| Architecture | Agent docs, deploy docs, Dockerfiles, compose files | Request and data flow |

Stamp `branch@sha (date)` in a legend note. If the newest code is on a feature branch, label features whose files are missing on main ("not on main"). Say which cards are hand-written from docs rather than derived.

## 3. Keep cards short; detail on hover

- **Card text:** a title plus at most ~2 short lines (≤ 90 characters). Everything else goes in `detail`, which the viewer shows as a hover tooltip and `/` find searches.
- **Table cards:** PK and FK columns first, up to about 7 rows, then one `+N more columns` row whose `note` lists the rest. Put the table's description in `detail`. A join to a table on another tab can't be drawn, so name it in that column's `note` (`joins other.id (no FK)`) rather than dropping it.
- **Arrows:** `"quiet": true` hides an arrow until its card is hovered or clicked. Use it for every arrow that isn't the main story of the tab.

## 4. Lay it out

Place cards with explicit `x`/`y`. Rows are for decision tabs, not for maps.

- **Flow left → right in columns.** Put a parent before its children: sources before loaders, a referenced table before the tables that point at it. Then arrows run one way and don't cut through stacks. Arrows between two columns are drawn side to side; arrows inside one column go down.
- **Zones:**
  - The title sits 34px above the frame, the subtitle inside the top ~56px. Start cards 76px below the zone top.
  - Leave 110px between zones and 48px between cards.
- **Sizes:** compute each card's height with the board's own formula (`estimate_height` in `scripts/boardlib.py`) before stacking.
- **Shape:** aim for a landscape block near 16:10. A tab that is one long strip opens at a tiny zoom. Pack zones into rows: try each zone's column count and a few row widths, and keep the layout with the largest fit zoom. Put legend notes in free space beside the zones, not far below them.
- **Colours:** one per area. Table and area cards take their area's colour, and arrows take one colour per kind.

## 5. Sync spec

```json
{"tab": {"id": "data", "title": "Tables"},
 "nodes": [
  {"key": "zone:auth", "kind": "zone", "title": "Accounts", "text": "subtitle", "x": 0, "y": 0, "width": 640, "height": 420, "color": "#2f6fe4"},
  {"key": "table:user", "kind": "entity", "title": "user", "x": 28, "y": 76, "width": 250, "color": "#2f6fe4",
   "detail": "One row per account.", "fields": [{"name": "id", "type": "uuid", "pk": true},
   {"name": "team_id", "type": "uuid", "fk": "team.id"}, {"name": "+6 more columns", "note": "email, name, …"}]},
  {"key": "page:/users", "kind": "component", "title": "/users", "text": "Admin list of accounts.", "tags": ["admin"],
   "detail": "Built by F-011. Uses: user, session.", "color": "#3d4a5c", "x": 0, "y": 0, "width": 280}
 ],
 "edges": [
  {"key": "fk:user.team_id", "from": "table:user", "to": "table:team", "from_field": "team_id", "to_field": "id", "color": "#55607a"},
  {"key": "join:x.ext_id", "from": "table:x", "to": "table:y", "style": "dashed", "quiet": true}
 ]}
```

- **Kinds:**
  - `zone`: a frame drawn behind other cards, not draggable.
  - `entity`: a table card with columns.
  - `component`: a titled card with tags and a colour bar.
  - Any normal kind also works.
- **Node fields:** `detail` is hover text. On a table card it sits on the name bar, and each column row keeps its own tooltip. Edge fields: `quiet` means the edge is shown on focus only.
- **A sync replaces each keyed card's tags, colour, fields and detail.** Leave a field out of the spec and it is cleared.
- **`key`** is the identity. Keep keys stable across runs (`table:<name>`, `page:<route>`, `feat:<id>`), so ids, comments and the human's drag positions survive a re-sync. Keys are per tab.
- **Tags** with these words get colours: `done`, `live`, `planned`, `later`, `in progress`, `branch`, `not merged`, `superseded`, `unused`.

Run it, check it, look at it:

```bash
for t in overview flow data screens roadmap; do $B sync out/$t.json --prune; done
$B check --all          # exit 1 on any problem: fix the layout, not the limits
$B snap --tab overview  # and every other tab: read the image before handing over
```

- **`--prune`:** removes cards and edges that are no longer in the spec. A card with a comment on it is kept and tagged `gone from source`.
- **`check`:** works from the stored geometry. Also look at each snap for arrows that cut through cards and for text that overflows its card. In a browser you can measure the same things per tab: overlapping boxes, content below a card's bottom, and title font size × zoom.
- **Opening view:** the viewer opens a tab fitted. After a re-sync moves the cards, it drops the saved view.

## 6. Keep it current

Re-run the extractor, sync and `check` whenever the schema, routes, loaders or feature list change. Do it before posting a Done card that changed any of them. Human comments on map cards come through `$B inbox` like any other comment, tagged with the tab.
