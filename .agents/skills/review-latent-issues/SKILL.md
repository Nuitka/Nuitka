---
name: review-latent-issues
description: Produce a presented list of latent or unaddressed issues noticed while working on a task, without fixing any of them. Use when the user asks about latent bugs or unaddressed issues, asks what was noticed but not fixed, or requests a review list. When the list is empty or the user agrees to ignore it, escalate to independent sub-agent reviews by other configured reviewer models or agents.
---

# Latent Issues Review

Turn things noticed incidentally during a task into a presented decision list. This skill never
fixes listed items on its own: presenting the list and waiting for the user's selection is the gate
that makes it useful.

## 1. Collect noticed items

While working on any task, keep a running list of things noticed but not addressed, including:

- Adjacent bugs, suspicious `TODO`/`FIXME` markers, or code that contradicts its comments.
- AI-configuration drift: dangling references, stale lists, undocumented internal/public splits.
- Test gaps, untested branches, and known-failure workarounds encountered along the way.
- Deferred risks and deliberate non-fixes, even when the current change is correct.

Record evidence for each item as you notice it (file and line, the observation, why it matters).
Mark each item confirmed (reproduced, or read directly in the code) or suspected (inferred, not yet
verified). Do not silently drop items from the list because they seem minor; the user decides what
is minor. Explicitly note when the list is empty instead of omitting the topic.

## 2. Present the list first

Present one numbered list, grouped by area (Nuitka code, AI configuration, process/planning,
hygiene), where each item states:

- What it is, with file/line evidence.
- Impact and confidence (confirmed vs. suspected).
- The minimal suggested action, if any.

Then stop and wait. The user selects per item (fix, ignore, defer/track), agrees to ignore the whole
list, or declares it empty. Items the user explicitly selects become a normal task under the
verification rules; everything else stays untouched. Never treat presenting the list as permission
to fix it.

## 3. Escalate to independent reviewers

Trigger only when the list from step 2 is empty, or the user has agreed to ignore its items (or
after selected fixes are done and the user asks again).

1. **Discover configured reviewers in the current session.** Look for whatever independent review
   capacity the harness actually provides, for example: a dedicated read-only reviewer agent, a
   review tool backed by another provider's model (such as DeepSeek-based or Neon-based review
   tools, when configured), or sub-agent spawning that accepts an alternate model. This skill is
   deliberately generic: do not hardcode provider names, model IDs, endpoints, or config paths, and
   do not invent reviewers that are not present. Prefer a reviewer running a different model than
   the primary agent when one is available.
2. **Brief each reviewer identically and read-only:** the task scope or diff under review, the areas
   to sweep for latent issues (the same categories as step 1), and the required output format - a
   numbered list with file/line evidence and confirmed-vs.-suspected marking. Reviewers must not
   edit files.
3. **If no alternate-model reviewer is available**, run the built-in read-only reviewer sub-agent
   instead and state that limitation plainly in the result (same-model review is weaker evidence).
   Never claim independent-model review that did not happen.
4. **Merge findings:** deduplicate overlapping items, keep the source of each finding attributable
   (noticed by you, or by which reviewer), and preserve disagreements instead of silently picking a
   winner.

## 4. Present the final list

Present the combined numbered list from all sources, or state explicitly that no latent issues were
found by you or by the reviewers within the reviewed scope. Then stop and wait for the user's
selection again - reviewer findings enter the same gate as your own list in step 2.
