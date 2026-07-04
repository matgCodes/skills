---
name: dive-deeper
description: Expand an inline `/dive-deeper <topic>` marker into a deep, substantive exploration of that topic, written in place. Use when the user is actively working on, reading, editing, or discussing a specific file that contains `/dive-deeper` markers — find each marker in that file and expand it. Do NOT trigger when the file is only pulled in as background context for an unrelated task. Also invokable directly by the user typing /dive-deeper <topic>.
argument-hint: "<topic to explore deeper> (or omit to scan the active file for markers)"
---

# Dive Deeper

A margin-annotation skill. The user marks a spot in a document with `*/dive-deeper <topic>*` (or `/dive-deeper <topic>`) to mean "go past what's written here and explore this topic in depth." This skill defines how a reading agent handles that marker consistently.

## Core rule

A `/dive-deeper` marker is a **request to expand the named topic beyond the surrounding text** — not a summary, not a restatement. Bring in mechanism, causation, the strongest version of the idea, and at least one caveat or limit the source text didn't state. Ground the expansion in the marker's surrounding context (the paragraph/section it sits in), not the topic in the abstract.

## When to act (scoped auto-act)

Expand markers **only when the file containing them is the active subject of the turn** — the user opened it, asked about it, is editing it, or is discussing its contents. In that case, scan the file for `/dive-deeper` markers and expand each one.

Do **NOT** auto-expand when the file is merely loaded as background context for an unrelated task (e.g. the user asked you to do something else and this file happened to be read). In that case, note that unfired markers exist and ask whether to process them.

Direct invocation (`/dive-deeper <topic>` typed by the user) always acts immediately on the given topic.

## How to expand

1. **Locate** the marker and read its surrounding context (the sentence/section it interrupts).
2. **Identify the topic** — the text inside the marker (e.g. `<self-persuasion chain>`).
3. **Write the dive**, roughly in this shape:
   - What the thing *actually is* (definition tightened to mechanism).
   - *Why* it happens / how it works one level below the surface claim.
   - The strongest, most precise statement of the idea.
   - At least one **caveat, limit, or failure mode** the original text didn't flag.
   - Keep it focused on the marked topic; don't sprawl into the whole document.
4. Match the document's voice and altitude. Plain, direct language. No filler.

## After firing (mark-done convention)

Once a marker is expanded, **mark it done in place** so it does not re-fire on the next read:

- Change `/dive-deeper <topic>` → `/dive-deeper ✓ <topic>`
- Place the expansion immediately below the marked line, or as a clearly labeled footnote/subsection tied to that spot.

A `✓`-marked marker is a record, not a live request — leave it alone on future reads unless the user explicitly asks to redo it.

## Related markers (same convention, if encountered)

These follow the same scoped-auto-act + mark-done rules; expand the action to fit the verb:
- `/expand <topic>` — broaden coverage (more breadth, less depth than dive-deeper).
- `/challenge <claim>` — adversarially pressure-test the claim; default stance = doubt.
- `/example <concept>` — supply a concrete worked example.

## Output

Write the expansion back into the file (in place, with the `✓` mark) when the user is editing/building the doc. If the user only asked a question, answer in chat and offer to write it into the file.
