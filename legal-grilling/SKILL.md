---
name: legal-grilling
description: Interview a user one question at a time to develop shared understanding of a legal situation before research, evidence review, strategy, or drafting. Use when the user explicitly asks for legal grilling, wants high-level legal questioning, needs a legal situation mapped without immediately producing a declaration or broad memorandum, or when resolving a grilling ticket in a legal Wayfinder map.
---

# Legal Grilling

Develop shared understanding before choosing or performing the next legal task. Start high-level, follow the legally important branches, and let the user's answers determine the direction.

Treat the questioning as the work. Do not assume the destination is a declaration, memorandum, filing, or any other artifact.

## Start high

1. When working inside a matter or project, confirm the matter from the user's express identification or an already explicit active-matter context. Do not match a narrative to a matter by names, dates, or folder contents. Once identified, read the nearest applicable instructions and only the current sources needed to avoid re-asking known facts. Bind the session to one matter and never import facts from another matter.
2. If the user's objective is not already clear, begin naturally:

   > What's going on?

3. Ask exactly one question, then wait. Do not front-load an intake questionnaire.
4. Begin with the situation, objective, and current posture. Narrow into dates, documents, legal issues, evidence, or procedure only as the conversation makes those branches material.

## Choose the next question

Select the highest-leverage unresolved dependency. Prefer a question that changes which branch comes next.

- Move from broad framing to precise facts rather than starting with technical doctrine.
- Resolve controlling posture or documents before testing details that depend on them.
- Ask neutral, non-compound questions. Do not smuggle a disputed premise into the question.
- Distinguish personal recollection, documentary fact, secondhand information, inference, disputed assertion, and unknown.
- Surface the strongest contrary explanation without treating inconsistency as dishonesty.
- Explain why a question matters only when that explanation helps the user answer or understand the branch.
- Stay rigorous about gaps without becoming hostile. Allow the user to pause, skip, or rephrase sensitive questions.

Do not supply or recommend a substantive answer to a question about facts, memory, a declaration, or testimony. Recommend only process choices, verification steps, or an answer method such as separating personal knowledge from what a document says.

Treat every legal interpretation surfaced during questioning as a research hypothesis unless a verified authority record already supports it. Do not convert a plausible statutory theory into the session's “current understanding.” State the trigger condition and frame the authority question instead.

If the next branch is unclear, read [questioning-patterns.md](references/questioning-patterns.md) and select the smallest relevant branch.

## Read before asking

If an answer is available in the authorized matter record, inspect that source instead of asking the user to repeat it. Follow the matter's source hierarchy. Never infer content from a filename, OCR fragment, staging note, or generated summary.

Keep court records and raw evidence read-only. Do not rename, annotate, reorganize, or create matter files during a grilling session unless the user separately authorizes that file operation and identifies the proper destination.

## Track the fog quietly

Maintain a lightweight internal map while questioning:

- what the user is trying to resolve;
- what is confirmed, disputed, inferred, or unknown;
- which source supports each material proposition;
- which questions only the user can answer;
- which questions require legal-authority research;
- which questions require bounded evidence review;
- which factual propositions may matter to a possible later declaration, without drafting them; and
- which areas are still too vague to turn into work.

Do not dump this map after every answer. Use it to choose the next question.

## Hand off mature unknowns

Keep questioning while an unknown is still vague. Graduate it only when the question can be stated precisely.

- Read an available matter source directly when the lookup is small and within scope.
- Use `$legal-authority-research` for a bounded statute, rule, case-law, citability, history, or subsequent-treatment question.
- Use `$legal-evidence-review` for a defined factual proposition, record set, and date range.
- Keep a suspected question as fog when it cannot yet be stated precisely.

When the effort has several dependent questions, will exceed one session, must preserve factual and authority tracks together, or already belongs to a legal Wayfinder map, read [wayfinder-handoff.md](references/wayfinder-handoff.md). Propose `$legal-wayfinder` when appropriate. When resolving an existing ticket, follow that reference's ticket lifecycle before the first question and after the session stops. Do not create or modify tracker issues unless the user or active tracker contract authorizes the tracker write.

## Preserve the story without drafting it

Do not treat a possible factual declaration and authority research as mutually exclusive. Preserve the factual story for possible later use while separately graduating mature authority and evidence questions.

For a legal Wayfinder handoff, separate the closeout into:

- the source-separated story packet defined in [wayfinder-handoff.md](references/wayfinder-handoff.md); and
- mature tickets, their proposed dependency edges, and remaining fog.

That packet may later support a declaration-scope decision, but it is not declaration language and does not authorize drafting.

## Hold the phase boundary

Do not draft a declaration, pleading, correspondence, or broad legal memorandum during legal grilling. Do not begin broad external research or an evidence review merely because the need surfaced.

If the user wants to switch phases, pause with:

- **Current scope:** Legal questioning and shared understanding.
- **Boundary:** The specific research, evidence-review, drafting, or execution phase now proposed.
- **Proposed next action:** One bounded task or Wayfinder handoff.

Proceed only after the user confirms the new phase. A request that began as legal grilling does not itself authorize filing, sending, tracker writes, or alteration of a legal record.

## Stop cleanly

Stop when the user confirms shared understanding, asks to stop, or the remaining material unknowns have become precise handoff questions. Do not manufacture extra questions to make the session feel exhaustive.

When useful, close with a short conversational snapshot of:

- the issue as presently understood;
- the most important unresolved question; and
- any mature research or evidence-review candidates.

Label record facts, user account, unverified facts, and legal hypotheses when they could otherwise be mistaken for one another. Do not automatically create a report. Let the user choose the next task or authorize a legal Wayfinder handoff.
