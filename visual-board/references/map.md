# Project map tab

A **map** is a second tab on the board that shows how the whole project fits together:
- architecture
- data sources and loaders
- every database table with its columns
- screens
- features

Cards are real board nodes, so the human can comment on a single table or feature. Re-syncing updates the cards in place.

## 1. Derive every card and arrow from the code

Write an extractor script in a scratch folder outside the project and outside this skill. It reads the project's files and writes a sync spec (format below). Every card and every arrow must come from a file you can name. Don't link two things because they sound related.

| Layer | Read it from | Arrows |
|---|---|---|
| Tables, columns, PK/FK | Schema files (ORM models, migrations, `schema.prisma`, Drizzle/SQLAlchemy/Django models), parsed, not regexed per line: handle spreads/mixins, composite keys, table-level foreign keys | FK: from the column (`from_field`) to the target column (`to_field`), solid |
| Joins with no FK | Shared key columns (e.g. an external id stored in several tables) | Dashed, labelled by the column |
| Loaders / jobs / APIs | Scripts and route handlers, plus the modules they import. Count real writes (`insert/update/delete`, SQL `INSERT/COPY/UPDATE`). Follow cross-module imports only for writer-named functions | Loader → table it writes |
| Sources | Script headers and docs that say what file or API each loader reads | Source → loader |
| Screens | Route files; roles from the permission checks they call | Feature → screen |
| Features / decisions | The project record (e.g. `docs/PROJECT.md`): id, phase, status, and its files column | Feature → screen, script or table its files touch |
| Architecture | Agent docs, deploy docs, Dockerfiles, compose files | Request and data flow |

Stamp the map with `branch@sha (date)` in a legend card and in the architecture zone. If the newest code is on a feature branch, check what it contains with `git merge-base --is-ancestor`, and label features that are not merged yet.

## 2. Lay it out as zones

Place cards with explicit `x`/`y`. Rows are for decision tabs, not for maps.

- **Flow left → right:** sources → loaders → database (one zone per domain) → screens → features grouped by phase. Architecture goes in a band above.
- **Sizes:** compute each card's height with the board's own formula (`estimate_height` in `scripts/boardlib.py`) before stacking. Otherwise cards overlap.
- **Check overlaps:** after syncing, check for overlapping cards and for cards outside their zone. Then `snap --tab map` and look at it.
- **Colours:** one per domain zone. Table cards take their domain's colour. Edges use one colour per kind, and the legend card says what each colour means.

## 3. Sync spec

```json
{"tab": {"id": "map", "title": "Project map"},
 "nodes": [
  {"key": "zone:db", "kind": "zone", "title": "Database", "text": "subtitle", "x": 0, "y": 0, "width": 900, "height": 600, "color": "#2f6fe4"},
  {"key": "table:user", "kind": "entity", "title": "user", "x": 20, "y": 60, "width": 268, "color": "#5b6472",
   "text": "One row per account.", "fields": [{"name": "id", "type": "uuid", "pk": true},
   {"name": "team_id", "type": "uuid", "fk": "team.id", "note": "tooltip text"}]},
  {"key": "page:/users", "kind": "component", "title": "/users", "text": "…", "tags": ["admin"], "color": "#3d4a5c", "x": 0, "y": 0, "width": 320}
 ],
 "edges": [
  {"key": "fk:user.team_id", "from": "table:user", "to": "table:team", "from_field": "team_id", "to_field": "id", "color": "#55607a"},
  {"key": "join:x.ext_id", "from": "table:x", "to": "table:y", "style": "dashed", "label": "ext_id"}
 ]}
```

- **Kinds:**
  - `zone`: a frame drawn behind other cards, not draggable.
  - `entity`: a table card with columns.
  - `component`: a titled card with tags and a colour bar.
  - Any normal kind also works.
- **`key`** is the identity. Keep keys stable across runs (`table:<name>`, `page:<route>`, `feat:<id>`), so ids, comments and the human's drag positions survive a re-sync.
- **Tags** with these words get colours: `done`, `live`, `planned`, `later`, `in progress`, `branch`, `not merged`, `superseded`, `unused`.

Run it:

```bash
$B sync spec.json --prune
$B snap --tab map
```

`--prune` removes cards and edges that are no longer in the spec. A card with a comment on it is kept and tagged `gone from source`.

## 4. Keep it current

Re-run the extractor and `$B sync … --prune` whenever the schema, routes, loaders or the feature list change. Do it before posting a Done card that changed any of them. Human comments on map cards come through `$B inbox` like any other comment, tagged with the tab.
