---
name: handoff
description: Write a compact handoff artifact for another agent or session. Use when the user asks to pause, continue elsewhere, transfer current state, or when a specialized skill needs private state compaction.
---

Write a compact handoff artifact so a fresh agent or session can continue the work. Save it in a private directory under the user's operating-system temporary directory, never in the current workspace, and return the exact path.

By default, compact the current conversation. When invoked by a more specific skill, follow that skill's source, scope, label, and content contract instead; do not pull in broader conversation history. Let the target state determine the prose rather than imposing a standard template.

Unless a specialized caller says otherwise, include a "suggested skills" section naming skills that could materially help the next session.

Do not duplicate content already captured in other artifacts (PRDs, plans, ADRs, issues, commits, diffs). Reference them by path or URL instead.

Redact any sensitive information, such as API keys, passwords, or personally identifiable information.

If the user passed arguments, treat them as a description of what the next session will focus on and tailor the doc accordingly.
