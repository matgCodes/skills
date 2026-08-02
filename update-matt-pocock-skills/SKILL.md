---
name: update-matt-pocock-skills
description: On-demand refresh of the locally-vendored Matt Pocock engineering skills against upstream (github.com/mattpocock/skills). Fast-forwards clean mirrors and protects locally-adapted skills from being overwritten. Run when you want to pull the latest SKILL.md, Codex interface, and docs for the Matt skills — not for first-time repo setup (that's setup-matt-pocock-skills).
disable-model-invocation: true
---

# Update Matt Pocock Skills

Refresh the copies of Matt Pocock's engineering skills that live in this collection so they track upstream `github.com/mattpocock/skills` (`skills/engineering/<skill>` plus the human-facing doc at `docs/engineering/<skill>.md`).

Each managed skill keeps three artifacts in sync:

- `SKILL.md` — the skill itself.
- `agents/openai.yaml` — the Codex interface (this collection is dual-runtime).
- `references/<skill>.md` — Matt's human-facing doc, mirrored from `docs/engineering/`.

This is **not** `setup-matt-pocock-skills` (which wires a *repo's* tracker/label/domain interface). This skill maintains the vendored skill files themselves.

## The one rule that matters: protect adaptations

Some local skills are **verbatim mirrors** of upstream (safe to refresh). Others carry **local adaptations** — content you added that upstream doesn't have (e.g. `tdd`'s Philosophy/Anti-Pattern sections, the adapted `setup-matt-pocock-skills`). Overwriting those would destroy your work.

The script classifies every artifact:

- **in-sync** — identical to upstream. Nothing to do.
- **behind** — local differs (or is missing) but has *no* local-only content. Safe to fast-forward.
- **diverged** — local has lines absent from upstream. **Protected.** Never overwritten without an explicit `--force`.

Protection is **per-artifact**: a diverged skill still receives its safe additions (a missing `openai.yaml` or reference doc), while its adapted `SKILL.md` stays untouched unless you deliberately force it.

## Default scope

By default this manages the **main-flow six**: `to-tickets`, `to-spec`, `wayfinder`, `research`, `ask-matt`, `implement`.

Matt ships more engineering skills, and all of them may be installed here. After reporting the six, **offer to widen** to the rest with `--all` — don't silently pull in skills the user didn't ask about.

## Process

This is a prompt-driven skill. Report first, get a decision, then apply. The script (`scripts/sync_matt_skills.py`, Python 3 stdlib, no install) does the fetching, diffing, and classifying.

### 1. Check (read-only)

Run the report. Nothing is written.

```sh
python3 scripts/sync_matt_skills.py check          # the main-flow six
python3 scripts/sync_matt_skills.py check --all    # every installed Matt engineering skill
```

Read the output: which skills are in sync, which are safe to refresh (**behind**), and which are **diverged** (protected). Note the upstream short-SHA it prints — that's the provenance of this refresh.

### 2. Present and decide

Summarise plainly:

- If everything is in sync, say so and stop — there's nothing to do.
- List the **behind** skills that will fast-forward.
- List any **diverged** skills by name, with their local-only line counts, and state that they are protected. Do **not** propose forcing them by default. If the user wants to update a diverged skill, first show them the actual diff (`git diff --no-index <local> <(curl -sSL <raw-url>)` or a fetch + diff) so they see exactly what local content would be lost, then let them choose.
- If you only ran the six, offer `--all` as the next step.

### 3. Apply

Fast-forward the safe skills. Diverged files are kept automatically.

```sh
python3 scripts/sync_matt_skills.py apply          # refresh the main-flow six
python3 scripts/sync_matt_skills.py apply --all     # refresh everything safe; protect diverged
```

Overwrite a diverged skill **only** on explicit user say-so, naming it:

```sh
python3 scripts/sync_matt_skills.py apply --skills tdd --force tdd
```

`--force` applies only to the skills you name — it never widens protection off for the whole set.

### 4. Symlinks

Any newly-managed skill must be discoverable by the runtime. If a skill folder isn't already linked under `~/.claude/skills/`, register it with a Unix symlink (never a Finder alias):

```sh
ln -s ~/.agents/skills/<skill> ~/.claude/skills/<skill>
```

The six main-flow skills are already linked; `--all` doesn't create new skill folders, so this step usually only matters if a skill was added by hand.

### 5. Done

Tell the user:

- Which skills were refreshed, and to which upstream SHA.
- Which diverged skills were protected (left as-is), and that updating them is a deliberate, per-skill `--force` decision after reviewing the diff.
- `ask-matt` is gitignored — its files refresh on disk but won't show in `git status` and won't commit unless `ask-matt/` is removed from `.gitignore`.
- Committing the refresh is a separate step; offer it, don't assume it.

## Notes

- The script tracks `main` (latest). There's no pin; provenance is the SHA it stamps into the report.
- Divergence detection is line-based: a local file is "diverged" if it contains a non-blank line not present upstream. Whitespace-only or reordered content can read as diverged — when in doubt, look at the diff.
- Network: the script uses `urllib`, falling back to `curl` where the local Python lacks a working cert store.
