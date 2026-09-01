# skills

My personal collection of [agent skills](https://skills.sh) — portable across every device and
every agent surface (`.claude`, `.cursor`, `.factory`, `.agents`).

## Skills in this repo

| Skill | What it does |
|---|---|
| [`atomic-commit`](./atomic-commit/) | Splits the working tree into atomic commits (one concern each) with terse Conventional Commits messages. Takes a safety backup stash first. |
| [`indian-stock-analysis`](./indian-stock-analysis/) | Analyzes NSE/BSE equities and tracks INR portfolios with India-specific market, sector, momentum, and liquidity context. |
| [`message-encoded-logo-design`](./message-encoded-logo-design/) | Designs logos whose geometry communicates a real product mechanism, instruction, relationship, or service promise. |

## Install on any device

Install a single skill globally:

```sh
npx skills add idealgeek007/skills@atomic-commit -g -y
```

Or install every skill in this repo:

```sh
npx skills add idealgeek007/skills -g -y
```

Installing recreates the canonical store at `~/.agents/skills/<name>` and fans out the
`.claude` / `.cursor` / `.factory` symlinks automatically.

## Keep devices in sync

After pushing an improvement here, on each device:

```sh
npx skills update                  # update all
npx skills update atomic-commit    # or just one
```

## Adding a new skill to this repo

1. Create `./<skill-name>/SKILL.md` (with `name:` frontmatter matching the folder).
2. Commit and push.
3. It becomes installable as `idealgeek007/skills@<skill-name>`.
