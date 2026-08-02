---
name: setup-repo-operating-model
description: Configure this repo with a standing Repo Operating Model — write docs/repo-operating-model.md from the seed template and wire short pointer sections into AGENTS.md and CLAUDE.md. Run once per repo, before agents rely on the operating contract. Answers "what should the repo operating model be?" — the orchestration layer only, not issue-tracker/triage/domain setup.
disable-model-invocation: true
---

# Setup Repo Operating Model

Scaffold the standing operating contract that scoped agent work in this repo assumes:

- **Operating model** — `docs/repo-operating-model.md`, the rulebook for how agents scope work, checkpoint before expansion, route durable decisions (ODR/ADR), create Continuation Records, and resume from compact state.
- **Entrypoint pointers** — short `## Repo Operating Model` sections in `AGENTS.md` and `CLAUDE.md` that *point* to the model without duplicating it.
- **Record conventions** — where ODRs, ADRs, and Continuation Records live. Directories are created lazily by the workflows that write the first real record, not by this skill.

This is the orchestration layer only. It does **not** set up issue trackers, triage labels, or domain docs — those are separate concerns (`setup-matt-pocock-skills`, `domain-modeling`). It answers the question the operating model governs: *how should agents operate here?*

This is a prompt-driven skill, not a deterministic script. Explore, present what you found, confirm with the user, then write.

## Seed template

The model is seeded from the sibling file in this skill folder:

- [repo-operating-model.md](./repo-operating-model.md)

Copy and adapt from that file. **Do not re-author the model from memory** — the wording is deliberate and researched; regenerating it degrades it. Only adjust repo-specific paths (record locations, the Reference Index example) to match this repo.

## Process

### 1. Explore

Look at the current repo to understand its starting state. Read whatever exists; don't assume:

- `AGENTS.md` and `CLAUDE.md` at the repo root — does either exist? Does either already carry a `## Repo Operating Model` section?
- `docs/repo-operating-model.md` — **does the model already exist?** If so, this is a re-run or an existing setup; treat it as update-in-place, not first-time scaffolding.
- `docs/odr/`, `docs/adr/`, `agent/continuations/` — do any record directories already exist? What filename shapes are in use?
- `CONTEXT.md` at the repo root — the model names this as its canonical-vocabulary source. Note whether it exists; do **not** create it here (domain context is `domain-modeling`'s job — just flag the gap).

### 2. Present findings and ask

Summarise what's present and what's missing:

- Whether the operating model already exists (and whether you'll create or update it).
- Which entrypoints (`AGENTS.md` / `CLAUDE.md`) exist and whether each already points to the model.
- Whether `CONTEXT.md` exists — if absent, note in one sentence that the model references it as the vocabulary source and that `domain-modeling` owns creating it. Don't scaffold it.

The interview is genuinely thin — operating-model-only has few real choices. Default to the model's canonical layout and only ask when the user wants to deviate:

- **Model location** — default `docs/repo-operating-model.md`.
- **Record locations** — defaults `docs/odr/`, `docs/adr/`, `agent/continuations/` (as stated in the template). Offer to override only if the repo already uses different paths; if so, update the corresponding paths in the seeded model so it matches reality.
- **Entrypoints to wire** — wire every entrypoint that exists (`AGENTS.md`, `CLAUDE.md`, or both). If neither exists, ask which one to create — don't pick for them.

Do not manufacture questions to fill a fixed shape. If the defaults fit, confirm placement and move on.

### 3. Confirm and edit

Show the user a draft of:

- The seeded `docs/repo-operating-model.md` (note any repo-specific path adjustments you made vs. the template).
- The `## Repo Operating Model` pointer block for each entrypoint you'll wire.

Let them edit before writing.

### 4. Write

**Write the model.** Create `docs/repo-operating-model.md` by copying [repo-operating-model.md](./repo-operating-model.md) and adjusting only repo-specific paths. If the file already exists, update it in place — don't blow away user edits; reconcile only what the setup changes, and checkpoint before any broad rewrite.

**Wire the entrypoints.** Add or update the `## Repo Operating Model` section in each entrypoint that exists. Wire both `AGENTS.md` and `CLAUDE.md` if both exist — the model expects every root entrypoint to point here. If a `## Repo Operating Model` section already exists in a file, **update it in place** rather than appending a duplicate. Don't overwrite surrounding sections.

Use these exact pointer idioms (point, don't duplicate — the model's own Duplication Rule):

For `AGENTS.md`:

```markdown
## Repo Operating Model

For repo work, follow `docs/repo-operating-model.md` after applying this local `AGENTS.md`.

Keep this file as the local entrypoint and instruction map. Do not duplicate the full operating model here.
```

For `CLAUDE.md`:

```markdown
## Repo Operating Model

For repo work, follow `docs/repo-operating-model.md` after applying this file's local Claude-facing guidance.

Keep this file as a Claude-facing entrypoint. Do not duplicate the full operating model here.
```

**Do not create record directories.** `docs/odr/`, `docs/adr/`, and `agent/continuations/` are created lazily — only when a workflow writes the first real ODR, ADR, or Continuation Record, exactly as the model states. This skill establishes the convention, not the empty folders.

### 5. Done

Tell the user the operating model is in place and which entrypoints now point to it. Mention:

- Agents doing repo work will follow `docs/repo-operating-model.md` for scope, checkpoints, decision records, and resume behavior.
- ODR/ADR/Continuation directories will appear the first time a real record is written.
- They can edit `docs/repo-operating-model.md` directly later; re-running this skill is only needed to re-seed from the template or wire a new entrypoint.
- If `CONTEXT.md` was missing, that domain-vocabulary gap is owned by `domain-modeling`, not this skill.
