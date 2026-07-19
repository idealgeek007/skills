---
name: atomic-commit
description: >
  Atomic commit maker with ultra-compressed messages. Splits working changes into logically
  atomic commits, one concern per commit, each with a terse Conventional Commits message
  (subject ≤50 chars, body only when "why" isn't obvious). Presents the full numbered commit
  plan to the user for confirmation before committing. Always takes a safety backup stash
  first. Use when user says "write a commit", "commit", "commit message", "generate commit",
  "/commit", or invokes /atomic-commit. Auto-triggers when staging changes.
---

Split the working tree into atomic commits. Write each message terse and exact — Conventional
Commits format, no fluff, why over what.

## Step 0 — Backup first (ALWAYS, before anything else)

The moment this skill starts, take a safety backup that does NOT disturb the working tree:

```sh
git stash create "atomic-commit backup $(date -u +%FT%TZ)" \
  | xargs -r -I{} git stash store -m "atomic-commit backup $(date -u +%FT%TZ)" {}
```

- `git stash create` snapshots tracked changes into a dangling commit and prints its SHA
  **without** touching the working tree or the stash stack.
- `git stash store` records that SHA in the stash list so it survives GC and is easy to find.
- If `git stash create` prints nothing (no tracked changes), skip storing — but still surface
  that there was nothing to back up.

Tell the user the backup exists and how to recover:
- List it: `git stash list` (look for the `atomic-commit backup …` entry)
- Restore it: `git stash apply <stash-ref>` (use `apply`, not `pop`, so the backup is kept)

Untracked files are NOT captured by `git stash create`. If untracked files are part of the work,
note this to the user so they know the backup only covers tracked changes.

## Step 1 — Plan the atomic commits

Inspect the diff (`git status`, `git diff`, `git diff --staged`) and group changes into the
smallest set of self-contained, logically atomic commits:

- **One concern per commit.** A refactor and a feature never share a commit. A bug fix and its
  unrelated formatting cleanup never share a commit.
- Each commit should build/pass on its own where practical — no commit that only compiles once a
  later commit lands.
- Order commits so dependencies come first (e.g. new util before the code that uses it).
- Prefer several small commits over one broad one. When in doubt, split.

## Step 2 — Show the plan to the user, then wait

Before staging or committing **anything**, present the full plan as a numbered list so the user
sees exactly what will happen. One entry per planned commit, in commit order:

```
Planned atomic commits (N total):

  Commit 1: <type>(<scope>): <subject>
    what: <one line — what this commit changes>
    files: path/a.ts, path/b.ts        (or specific hunks when a file is split)

  Commit 2: <type>(<scope>): <subject>
    what: <one line>
    files: path/c.ts

  …
```

Then **stop and wait for the user's go-ahead** before touching the index. The user may reorder,
merge, split, drop, or reword commits — apply their edits to the plan and re-show it if the change
is non-trivial. Only proceed to Step 3 once they confirm (e.g. "go", "yes", "commit").

Skip the wait only if the user explicitly asked for it upfront (e.g. "commit without asking",
"auto"). The backup stash from Step 0 still runs regardless.

## Step 3 — Commit each group

Once confirmed, work through the plan in order. Stage each group precisely — `git add <path>` for
whole files, `git add -p` (patch mode) to peel apart unrelated hunks in the same file — then commit
that group before staging the next. After each commit, echo `Commit K/N done: <subject>` so the
user can follow progress.

## Message rules per commit

**Subject line:**
- `<type>(<scope>): <imperative summary>` — `<scope>` optional
- Types: `feat`, `fix`, `refactor`, `perf`, `docs`, `test`, `chore`, `build`, `ci`, `style`, `revert`
- Imperative mood: "add", "fix", "remove" — not "added", "adds", "adding"
- ≤50 chars when possible, hard cap 72
- No trailing period
- Match project convention for capitalization after the colon

**Body (only if needed):**
- Skip entirely when subject is self-explanatory
- Add body only for: non-obvious *why*, breaking changes, migration notes, linked issues
- Wrap at 72 chars
- Bullets `-` not `*`
- Reference issues/PRs at end: `Closes #42`, `Refs #17`

**What NEVER goes in:**
- "This commit does X", "I", "we", "now", "currently" — the diff says what
- "As requested by..." — use Co-authored-by trailer
- "Generated with Claude Code" or any AI attribution — unless the user's own rule requires an `Assisted-by`/AI-attribution trailer, then add it as a trailer
- Emoji (unless project convention requires)
- Restating the file name when scope already says it

## Examples

Diff: new endpoint for user profile with body explaining the why
- ❌ "feat: add a new endpoint to get user profile information from the database"
- ✅
  ```
  feat(api): add GET /users/:id/profile

  Mobile client needs profile data without the full user payload
  to reduce LTE bandwidth on cold-launch screens.

  Closes #128
  ```

Diff: breaking API change
- ✅
  ```
  feat(api)!: rename /v1/orders to /v1/checkout

  BREAKING CHANGE: clients on /v1/orders must migrate to /v1/checkout
  before 2026-06-01. Old route returns 410 after that date.
  ```

## Auto-Clarity

Always include body for: breaking changes, security fixes, data migrations, anything reverting a prior commit. Never compress these into subject-only — future debuggers need the context.

## Boundaries

- **Backup before touching anything** — Step 0 is mandatory and runs first, every time.
- **Show the numbered commit plan and wait for confirmation** (Step 2) before staging or
  committing — unless the user opted out upfront.
- Stages and commits in atomic groups (`git add` / `git add -p`, then `git commit`).
- Does **not** amend existing history, does not force-push, does not `git push`, does not `git
  reset --hard` or otherwise discard the user's work — the backup stash is a safety net, not a
  license to overwrite.
- Does not `git stash pop`/`drop` the backup it created; leave it for the user.
- On any doubt about how to split a change, ask rather than lumping unrelated work together.

"stop atomic-commit" or "normal mode": revert to verbose commit style and stop auto-committing.
