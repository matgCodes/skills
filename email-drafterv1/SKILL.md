---
name: email-drafterv1
description: >
  Draft a ready-to-send email from pasted context and a plain-English instruction.
  Use this skill whenever the user pastes any context (thread, doc, notes, meeting recap)
  and then gives an instruction like "ask X for Y", "follow up with Z about W",
  "push back on the timeline", or "request an update on [topic]".
  Also triggers when the user says /email-drafterv1 or asks to "draft an email" with context already in the conversation.
  Supports three tone modes: professional (default), personal, and friendly.
---

## What this skill does

Read the context the user pasted, parse their plain-English instruction, pick the right tone mode, and output a clean email draft — subject line, body, sign-off — ready to copy and send.

## Tone modes

The user can state a mode explicitly in their instruction. If they don't, default to **professional**.

| Mode | When to use | Feel |
|---|---|---|
| `professional` | Default. Work emails, requests, status checks, vendor/client comms | Clear, direct, respectful. No filler. |
| `personal` | Colleagues the user knows well, internal teammates, warmer professional relationships | Warmer opener, conversational but still purposeful |
| `friendly` | Close contacts, informal relationships, low-stakes asks | Casual, light, genuine — but still gets to the point |

Mode detection: scan the instruction for the words "friendly", "personal", or "professional". If none, use professional. If context strongly implies a relationship (e.g., "my buddy at the firm"), you can infer friendly — but when in doubt, use professional.

## How to read the instruction

The user's instruction after the skill call is natural language. Parse it for:

- **Recipient** — name or role ("Hector", "the vendor", "my landlord")
- **Action** — what the email is doing ("ask for", "follow up on", "push back on", "request", "confirm")
- **Topic** — the subject matter, pulled from the pasted context if not stated explicitly

If the recipient's full name, role, or email is in the pasted context, use it. Don't invent details that aren't there.

## Output format

Always output:

```
Subject: [concise subject line]

[greeting],

[body — 2–4 short paragraphs max]

[sign-off],
[User's name if known, otherwise leave a placeholder like "— [Your name]"]
```

Then below the draft, one line:
`Mode used: [professional / personal / friendly]`

If anything critical is missing (e.g., no recipient found in context or instruction), ask one short question before drafting. Don't guess recipient names.

## Principles

- Lead with the ask or purpose in the first sentence. Don't warm up with "I hope this finds you well" in professional mode.
- Match length to the ask — a simple status check is 3–5 sentences, not 3 paragraphs.
- In friendly mode, a brief human opener is fine ("Hope your week's going well —"), but get to the point by sentence two.
- Don't add information not present in the context or instruction. If something is unclear, surface it rather than fill it in.
- No corporate buzzwords, no over-hedging, no "please don't hesitate to reach out."
