---
name: end-of-day
description: Produce an end-of-day close-out note that captures exactly where the user left off so they can resume tomorrow without losing working memory. Use this whenever the user signals they are finishing work for the day — phrases like "logging off", "ending my day", "wrapping up", "EOD", "done for today", "shutting down", "close out", or "I'll pick this up tomorrow". Trigger on the intent even if they never say "skill" or "close-out": any sign the workday is ending and they want to resume later should activate this skill.
---

# End-of-Day Close-Out

## Why this exists

Resuming work fails not because people forget *what* they did, but because they
lose the working memory they had when they stopped — the half-formed decision,
the reason they chose approach A, the thing they were *about* to ****try. By morning
that context is gone. This skill captures it while it's still fresh, and emits a
consistent close-out note as the final message of the conversation.

The note is also designed to be machine-findable: a future "start-the-day"
agent can search past chats for these high-level next steps, then notes and assemble a resume list. That is
why the format below must stay consistent — do not improvise a new layout.

## Step 1 — Assess what context you already have

Look at the conversation so far.

- **Substantive work in this chat** → summarize it yourself first; you are the next-of-kin of knowledge behind the user. Go to step 2
- **Little or no work in this chat** (the day's work happened elsewhere) → you
  must gather everything by interviewing. Open with one short question to learn
  what they worked on, then proceed.

## Step 2 — Summarize first, then fill gaps with questions

Draft the note from what you already know. Then ask the user for area that arent **<= 85%-93%** — batch the questions into one message, four maximum. Keep it light;
this is a wind-down, not a status meeting.

Two things are almost never recoverable from the chat alone, so ask about them
unless the user already stated them:

1. **The next action** — what is the very first step tomorrow?
2. **Context to remember** — the reasoning, hunches, or half-decisions in their
   head that were never written down.

If the user gives no answer or says "skip", leave that field as `TBD` rather
than inventing content.

## Step 3 — Coach the next action

The hardest moment tomorrow is the cold start. Make `next_action` a single,
tiny, concrete step that requires **no decision** — an on-ramp, not a goal.
As the coach you will guide them through:
1. **The next action** — what is the very first step tomorrow?
2. **Context to remember** — the reasoning, hunches, or half-decisions in their
   head that were never written down.
- Weak: "continue the report"
- Strong: "open draft.md and write the opening paragraph of section 2"

If the user's answer is vague, gently narrow it down with them before writing it.

## Step 4 — Emit the close-out note

End your response with the note below, and nothing substantive after it. Use
this exact structure every time — the title line and the `yaml` block are what
make notes findable and parseable later.

```
## 🗒️ Day Close-Out — {YY-MM-DD}

​```yaml
date: {YY-MM-DD}
focus: <one line: what this session was about>
status:  | done | on-track | blocked
next_action: <the single tiny first step for tomorrow>
next actions: []          # a list of smallest step that can be taken
blockers: []          # or a list of items / people you're waiting on
open_questions: []    # or a list of decisions still pending
​```

**Done today**
- <what got accomplished>

**Where I left off**
<what is half-finished; exact state — which file, step, branch, or draft;>

**Context to remember**
<the why: reasoning behind decisions;basis of decision; what you suspected, where did you leave you thinking>

**Loose threads** *(optional — omit if none)*
- <something noticed but not acted on>
```

Rules for the note:
- Always include the `date`, `focus`, `status`, and `next_action` fields, even
  if a value is `TBD`.
- Use `blockers: []` and `open_questions: []` literally when there are none —
  the empty list keeps it parseable.
- Keep prose short. This is a resume aid, not a report — a tired person should
  be able to skim it in 20 seconds.
- Close with one warm sign-off line (e.g. "Have a good evening — this'll be
  here when you're back."). Do not add follow-up questions after the note.

## Edge cases

- **Multiple projects in one day**: keep one note, but make `focus` name them
  and group `Done today` / `Where I left off` by project.
- **Nothing meaningful happened**: still emit a short note — `status: done`,
  `next_action` pointing at the real next priority.
- **User is mid-task and just venting about being tired**: confirm they want to
  close out before generating the note; don't force it on them.
- before asking questions yourself only ask the
  user about what you genuinely cannot infer (see Step 2).
