# <Project>: project record (for agents)

This is the single source of truth for decisions, features, phases and open questions.
The owner keeps a short local version in `docs/REVIEW.md` (gitignored). Both use the same IDs.

## 0. How to maintain this file

- **IDs are permanent.** D-### decisions, F-### features, Q-### open questions, T#.# tasks.
  Never renumber or reuse an ID. Replace a decision by adding a new one and marking the old one `Superseded by D-0xx`.
- **At the end of every task:**
  1. Update the feature's status, its tests and its files in §4.
  2. Add any new decision to §3 and any new question to §6.
  3. Add a line to §7, the change log.
  4. If `docs/REVIEW.md` exists locally, rewrite its top (next action, status, decide, done) and sync its tables.
- **Statuses:** `planned` → `in progress` → `done` (checks pass). Also `blocked` (say why) and `dropped` (say why, keep the row).
- **A decision needs the owner's agreement.** Ask; don't decide product questions silently.
  Technical choices inside an agreed decision are fine, but record them.

## 1. Product

<What it is, who uses it, glossary of domain terms.>

## 2. Architecture and conventions

<Stack, code rules, where things live.>

## 3. Decisions

| ID | Date | Status | Decision |
|---|---|---|---|
| D-001 | YYYY-MM-DD | agreed | <decision; quote the owner when they made it> |

## 4. Features

| ID | Feature | Phase | Status | Tests | Main files |
|---|---|---|---|---|---|
| F-001 | <feature> | 1 | planned | | |

## 5. Phases and tasks

| Phase | Dates | Contents |
|---|---|---|
| 1 <name> | YYYY-MM-DD → YYYY-MM-DD | T1.1 … (F-001 – F-00x) |

Schedule note: <on time / N days late, why>.

## 6. Open questions

| ID | Question | Who answers | Needed by | Blocks |
|---|---|---|---|---|
| Q-001 | <question; options A/B; recommended answer> | owner | YYYY-MM-DD | F-00x |

## 7. Change log

- YYYY-MM-DD: <what was built (IDs), tests added with counts, check results, shared-environment actions>.
