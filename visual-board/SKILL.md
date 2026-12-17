---
name: visual-board
description: Shared visual iteration board (infinite canvas in the browser) for any project. Agent places concept takes, references and attempts; the human comments and picks; the agent answers and ships. A map tab shows the whole project (architecture, schema, data flow, screens, features). Use when the user wants a board, moodboard or storyboard, takes to compare, a visual map of the project, says "check the board", or the project already has a .board/ folder and you just produced something visual or changed the schema, routes or features.
---

A **board** is a `.board/` folder in the project root: `board.json` (the source of truth), `assets/` (images), and a local viewer. You and the human edit the same board. You use the CLI; they use the browser. Each change is one small locked operation, so neither side overwrites the other.

```bash
B="python3 $HOME/.claude/skills/visual-board/scripts/board.py"   # `$B <cmd> --help` for every flag
```

A board has **tabs**. The first holds decision rows (steps 2–6). The **map** is a set of small tabs: Overview, Data flow, Tables, Screens and Roadmap. Together they show how the whole project fits together. Build and re-sync them with [map.md](references/map.md). Each tab must be readable when it opens: `$B check --all` fails on crowded tabs, overlaps or a tiny fit zoom. `$B tab` lists tabs; `--tab ID` on `row`, `add`, `show` and `snap` picks one.

Read the board only through `$B show`, `$B inbox` and `$B get <id>`. Raw `board.json` is too long for your context. Cite cards by their ids (`n7`, `c12`) in chat and on the board.

## Vocabulary

- **Row**: one open question, shown as a horizontal strip of cards. Its **axis** is the single thing the takes in the row differ on ("how the jinn is bound to the king", "hero layout density").
- **Take**: one card answering the row's question: an image, a one-line idea, and a **Risk**.
- **Risk**: what is wrong or uncertain about this take *as drawn*. Write it after you have looked at the image. Example: "Drawn like this the smoke reads as the cartoon genie tail."
- **Reference**: a real-world image (photo, artwork, competitor screen), placed under the take it informs, with source and license.
- **Inbox**: the human's open comments plus any picks, rejects and moves since you last acked.
- **Done card**: the record of what went into the project (with file paths) and what was cut.

Kinds: `concept` (a take), `reference`, `attempt` (an animation or implementation try), `mockup` (in-context preview), `final`, `note`, `reply`, `done`. Statuses: `proposed`, `picked`, `rejected`, `done`. Rejected cards stay on the board with a red X: the board is an honest record.

## 1. Open the board

1. Run `$B show`. If it errors with "no board found", run `$B init --title "<project>"` in the project root.
2. Run `$B serve`. It is idempotent and prints the URL.
3. Run `$B inbox` on every return to an existing board, and handle it (step 5) before adding anything new.

Done when: the server URL is printed and the inbox is empty or handled.

## 2. Diverge: one row per open question

1. **Name the axis.** Run `$B row "<subject — stage>" --axis "<the one thing takes differ on>"`. If you can't state one axis, the question is two rows.
   Fix a row's name or axis later with `$B rowset R --title … --axis …`.
2. **Make 4–6 takes** that are far apart on that axis. Include the obvious answer, titled "Baseline: …", so the bold takes have something to be compared against.
3. For each take:
   1. Make or find the image (see [images.md](references/images.md)).
   2. Look at it (Read the file).
   3. Run `$B add --row R --title "<2–4 word name>" --text "<what it means for the project: mechanic, behaviour, use>" --risk "<what's off in this image>" --src <file> --prompt "<prompt used>" --tool "<tool>"`.
4. **Add 2–4 references** that ground the strongest takes: `$B add --kind reference --under <take> --src <file|url> --source-url … --license … --attribution …`. Copy the license from the source page; if you can't find it, write `unverified`.
5. When a row grows out of a picked card, pass `--from <parent id>` so the tree shows lineage.

Done when: every take in the row has an image, an idea line, and a Risk you wrote after looking at that image, and the takes differ on the stated axis.

## 3. Look at the board

Run `$B check` and `$B snap`, and Read the PNG it prints. Fix overlaps (`$B move id x y`), Risk lines that don't match their image, and takes that look alike (replace them).

Done when: the screenshot shows every row readable, with no card covering another.

## 4. Hand over

Tell the user, in at most 4 lines:
- the URL
- what is new (row names and card ids)
- the one decision you need from them

Then stop and wait. They react on the board: ✓/✗ on cards, comments by double-click or 💬.

## 5. Check the board

Do this when the user says "check the board", "I commented", or anything like it, and at the start of every return to a board.

1. Run `$B inbox`. Note the rev it prints. For each open comment, Read the target image path it prints. If a comment answers one of your earlier replies, the inbox shows the whole thread: read all of it before acting.
2. For each comment, either:
   - **Act**, if the comment is unambiguous ("make B bigger", "show ability mockups"). Build the new cards in a new row with `--from <target>`, then run `$B reply --to <c> --text "Done: <what you added, ids>" --resolve`.
   - **Ask**, if it is ambiguous. Run `$B reply --to <c> --text "My read: <one-sentence interpretation>\n\nQuestions:\n1. <forced choice citing ids>\n2. …"`. Ask at most 3 questions, each answerable with one word or one id.
3. For human picks and rejects in the inbox: build the next row only from picked cards. Leave rejected cards in place.
4. Run `$B ack --rev <the rev inbox printed>` once every item has a reply or an action. Anything the human did after that rev stays in the inbox for next time.

Done when: `$B inbox` prints "inbox empty".

## 6. Ship and record

When a picked take becomes real work (sprites in the atlas, a component in the codebase, a palette in the theme):
1. Do the project work.
2. Put a screenshot or render of the result on the board as a `mockup` or `final` card, with `--from` set to the take it came from.
3. Run `$B done --from <ids> --text "In: <what shipped>. Out: <what was cut>." --paths <files> --resolves <comment ids>`.
4. Mark the cut takes rejected (`$B status rejected <ids>`).

Done when: every picked card has a Done card or a newer row below it.

## Keep the board current during the project

The board is the project's visual memory. If it has map tabs, re-run the map extractor, `$B sync … --prune` and `$B check --all` after any change to the schema, routes, loaders or feature list. While working on a project that has a `.board/`, add a card whenever you produce something visual the user should see: an `attempt` for a try, a `mockup` for an in-context screenshot. Put it under the row it answers, with `--from` set to its parent. Run `$B inbox` at the start of each session. Before ending a working session that changed visuals, post a Done card.

## When the user asks how to use the board

They can:
- pan by dragging the background or holding Space
- zoom with Ctrl+wheel or a mouse wheel
- fit the board to the screen with `F`
- switch tabs with the tab bar or the keys `1`–`9`
- hover a card to light up everything connected to it and read its full description; click to keep it lit; `Esc` clears
- find a card (a table, a feature) with `/`
- drag cards to move them
- pick, reject or reset a card with ✓ / ✗ / ↺ on hover
- comment by double-clicking a card or empty canvas, or with `C`
- answer the agent's questions by commenting on its reply card (the purple-tinted ✦ card)
- edit their own comment by double-clicking it
- show resolved comments with `R`

Commit `.board/` with the project if they want the history. It ships with its own `.gitignore` for the lock and server files.
