---
name: project-record
description: >
  Keep a project's living record: docs/PROJECT.md (agent detail) and docs/REVIEW.md (owner's
  short ADHD-friendly view in ASD-STE100), sharing permanent D-/F-/Q- IDs for decisions,
  features and open questions. Use when setting up a project's docs, at the end of every
  task, when the owner answers or raises a question, when a product decision is made, or
  when the owner asks "what's the status" / "what do I need to decide".
---

Two files record the project. They share one set of permanent IDs.

| File | Reader | In git | Holds |
|---|---|---|---|
| `docs/PROJECT.md` | agents | yes | full detail: every decision, feature, question, phase, change log |
| `docs/REVIEW.md` | the owner | **no** (gitignored, personal) | a short scannable summary of the same IDs |

`PROJECT.md` is the single source of truth. `REVIEW.md` is a view of it; when they differ, fix `REVIEW.md`.

## IDs

- **D-###** decision · **F-###** feature · **Q-###** open question · **T#.#** task inside a phase.
- IDs are permanent. Never renumber or reuse one. Take the next free number.
- Replace a decision by adding a new D- entry and marking the old one `Superseded by D-0xx`.
- Close a question by striking it through and naming its answer: `~~Question?~~ Answered 2026-11-22: yes (D-054).` Keep the row.

## Setup (once per project)

1. Copy `templates/PROJECT.md` to `docs/PROJECT.md` and `templates/REVIEW.md` to `docs/REVIEW.md`. Fill §1 Product and §5 Phases from what you know; ask the owner for the rest.
2. Add `docs/REVIEW.md` to `.gitignore`. Confirm with `git check-ignore docs/REVIEW.md`.
3. Point the agent file (`AGENTS.md` / `CLAUDE.md`) at `docs/PROJECT.md`: "Read it before any work; update it at the end of every task."
4. Put the REVIEW.md rules (the section below) in a gitignored `CLAUDE.local.md`, so every session keeps the owner's file current.

Done when both files exist, REVIEW.md is ignored, and the agent file points at PROJECT.md.

## Questions and decisions

The owner makes product decisions. The agent never makes one silently.

1. When a product choice comes up, add a **Q-** row: the question, options A/B, a recommended answer, who answers, needed-by date, what it blocks.
2. Ask the owner in chat. Lead with the recommendation.
3. When the owner answers, add a **D-** row that quotes the owner's words (`Owner: "…"`), states what was built, and names the main files. Close the Q- row with a link to the D-.
4. Technical choices inside an agreed decision need no question, but record them in the D- row or the change log.
5. A decision the agent had to make to keep going is still a D- row, marked `Agent design; owner to check.`, and it goes into REVIEW.md's **Decide** table.

## End of every task

Do all of these before you report the task done:

1. **PROJECT.md §4:** set the feature's status, its tests and its main files.
2. **PROJECT.md §3 / §6:** add every new decision and every new question.
3. **PROJECT.md §5:** update the schedule note if the plan moved.
4. **PROJECT.md §7:** add one change-log line at the top: date, what was built, tests added with counts, check results, anything run on shared environments.
5. **REVIEW.md:** rewrite the top four sections (next action, status, decide, done) and sync the Decisions and Features tables, one line per ID.

Done when every ID touched this task appears in both files with the same status.

## Status request

When the owner asks for status, read REVIEW.md's top four sections and `git status` / unpushed commits. Answer in that order: next action, status, what is waiting on the owner (open Q- rows), one next step.

## Rules for docs/REVIEW.md

The owner has ADHD and reads this file to review progress. Keep it short and scannable.

- Write in ASD-STE100 Simplified Technical English:
  - Instructions: max 20 words per sentence. Descriptions: max 25 words.
  - One instruction per sentence. Use the imperative ("Run", "Open").
  - Active voice. Simple present or simple past tense.
  - One word for one meaning. Simple words ("use", not "utilize"; "start", not "commence").
  - No noun clusters of more than 3 words. No "-ing" words used as nouns.
  - Lists and tables, not paragraphs.
- Section order, top to bottom:
  1. **▶ Your next action**: one action, doable in under 2 minutes.
  2. **Status**: phase, task, schedule (days late/early), target date.
  3. **Decide**: table of open Q- rows (and agent-design D- rows to check), each with a recommended answer. Most urgent first.
  4. **Done**: newest first, max 5 rows, each with "How to check".
  5. **Phases**: one row per phase with a status emoji.
  6. **Decisions**: one line per D-.
  7. **Features**: one line per F-, legend `✅ Done · 🔨 In progress · ⏳ Planned · 🅿️ Later`.
- Details go in PROJECT.md, never here.
- When a phase ends, move its finished features into one collapsed `<details>` block at the bottom.

## Rules for docs/PROJECT.md

- Statuses: `planned` → `in progress` → `done` (tests written and the project's check command passes) · `blocked` (say why) · `dropped` (say why, keep the row).
- A feature is not `done` without its tests listed in the Tests column.
- Dates are absolute (`2026-11-22`), never "yesterday".
- Split when the file passes ~800 lines: move §3 to `docs/decisions/D-###.md` and §4 to `docs/features/F-###.md`, keep one-line index tables. Keep the IDs.
